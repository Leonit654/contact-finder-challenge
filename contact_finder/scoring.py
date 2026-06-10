"""Confidence scoring: explainable, monotonic rules with hard caps.

The threshold comes from CLARIFICATIONS.md. The caps implement the plan's
stance that some kinds of evidence can never, on their own, justify
auto-accept — independent agreement is the only path to a high score.
"""
from __future__ import annotations

import re

from .models import Candidate, SourceRecord
from .normalize import is_generic_inbox

THRESHOLD = 70  # CLARIFICATIONS.md: < 70 -> empty contact + needs_human_review
MAX_SCORE = 95  # we never claim certainty

SOURCE_POINTS = {"registry": 40, "listing": 25, "enrichment": 25}
ENRICHMENT_MIN_SELF_CONFIDENCE = 60  # vendor self-report below this = weak lead
ENRICHMENT_WEAK_POINTS = 10
AGREEMENT_BONUS = {"strong": 15, "weak": 5}
PHONE_CORROBORATION_BONUS = 5

# CLARIFICATIONS.md persona order: AP > owner/founder > CFO/finance > office mgr.
ROLE_TIERS = {"ap": 1, "owner": 2, "finance": 3, "office": 4}
ROLE_POINTS = {"ap": 12, "owner": 10, "finance": 8, "office": 5}

CAP_SINGLE_SOURCE = 60     # one source is a hypothesis, not a verified contact
CAP_REGISTERED_AGENT = 55  # an agent-for-service is not a decision-maker
CAP_CONFLICT = 55          # sources naming different people: flag, never average
CAP_NO_PERSON = 50         # a channel without a person is not a decision-maker


def classify_role(role: str | None) -> str | None:
    if not role:
        return None
    r = role.lower()
    if "registered agent" in r or r == "agent":
        return "agent"
    if "payable" in r or r in ("ap", "ap manager"):
        return "ap"
    if any(k in r for k in ("owner", "founder", "president", "principal",
                            "proprietor", "ceo")):
        return "owner"
    if any(k in r for k in ("cfo", "finance", "controller", "treasurer")):
        return "finance"
    if "manager" in r:
        return "office"
    return None


def _source_points(record: SourceRecord) -> int:
    if record.provider == "enrichment":
        self_conf = record.provider_confidence or 0
        if self_conf < ENRICHMENT_MIN_SELF_CONFIDENCE:
            return ENRICHMENT_WEAK_POINTS
    return SOURCE_POINTS.get(record.provider, 0)


def _phone_corroborated(records: list[SourceRecord]) -> bool:
    seen: dict[str, set[str]] = {}
    for r in records:
        if r.phone:
            digits = re.sub(r"\D", "", r.phone)
            seen.setdefault(digits, set()).add(r.provider)
    return any(len(providers) >= 2 for providers in seen.values())


def _base_points(records: list[SourceRecord]) -> int:
    best_per_provider: dict[str, int] = {}
    for r in records:
        pts = _source_points(r)
        if pts > best_per_provider.get(r.provider, -1):
            best_per_provider[r.provider] = pts
    score = sum(best_per_provider.values())
    if _phone_corroborated(records):
        score += PHONE_CORROBORATION_BONUS
    return score


def score_candidate(cand: Candidate, has_conflict: bool) -> tuple[int, list[str]]:
    reasons: list[str] = []
    score = _base_points(cand.records)
    for level in cand.agreement.values():
        score += AGREEMENT_BONUS.get(level, 0)

    tier = classify_role(cand.role)
    if tier == "agent":
        reasons.append("role_not_decision_maker")
        score = min(score, CAP_REGISTERED_AGENT)
    elif tier:
        score += ROLE_POINTS[tier]

    if len({r.provider for r in cand.records}) == 1:
        reasons.append("single_uncorroborated_source")
        score = min(score, CAP_SINGLE_SOURCE)
    if has_conflict:
        reasons.append("conflicting_evidence")
        score = min(score, CAP_CONFLICT)
    return min(score, MAX_SCORE), reasons


def score_company_evidence(records: list[SourceRecord]) -> tuple[int, list[str]]:
    """No person was identified — only company-level channels (bare phones,
    generic inboxes). Capped well below the threshold by design."""
    reasons = ["no_decision_maker_identified"]
    emails = [r.email for r in records if r.email]
    if emails and all(is_generic_inbox(e) for e in emails):
        reasons.append("generic_contact_only")
    return min(_base_points(records), CAP_NO_PERSON), reasons
