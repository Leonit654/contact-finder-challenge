# Contact Finder — plan-first challenge submission

Given only `company_name` + `mailing_address` for ~1,000 unpaid small-business accounts, find the
right decision-maker to drive payment — with confidence scoring, provenance for every value, and
honest "cannot verify" handling. Built against the challenge's three mocked providers
(registry / listing / enrichment); no real lookups.

**Read in this order:** [`PLAN.md`](PLAN.md) (committed before the clarifications were opened —
see git history), its post-clarification addendum at the bottom, then this README.

## Run it

Python 3.10+, standard library only — nothing to install.

```bash
python3 -m contact_finder            # writes out/contacts.csv and out/contacts.jsonl
python3 -m unittest discover -s tests
```

Sample run over the 30-row CSV: **8 auto-accepted, 22 → human review** with reason codes.
That ratio is deliberate: the success metric is precision over recall, and the fixtures
intentionally contain rows that *should not* produce a confident contact.

- `out/contacts.csv` — one row per input company: `contact_name`, `contact_role`,
  `contact_email_or_phone`, `confidence_score` (0–100), `source` (provenance URLs),
  `needs_human_review`, `review_reasons`.
- `out/contacts.jsonl` — the full audit trail per row: every source record considered, so a
  reviewer can pick up exactly where the pipeline stopped.
- `--suppression <file>` — opt-out list (one company per line); suppressed companies are never
  even looked up.

## How the build follows the plan

| PLAN.md stage | Where it lives |
|---|---|
| Ingest & canonicalize | `pipeline.load_companies`, `normalize.py` |
| Suppression pre-filter (compliance) | `pipeline.load_suppression` — runs before any lookup |
| Source fan-out, dumb adapters | `providers.py` — one adapter per provider, normalize only, never score |
| Entity / person resolution | `resolve.build_candidates` — nickname (Bob↔Robert), initial (S.↔Sean), and email-localpart (d.ortega↔Daniel Ortega) matching; conflicting names never merge |
| Role ranking (persona order from clarifications) | `scoring.classify_role`, `pipeline._choose` — AP → owner → finance → office manager |
| Explainable scoring with hard caps | `scoring.py` — every constant is named and motivated |
| Threshold decision + emit | `pipeline.find_contact` — `< 70` → empty contact + review, per CLARIFICATIONS.md |

## How confidence is scored (and why)

Independent agreement is the only path to a high score:

- Base points per provider (registry 40 / listing 25 / enrichment 25 — enrichment drops to 10
  when the vendor's own confidence is < 60: a weak lead, not evidence).
- Agreement bonuses when sources corroborate the same person (+15 strong, +5 weak match),
  +5 when two providers report the same phone.
- Role points per the clarified persona order.
- **Hard caps that no bonus can beat**: single uncorroborated source ≤ 60, registered agent ≤ 55
  (an agent-for-service is not a decision-maker), conflicting sources ≤ 55 (flagged, never
  averaged), no identified person ≤ 50, max score 95 — we never claim certainty.
- Generic inboxes (`info@`, `office@`, `sales@`…) are never emitted as a decision-maker's contact.

Worked examples from the fixtures: *Ironclad Welding Shop* — registry "Robert Kowalski" + listing
"Bob Kowalski" + matching email and phone → 95, accepted. *Coastal Breeze Pool Service* — registry
and listing name two different people → capped, `conflicting_evidence`, review. *Northgate HVAC* —
only a registered agent → capped, review. *Riverside Print & Sign* — a lone `info@` guess at
vendor-confidence 41 → 10, review.

## What changed after the clarifications

Recorded as a separate commit in [`PLAN.md`](PLAN.md)'s addendum: persona order corrected to
AP-first (I had assumed owner-first), threshold fixed at 70 with the mandated empty-contact
behavior, the inference tier dropped (mocks only), US-only confirmed, and suppression promoted
from a clarifying question to a built stage.

## How I directed AI on this

Built with Claude Code. The direction that mattered: enforcing the challenge's gate (PLAN.md was
written and committed before the clarifications or mocks were opened — the AI was explicitly kept
away from those files in Stage A), deciding the scoring stance and caps myself in the plan before
any code existed, and reviewing each stage against the plan rather than letting the tool
free-build. Commit history mirrors that sequence.

## Honest limitations / next steps with real providers

- Entity matching is 1.0 by construction here (fixtures are keyed by exact company name). With
  real sources, `resolve.py` gains a company-match gate scored on name + address agreement — the
  most dangerous failure mode is confidently enriching the wrong same-named business.
- Provider responses would be cached per `(source, query)` for idempotency, rate limits, and
  audit; stages would run as queued workers for ~1,000+ rows.
- Phone outreach would need line-type detection (mobile vs office) before any call list ships
  (TCPA), and the suppression list would sync from the CRM rather than a flat file.
