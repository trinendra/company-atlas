"""Redis-backed tag service + pipeline enricher.

Data layout (all keys are prefixed `tags:v1:`):
- `tags:v1:user:{uid}`                         SET   of tag names for a user.
- `tags:v1:user:{uid}:tag:{tag}`              SET   of company_ids tagged with `tag` by `uid`.
- `tags:v1:company:{uid}:{company_id}`        SET   of tags applied to that company by that user.
- `tags:v1:shared:{list_id}`                   HASH   for shared-list metadata.
- `tags:v1:shared:{list_id}:members`          SET   member user ids (read-only for others).

Keeping SETs means add/remove/list are O(1) or O(N) per bucket without contention.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable

from redis.asyncio import Redis

from company_atlas_api.core.errors import NotFoundError, ValidationError
from company_atlas_api.domain.models import CompanyResult
from company_atlas_api.search.pipeline import TagEnricher
from company_atlas_api.tagging.models import SharedList, Tag

_P = "tags:v1"


def _k_user_tags(uid: str) -> str:
    return f"{_P}:user:{uid}"


def _k_user_tag_companies(uid: str, tag: str) -> str:
    return f"{_P}:user:{uid}:tag:{tag}"


def _k_company_tags(uid: str, company_id: str) -> str:
    return f"{_P}:company:{uid}:{company_id}"


def _k_shared(list_id: str) -> str:
    return f"{_P}:shared:{list_id}"


def _k_shared_members(list_id: str) -> str:
    return f"{_P}:shared:{list_id}:members"


class TagService:
    """User-tag CRUD + shared lists."""

    def __init__(self, redis: Redis) -> None:
        self._r = redis

    # ---------- tags ----------

    async def list_tags(self, user_id: str) -> list[Tag]:
        names: set[str] = await self._r.smembers(_k_user_tags(user_id))  # type: ignore[assignment]
        if not names:
            return []
        async with self._r.pipeline() as p:
            for name in names:
                p.scard(_k_user_tag_companies(user_id, name))
            counts = await p.execute()
        return sorted(
            (Tag(name=n, count=int(c)) for n, c in zip(names, counts, strict=False)),
            key=lambda t: (-t.count, t.name),
        )

    async def add_tag(self, user_id: str, tag: str, company_ids: Iterable[str]) -> Tag:
        tag_name = self._validate_tag(tag)
        ids = [c for c in company_ids if c]
        if not ids:
            raise ValidationError("At least one company_id is required.")
        async with self._r.pipeline() as p:
            p.sadd(_k_user_tags(user_id), tag_name)
            p.sadd(_k_user_tag_companies(user_id, tag_name), *ids)
            for cid in ids:
                p.sadd(_k_company_tags(user_id, cid), tag_name)
            await p.execute()
        count = int(await self._r.scard(_k_user_tag_companies(user_id, tag_name)))
        return Tag(name=tag_name, count=count)

    async def remove_tag(self, user_id: str, tag: str, company_ids: Iterable[str] | None = None) -> None:
        tag_name = self._validate_tag(tag)
        if company_ids is None:
            members: set[str] = await self._r.smembers(_k_user_tag_companies(user_id, tag_name))  # type: ignore[assignment]
            async with self._r.pipeline() as p:
                for cid in members:
                    p.srem(_k_company_tags(user_id, cid), tag_name)
                p.delete(_k_user_tag_companies(user_id, tag_name))
                p.srem(_k_user_tags(user_id), tag_name)
                await p.execute()
            return
        ids = list(company_ids)
        if not ids:
            return
        async with self._r.pipeline() as p:
            p.srem(_k_user_tag_companies(user_id, tag_name), *ids)
            for cid in ids:
                p.srem(_k_company_tags(user_id, cid), tag_name)
            await p.execute()
        if int(await self._r.scard(_k_user_tag_companies(user_id, tag_name))) == 0:
            await self._r.srem(_k_user_tags(user_id), tag_name)

    async def tags_for_companies(self, user_id: str, company_ids: Iterable[str]) -> dict[str, list[str]]:
        ids = list(company_ids)
        if not ids:
            return {}
        async with self._r.pipeline() as p:
            for cid in ids:
                p.smembers(_k_company_tags(user_id, cid))
            results = await p.execute()
        return {cid: sorted(tags) for cid, tags in zip(ids, results, strict=True)}

    async def company_ids_for_tags(self, user_id: str, tags: Iterable[str]) -> list[str]:
        """Return company ids that match all provided tags (set intersection)."""
        names = [self._validate_tag(t) for t in tags if t]
        if not names:
            return []
        keys = [_k_user_tag_companies(user_id, n) for n in names]
        if len(keys) == 1:
            ids: set[str] = await self._r.smembers(keys[0])  # type: ignore[assignment]
            return sorted(ids)
        ids = await self._r.sinter(*keys)
        return sorted(ids)

    # ---------- shared lists ----------

    async def create_shared_list(self, owner: str, name: str, tag: str) -> SharedList:
        tag_name = self._validate_tag(tag)
        list_id = secrets.token_urlsafe(8)
        await self._r.hset(
            _k_shared(list_id),
            mapping={"id": list_id, "owner": owner, "name": name, "tag": tag_name},
        )
        return SharedList(id=list_id, owner=owner, name=name, tag=tag_name, members=[])

    async def list_shared_lists(self) -> list[SharedList]:
        cursor = 0
        out: list[SharedList] = []
        while True:
            cursor, keys = await self._r.scan(cursor=cursor, match=f"{_P}:shared:*", count=200)
            # filter out "*:members" secondary index keys
            keys = [k for k in keys if not k.endswith(":members")]
            for key in keys:
                data = await self._r.hgetall(key)
                if not data:
                    continue
                members = sorted(await self._r.smembers(f"{key}:members"))
                out.append(
                    SharedList(
                        id=str(data.get("id", "")),
                        owner=str(data.get("owner", "")),
                        name=str(data.get("name", "")),
                        tag=str(data.get("tag", "")),
                        members=members,
                    )
                )
            if cursor == 0:
                break
        return sorted(out, key=lambda s: s.name)

    async def join_shared_list(self, list_id: str, user_id: str) -> SharedList:
        if not await self._r.exists(_k_shared(list_id)):
            raise NotFoundError(f"Shared list {list_id} not found")
        await self._r.sadd(_k_shared_members(list_id), user_id)
        data = await self._r.hgetall(_k_shared(list_id))
        members = sorted(await self._r.smembers(_k_shared_members(list_id)))
        return SharedList(
            id=str(data["id"]),
            owner=str(data["owner"]),
            name=str(data["name"]),
            tag=str(data["tag"]),
            members=members,
        )

    # ---------- helpers ----------

    @staticmethod
    def _validate_tag(tag: str) -> str:
        name = (tag or "").strip().lower()
        if not name:
            raise ValidationError("Tag name must not be empty.")
        if len(name) > 64:
            raise ValidationError("Tag name is too long (max 64 chars).")
        return name


class RedisTagEnricher(TagEnricher):
    """Attaches `tags` to each `CompanyResult` for the given user."""

    def __init__(self, service: TagService) -> None:
        self._service = service

    async def enrich(self, user_id: str, results: list[CompanyResult]) -> list[CompanyResult]:
        if not results or not user_id:
            return results
        mapping = await self._service.tags_for_companies(user_id, (r.id for r in results))
        for r in results:
            r.tags = mapping.get(r.id, [])
        return results
