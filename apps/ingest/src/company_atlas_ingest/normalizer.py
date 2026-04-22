"""Row normalization.

Turn a raw CSV row (dict[str, str]) into an ES-ready document + tier.
Keeping normalization pure makes it trivial to unit test.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from company_atlas_ingest.country_codes import to_iso2, to_tier


@dataclass(slots=True)
class NormalizedDoc:
    id: str
    tier: str
    body: dict[str, Any]


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    s = value.strip()
    return s or None


def _parse_year(value: str | None) -> int | None:
    s = _clean(value)
    if not s:
        return None
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def _parse_int(value: str | None) -> int | None:
    s = _clean(value)
    if not s:
        return None
    try:
        return int(float(s))
    except (TypeError, ValueError):
        return None


def _parse_locality(raw: str | None) -> dict[str, str | None]:
    if not raw:
        return {"city": None, "region": None, "country_text": None}
    parts = [p.strip() for p in raw.split(",")]
    while len(parts) < 3:
        parts.append("")
    return {
        "city": parts[0] or None,
        "region": parts[1] or None,
        "country_text": parts[2] or None,
    }


def _clean_domain(raw: str | None) -> str | None:
    s = _clean(raw)
    if not s:
        return None
    s = s.lower()
    if s.startswith("www."):
        s = s[4:]
    return s


def _normalize_size_range(raw: str | None) -> str | None:
    """Canonicalize size range values.

    The Kaggle CSV has inconsistent whitespace in this column — values like
    "11 - 50" and "11-50" both occur. Downstream filters (and the API enum
    `SizeBucket`) use the compact form, so we strip all whitespace and
    commas here.
    """
    s = _clean(raw)
    if not s:
        return None
    return s.replace(" ", "").replace(",", "")


class RowNormalizer:
    """Turn a raw CSV row into a `NormalizedDoc`."""

    CSV_COLUMNS: tuple[str, ...] = (
        "",  # original index (unnamed column)
        "name",
        "domain",
        "year founded",
        "industry",
        "size range",
        "locality",
        "country",
        "linkedin url",
        "current employee estimate",
        "total employee estimate",
    )

    def normalize(self, row: dict[str, str]) -> NormalizedDoc | None:
        source_id = _clean(row.get("") or row.get("id"))
        name = _clean(row.get("name"))
        if not source_id or not name:
            return None

        country_raw = _clean(row.get("country"))
        tier = to_tier(country_raw)
        country_code = to_iso2(country_raw) or tier

        body = {
            "source_id": source_id,
            "name": name.lower(),
            "domain": _clean_domain(row.get("domain")),
            "industry": (_clean(row.get("industry")) or "unknown").lower(),
            "size_range": _normalize_size_range(row.get("size range")),
            "year_founded": _parse_year(row.get("year founded")),
            "locality": _parse_locality(row.get("locality")),
            "country": country_code,
            "linkedin_url": _clean(row.get("linkedin url")),
            "current_employee_estimate": _parse_int(row.get("current employee estimate")),
            "total_employee_estimate": _parse_int(row.get("total employee estimate")),
            "ingested_at": datetime.now(tz=timezone.utc).isoformat(),
        }
        return NormalizedDoc(id=source_id, tier=tier, body=body)
