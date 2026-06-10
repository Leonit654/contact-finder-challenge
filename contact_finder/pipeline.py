"""Orchestration: ingest -> suppress -> lookup -> resolve -> score -> emit.

Stages mirror PLAN.md. Every emitted value is backed by at least one
source_url; rows below the threshold come back with an empty contact channel
and needs_human_review=true, with reason codes and the full evidence trail so
a reviewer can pick up where the pipeline stopped.
"""
from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path

from .models import Company, ContactResult
from .normalize import is_generic_inbox, name_tokens
from .providers import MockProviderSet
from .resolve import build_candidates
from .scoring import (
    ROLE_TIERS,
    THRESHOLD,
    classify_role,
    score_candidate,
    score_company_evidence,
)

CSV_COLUMNS = [
    "company_name",
    "contact_name",
    "contact_role",
    "contact_email_or_phone",
    "confidence_score",
    "source",
    "needs_human_review",
    "review_reasons",
]


def load_companies(csv_path: str | Path) -> list[Company]:
    with open(csv_path, encoding="utf-8", newline="") as f:
        return [
            Company(name=row["company_name"].strip(),
                    mailing_address=row["mailing_address"].strip())
            for row in csv.DictReader(f)
            if row.get("company_name", "").strip()
        ]


def load_suppression(path: str | Path | None) -> set[str]:
    """Opt-out / suppression list: one company name per line, '#' comments.
    Compliance pre-filter — suppressed companies are never even looked up."""
    if not path or not Path(path).exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {
            line.strip().lower()
            for line in f
            if line.strip() and not line.startswith("#")
        }


def _choose(candidates):
    """Persona priority from CLARIFICATIONS.md, then provider coverage."""
    def rank(cand):
        tier = classify_role(cand.role)
        tier_rank = 6 if tier == "agent" else ROLE_TIERS.get(tier, 5)
        return (tier_rank, -len({r.provider for r in cand.records}))
    return min(candidates, key=rank)


def _pick_channel(cand) -> str:
    """Email preferred; generic inboxes are never a person's channel."""
    for r in cand.records:
        if r.email and not is_generic_inbox(r.email):
            return r.email
    for r in cand.records:
        if r.phone:
            return r.phone
    return ""


def find_contact(
    company: Company, providers: MockProviderSet, suppressed: set[str]
) -> ContactResult:
    result = ContactResult(company=company)

    if company.name.lower() in suppressed:
        result.review_reasons = ["suppressed"]
        return result

    records = providers.lookup(company.name)
    result.evidence = records
    if not records:
        result.review_reasons = ["no_candidates"]
        return result

    candidates, _leftovers = build_candidates(records)
    if candidates:
        full_named = [c for c in candidates if len(name_tokens(c.display_name)) >= 2]
        chosen = _choose(candidates)
        score, reasons = score_candidate(chosen, has_conflict=len(full_named) >= 2)
        channel = _pick_channel(chosen)
        result.contact_name = chosen.display_name or ""
        result.contact_role = chosen.role or ""
        result.sources = [r.source_url for r in chosen.records]
        if not channel:
            reasons.append("no_contact_channel")
    else:
        score, reasons = score_company_evidence(records)
        channel = ""
        result.sources = [r.source_url for r in records]

    result.confidence_score = score
    result.needs_human_review = score < THRESHOLD or not channel
    if score < THRESHOLD:
        reasons.append("below_threshold")
    result.review_reasons = reasons
    # CLARIFICATIONS.md: below threshold -> empty contact, never a fabricated one.
    result.contact_email_or_phone = "" if result.needs_human_review else channel
    return result


def run(
    companies_csv: str | Path,
    fixtures_path: str | Path,
    suppression_path: str | Path | None = None,
) -> list[ContactResult]:
    providers = MockProviderSet(fixtures_path)
    suppressed = load_suppression(suppression_path)
    return [
        find_contact(company, providers, suppressed)
        for company in load_companies(companies_csv)
    ]


def write_csv(results: list[ContactResult], path: str | Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for r in results:
            writer.writerow([
                r.company.name,
                r.contact_name,
                r.contact_role,
                r.contact_email_or_phone,
                r.confidence_score,
                ";".join(r.sources),
                str(r.needs_human_review).lower(),
                ";".join(r.review_reasons),
            ])


def write_jsonl(results: list[ContactResult], path: str | Path) -> None:
    """Full audit trail per row — everything a human reviewer needs."""
    with open(path, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(dataclasses.asdict(r)) + "\n")


def summarize(results: list[ContactResult]) -> str:
    accepted = [r for r in results if not r.needs_human_review]
    review = [r for r in results if r.needs_human_review]
    lines = [
        f"rows: {len(results)}",
        f"auto-accepted (confidence >= {THRESHOLD}): {len(accepted)}",
        f"needs_human_review: {len(review)}",
        "",
        "accepted:",
    ]
    for r in accepted:
        lines.append(
            f"  {r.company.name}: {r.contact_name} ({r.contact_role}) "
            f"{r.contact_email_or_phone} [{r.confidence_score}]"
        )
    lines.append("")
    lines.append("review queue by reason:")
    by_reason: dict[str, int] = {}
    for r in review:
        for reason in r.review_reasons:
            by_reason[reason] = by_reason.get(reason, 0) + 1
    for reason, count in sorted(by_reason.items(), key=lambda kv: -kv[1]):
        lines.append(f"  {reason}: {count}")
    return "\n".join(lines)
