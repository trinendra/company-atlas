"""Apply component templates, index template, ILM policy and aliases.

Invoked once at cluster setup time. Idempotent: rerunning is safe.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path

from elasticsearch import AsyncElasticsearch

from company_atlas_api.core.logging import get_logger
from company_atlas_api.core.settings import Settings
from company_atlas_api.domain.enums import TierCountry

log = get_logger(__name__)


def _default_infra_dir() -> Path:
    """Best-effort search for `infra/elasticsearch`.

    Priority:
      1. `COMPANY_ATLAS_INFRA_DIR` env var (baked into Docker image).
      2. Walk upward from this file looking for a sibling `infra/elasticsearch`.
    """
    env = os.environ.get("COMPANY_ATLAS_INFRA_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in (here, *here.parents):
        candidate = parent / "infra" / "elasticsearch"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Could not locate infra/elasticsearch; set COMPANY_ATLAS_INFRA_DIR.")


class ElasticsearchBootstrapper:
    """Creates all component templates, index templates, ILM, aliases.

    Deliberately tiny surface: one public method (`run`) that is safe
    to call repeatedly.
    """

    def __init__(
        self,
        client: AsyncElasticsearch,
        settings: Settings,
        infra_dir: Path | None = None,
    ) -> None:
        self._es = client
        self._settings = settings
        self._infra_dir = infra_dir or _default_infra_dir()
        if not self._infra_dir.exists():
            raise FileNotFoundError(
                f"Elasticsearch infra dir not found at {self._infra_dir}. "
                "Set COMPANY_ATLAS_INFRA_DIR if running outside the repo."
            )

    async def run(self) -> None:
        await self._put_component_templates()
        await self._put_ilm()
        await self._put_index_template()
        await self._create_country_indices()
        log.info("es_bootstrap_complete")

    async def _put_component_templates(self) -> None:
        base = self._infra_dir / "component_templates"
        for name in ("companies-base",):
            body = json.loads((base / f"{name}.json").read_text())
            await self._es.cluster.put_component_template(name=name, **body)
            log.info("component_template_applied", name=name)

    def _base_analysis(self) -> dict:
        """Return the base `analysis` settings from companies-base.json."""
        body = json.loads((self._infra_dir / "component_templates" / "companies-base.json").read_text())
        return body.get("template", {}).get("settings", {}).get("analysis", {}) or {}

    @staticmethod
    def _analysis_for_language(base: dict, language: str) -> dict | None:
        """Derive per-country analysis overrides.

        We keep the *analyzer names* stable (company_name_index, industry_search, ...)
        so mappings don't change per country; only the underlying tokenizer/stemmers do.
        """
        lang = (language or "standard").strip().lower()
        out = deepcopy(base)
        if not out:
            return None

        tokenizer_map = {
            "kuromoji": "kuromoji_tokenizer",
            "smartcn": "smartcn_tokenizer",
        }

        # Tokenizer override for JP/CN.
        tok = tokenizer_map.get(lang)
        if tok:
            analyzers = out.get("analyzer", {}) or {}
            for name in ("company_name_index", "company_name_search", "industry_index", "industry_search", "locality_text"):
                if name in analyzers and isinstance(analyzers[name], dict):
                    analyzers[name]["tokenizer"] = tok
            out["analyzer"] = analyzers
            return out

        # Stemmer override for latin languages (keep standard tokenizer).
        stemmer_lang = None
        if lang in {"english", "standard"}:
            return None  # no overrides needed
        if lang == "german":
            stemmer_lang = "light_german"
        elif lang == "french":
            stemmer_lang = "light_french"
        elif lang == "spanish":
            stemmer_lang = "light_spanish"
        elif lang == "brazilian":
            stemmer_lang = "brazilian"

        if stemmer_lang:
            filters = out.get("filter", {}) or {}
            # Replace the english stemmer with a language-appropriate one.
            filters["english_stemmer"] = {"type": "stemmer", "language": stemmer_lang}
            out["filter"] = filters
            # Possessive stemmer is English-only; remove it from analyzer filter chains.
            analyzers = out.get("analyzer", {}) or {}
            for an in ("industry_index", "industry_search"):
                if an in analyzers and isinstance(analyzers[an], dict):
                    flt = analyzers[an].get("filter") or []
                    analyzers[an]["filter"] = [f for f in flt if f != "english_possessive_stemmer"]
            out["analyzer"] = analyzers
            return out

        return None

    async def _put_index_template(self) -> None:
        body = json.loads((self._infra_dir / "index_template.json").read_text())
        # Remove the placeholder rollover_alias; we'll set it per index when created.
        body["template"]["settings"].pop("index.lifecycle.rollover_alias", None)
        name = f"{self._settings.es_index_prefix}-template"
        body["index_patterns"] = [f"{self._settings.es_index_prefix}_*"]
        await self._es.indices.put_index_template(name=name, **body)
        log.info("index_template_applied", name=name)

    async def _put_ilm(self) -> None:
        body = json.loads((self._infra_dir / "ilm" / "companies-ilm.json").read_text())
        await self._es.ilm.put_lifecycle(name="companies-ilm", policy=body["policy"])
        log.info("ilm_applied", name="companies-ilm")

    async def _create_country_indices(self) -> None:
        overrides = json.loads((self._infra_dir / "country_overrides.json").read_text())
        base_analysis = self._base_analysis()
        prefix = self._settings.es_index_prefix
        global_alias = f"{prefix}_all"

        for tier in TierCountry:
            cc = tier.value
            alias = f"{prefix}_{cc}"
            write_index = f"{alias}-000001"
            country_overrides = overrides.get(cc, {})
            settings_overrides: dict = {
                "index.lifecycle.name": "companies-ilm",
                "index.lifecycle.rollover_alias": alias,
            }
            if "shards" in country_overrides:
                settings_overrides["number_of_shards"] = country_overrides["shards"]
            if "replicas" in country_overrides:
                settings_overrides["number_of_replicas"] = country_overrides["replicas"]
            if "language_analyzer" in country_overrides:
                analysis_override = self._analysis_for_language(base_analysis, str(country_overrides["language_analyzer"]))
                if analysis_override:
                    settings_overrides["analysis"] = analysis_override

            exists = await self._es.indices.exists(index=write_index)
            if exists:
                # Ensure aliases are still attached.
                await self._ensure_alias(write_index, alias, is_write=True)
                await self._ensure_alias(write_index, global_alias, is_write=False)
                continue

            await self._es.indices.create(
                index=write_index,
                settings=settings_overrides,
                aliases={
                    alias: {"is_write_index": True},
                    global_alias: {"is_write_index": False},
                },
            )
            log.info("index_created", index=write_index, alias=alias)

    async def _ensure_alias(self, index: str, alias: str, *, is_write: bool) -> None:
        try:
            await self._es.indices.put_alias(
                index=index,
                name=alias,
                is_write_index=is_write if is_write else None,  # type: ignore[arg-type]
            )
        except Exception as exc:
            log.warning("alias_ensure_failed", index=index, alias=alias, error=str(exc))
