"""Data shapes for the contact-finder pipeline.

Every value that can reach the output carries provenance: the provider it came
from and that provider's source_url. No value without a citation (PLAN.md:
Quality).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Company:
    name: str
    mailing_address: str


@dataclass(frozen=True)
class SourceRecord:
    """One provider's answer for one company, normalized to a common shape."""

    provider: str  # "registry" | "listing" | "enrichment"
    source_url: str
    person_name: str | None = None
    role: str | None = None
    email: str | None = None
    phone: str | None = None
    # The enrichment vendor's self-reported confidence. A lead-quality hint,
    # never our confidence_score (PLAN.md: vendors are leads, not verification).
    provider_confidence: int | None = None


@dataclass
class Candidate:
    """A person hypothesis assembled from one or more agreeing source records.

    `agreement` maps provider -> how its record matched this person
    ("seed" for the record that created the candidate, else "strong"/"weak").
    """

    display_name: str | None
    role: str | None
    records: list[SourceRecord] = field(default_factory=list)
    agreement: dict[str, str] = field(default_factory=dict)


@dataclass
class ContactResult:
    """One output row. Below-threshold rows keep their evidence for reviewers
    but never carry a contact channel (CLARIFICATIONS.md mandate)."""

    company: Company
    contact_name: str = ""
    contact_role: str = ""
    contact_email_or_phone: str = ""
    confidence_score: int = 0
    sources: list[str] = field(default_factory=list)
    needs_human_review: bool = True
    review_reasons: list[str] = field(default_factory=list)
    evidence: list[SourceRecord] = field(default_factory=list)
