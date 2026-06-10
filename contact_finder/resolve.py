"""Person resolution: group per-provider records into person candidates.

With real providers this stage would also gate on company entity-match
(name + address agreement) before believing a record — the most dangerous
failure is matching the wrong company. The mock fixtures are keyed by exact
company name, so entity match is 1.0 by construction; the stage stays explicit
here so the design carries over to real sources.
"""
from __future__ import annotations

from .models import Candidate, SourceRecord
from .normalize import (
    MATCH_NONE,
    MATCH_STRONG,
    MATCH_WEAK,
    email_name_match,
    is_generic_inbox,
    match_names,
)

# Identity trust order: registries are best at "who", listings next, vendors last.
_IDENTITY_ORDER = {"registry": 0, "listing": 1, "enrichment": 2}
_LEVEL_RANK = {MATCH_STRONG: 2, MATCH_WEAK: 1}


def build_candidates(
    records: list[SourceRecord],
) -> tuple[list[Candidate], list[SourceRecord]]:
    """Returns (person candidates, leftover company-level records).

    Records naming a person seed or join candidates. Personless records whose
    (non-generic) email is consistent with a candidate's name attach to that
    candidate. Personless, generic records — bare business phones, info@
    inboxes — stay company-level evidence: they are never a decision-maker
    contact on their own.
    """
    named = sorted(
        (r for r in records if r.person_name),
        key=lambda r: _IDENTITY_ORDER.get(r.provider, 9),
    )
    candidates: list[Candidate] = []
    for record in named:
        for cand in candidates:
            level = match_names(cand.display_name, record.person_name)
            if level in (MATCH_STRONG, MATCH_WEAK):
                cand.records.append(record)
                cand.agreement[record.provider] = level
                # Keep the most complete name and any explicit role we learn.
                if len(record.person_name or "") > len(cand.display_name or ""):
                    cand.display_name = record.person_name
                cand.role = cand.role or record.role
                break
        else:
            candidates.append(
                Candidate(
                    display_name=record.person_name,
                    role=record.role,
                    records=[record],
                    agreement={record.provider: "seed"},
                )
            )

    leftovers: list[SourceRecord] = []
    for record in records:
        if record.person_name:
            continue
        best, best_level = None, MATCH_NONE
        if record.email and not is_generic_inbox(record.email):
            for cand in candidates:
                level = email_name_match(record.email, cand.display_name)
                if _LEVEL_RANK.get(level, 0) > _LEVEL_RANK.get(best_level, 0):
                    best, best_level = cand, level
        if best:
            best.records.append(record)
            best.agreement[record.provider] = best_level
        else:
            leftovers.append(record)
    return candidates, leftovers
