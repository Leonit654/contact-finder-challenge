"""Adapters from raw mock payloads to normalized SourceRecords.

Each adapter is deliberately dumb: fetch + normalize, never score (PLAN.md:
source fan-out). Swapping a mock for a real API touches only this file.
"""
from __future__ import annotations

import json
from pathlib import Path

from .models import SourceRecord
from .normalize import split_name_and_role


def _registry(payload: dict) -> SourceRecord:
    return SourceRecord(
        provider="registry",
        source_url=payload.get("source_url", ""),
        person_name=payload.get("name"),
        role=payload.get("role"),
    )


def _listing(payload: dict) -> SourceRecord:
    name, inline_role = None, None
    if payload.get("name"):
        name, inline_role = split_name_and_role(payload["name"])
    return SourceRecord(
        provider="listing",
        source_url=payload.get("source_url", ""),
        person_name=name,
        role=inline_role,
        phone=payload.get("phone"),
    )


def _enrichment(payload: dict) -> SourceRecord:
    return SourceRecord(
        provider="enrichment",
        source_url=payload.get("source_url", ""),
        email=payload.get("email"),
        phone=payload.get("phone"),
        provider_confidence=payload.get("provider_confidence"),
    )


_ADAPTERS = {"registry": _registry, "listing": _listing, "enrichment": _enrichment}


class MockProviderSet:
    """The three canned providers, queried like real ones: per company."""

    def __init__(self, fixtures_path: str | Path):
        with open(fixtures_path, encoding="utf-8") as f:
            self._responses = json.load(f)

    def lookup(self, company_name: str) -> list[SourceRecord]:
        company_payload = self._responses.get(company_name)
        if not company_payload:
            return []  # every provider came back empty: a real "not found"
        return [
            _ADAPTERS[provider](payload)
            for provider, payload in company_payload.items()
            if provider in _ADAPTERS and payload
        ]
