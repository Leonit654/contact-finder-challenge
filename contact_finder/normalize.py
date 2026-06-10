"""Name/email normalization and person-identity matching.

All matching is rule-based and explainable on purpose: a human reviewer must be
able to see WHY two records were treated as the same person (PLAN.md: Quality).
"""
from __future__ import annotations

import re

# Small, conservative nickname map — only unambiguous, common diminutives.
NICKNAMES = {
    "bob": "robert", "bobby": "robert", "rob": "robert",
    "bill": "william", "will": "william",
    "jim": "james", "jimmy": "james",
    "mike": "michael",
    "tom": "thomas", "tommy": "thomas",
    "dan": "daniel", "danny": "daniel",
    "steve": "steven",
    "jeff": "jeffrey",
    "greg": "gregory",
    "kathy": "katherine", "kate": "katherine",
    "liz": "elizabeth", "beth": "elizabeth",
}

TITLES = {"dr", "mr", "mrs", "ms", "miss", "prof"}

# Inboxes that belong to the business, not a person — never a decision-maker
# contact on their own.
GENERIC_INBOXES = {
    "info", "office", "contact", "sales", "admin", "hello", "support",
    "billing", "accounts", "team", "mail", "enquiries", "inquiries", "service",
}

MATCH_STRONG = "strong"      # exact, initial+surname, nickname+surname
MATCH_WEAK = "weak"          # first name only — suggestive, never sufficient alone
MATCH_NONE = "none"
MATCH_CONFLICT = "conflict"  # two distinct full names — cannot be the same person


def split_name_and_role(raw: str) -> tuple[str, str | None]:
    """Listing names like 'Jeff (manager)' carry an inline role — split it out."""
    m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", raw.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return raw.strip(), None


def name_tokens(raw: str | None) -> list[str]:
    if not raw:
        return []
    tokens = re.findall(r"[a-z]+", raw.lower())
    return [t for t in tokens if t not in TITLES]


def _canonical_first(token: str) -> str:
    return NICKNAMES.get(token, token)


def _first_names_agree(a: str, b: str) -> bool:
    if _canonical_first(a) == _canonical_first(b):
        return True
    # Initial vs full name: "s" agrees with "sean".
    return (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b))


def match_names(a: str | None, b: str | None) -> str:
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return MATCH_NONE
    if ta == tb:
        return MATCH_STRONG
    full_a, full_b = len(ta) >= 2, len(tb) >= 2
    if full_a and full_b:
        if ta[-1] == tb[-1] and _first_names_agree(ta[0], tb[0]):
            return MATCH_STRONG
        return MATCH_CONFLICT
    # At least one side is a single token (a first name, or a bare surname).
    single, other = (ta[0], tb) if not full_a else (tb[0], ta)
    if _first_names_agree(single, other[0]) or single == other[-1]:
        return MATCH_WEAK
    return MATCH_NONE


def is_generic_inbox(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    local = email.split("@", 1)[0].lower()
    parts = [p for p in re.split(r"[._\-+]", local) if p]
    return bool(parts) and parts[0] in GENERIC_INBOXES


def email_name_match(email: str | None, person_name: str | None) -> str:
    """How well an email's local part supports belonging to a person.

    d.ortega@... vs 'Daniel Ortega' -> strong; karen@... vs 'Karen Liu' -> weak.
    Generic inboxes never match a person.
    """
    if not email or "@" not in email or is_generic_inbox(email):
        return MATCH_NONE
    parts = [p for p in re.split(r"[._\-+0-9]+", email.split("@", 1)[0].lower()) if p]
    tokens = name_tokens(person_name)
    if not parts or not tokens:
        return MATCH_NONE
    first, last = tokens[0], tokens[-1]
    if len(parts) >= 2 and parts[-1] == last and _first_names_agree(parts[0], first):
        return MATCH_STRONG
    if len(parts) == 1:
        single = parts[0]
        if single in (first + last, first[0] + last):
            return MATCH_STRONG
        if _first_names_agree(single, first) or single == last:
            return MATCH_WEAK
    return MATCH_NONE
