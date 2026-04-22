"""Domain enums.

Centralized so every layer (router, ES engine, reranker, UI contract)
agrees on the exact vocabulary.
"""

from __future__ import annotations

from enum import StrEnum


class TierCountry(StrEnum):
    """Countries with dedicated indices. Everything else routes to `row`."""

    US = "us"
    IN = "in"
    GB = "gb"
    DE = "de"
    FR = "fr"
    BR = "br"
    AR = "ar"
    JP = "jp"
    CN = "cn"
    CA = "ca"
    ROW = "row"


class SizeBucket(StrEnum):
    """Standard employee-count buckets as they appear in the dataset."""

    TINY = "1-10"
    SMALL = "11-50"
    SMALL_MID = "51-200"
    MID = "201-500"
    MID_LARGE = "501-1000"
    LARGE = "1001-5000"
    VERY_LARGE = "5001-10000"
    ENTERPRISE = "10001+"


class SortField(StrEnum):
    RELEVANCE = "relevance"
    NAME = "name"
    SIZE = "size"
    FOUNDED = "founded"


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"
