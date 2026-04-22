import pytest
from fakeredis import aioredis

from company_atlas_api.tagging.service import TagService


@pytest.fixture
async def svc():
    redis = aioredis.FakeRedis(decode_responses=True)
    yield TagService(redis)
    await redis.aclose()


@pytest.mark.asyncio
async def test_add_and_list_tag(svc):
    tag = await svc.add_tag("alice", "Competitors", ["c1", "c2"])
    assert tag.name == "competitors"
    assert tag.count == 2
    tags = await svc.list_tags("alice")
    assert [t.name for t in tags] == ["competitors"]


@pytest.mark.asyncio
async def test_tags_for_companies(svc):
    await svc.add_tag("alice", "targets", ["c1"])
    await svc.add_tag("alice", "partners", ["c1", "c2"])
    m = await svc.tags_for_companies("alice", ["c1", "c2", "c3"])
    assert set(m["c1"]) == {"targets", "partners"}
    assert m["c2"] == ["partners"]
    assert m["c3"] == []


@pytest.mark.asyncio
async def test_remove_tag_by_company(svc):
    await svc.add_tag("alice", "targets", ["c1", "c2"])
    await svc.remove_tag("alice", "targets", ["c2"])
    tags = await svc.list_tags("alice")
    assert tags[0].count == 1
    m = await svc.tags_for_companies("alice", ["c1", "c2"])
    assert m["c1"] == ["targets"]
    assert m["c2"] == []


@pytest.mark.asyncio
async def test_remove_tag_wipes_when_empty(svc):
    await svc.add_tag("alice", "targets", ["c1"])
    await svc.remove_tag("alice", "targets")
    assert await svc.list_tags("alice") == []


@pytest.mark.asyncio
async def test_shared_list_lifecycle(svc):
    created = await svc.create_shared_list("alice", "Tech Leaders", "tech-leaders")
    joined = await svc.join_shared_list(created.id, "bob")
    assert "bob" in joined.members
    lists = await svc.list_shared_lists()
    assert any(l.id == created.id for l in lists)
