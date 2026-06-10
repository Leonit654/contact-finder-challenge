# PLAN.md — Contact Finder

> Stage A. Written and committed **before** reading `CLARIFICATIONS.md` or anything in `mocks/`.
> Input per company: `company_name` + `mailing_address` only (see sample CSV). Goal: the right
> decision-maker (owner / CFO / AP manager / office manager) to drive payment — a collections
> context, which shapes every tradeoff below.

## Architecture

A staged pipeline where every stage writes its output **plus the evidence for it**, so any value
in the final output is traceable backwards:

```
ingest → canonicalize → source fan-out → entity resolution → role ranking → score & decide → emit
                                                                                  ↘ human-review queue
```

- **Ingest & canonicalize**: parse the CSV; normalize the company name (strip legal suffixes
  LLC/Inc/Co for matching, keep the original for display) and the address into a canonical form.
  The address is the disambiguator — small-business names collide constantly ("Bayview Auto
  Repair" exists in dozens of cities), so `name + locality` is the join key everywhere downstream.
- **Source fan-out**: each source sits behind the same adapter interface,
  `lookup(company) -> [Candidate]`, where every candidate **field** carries
  `(value, source, retrieved_at)`. Adapters fetch; they never score.
- **Entity resolution**: before believing anything a source says, decide *is this result actually
  our company?* — name similarity + address agreement produce an explicit `entity_match` factor.
  A wrong-entity match is the most dangerous failure in the system, so this is a gate, not a hint.
- **Role ranking**: among people found, rank by decision power for AP at a small business:
  owner/principal > CFO/controller > AP manager > office manager. At <10 employees the owner
  usually *is* accounts payable.
- **Score & decide**: cross-source corroboration raises confidence; a single uncorroborated source
  stays capped. Emit one best contact per company **or** an explicit cannot-verify with a reason.
- **Emit**: per input row: contact fields, `confidence_score` 0–100, source provenance,
  `needs_human_review`. Plus a run summary (coverage, confidence distribution, review-queue size).

Production shape (not for this slice): queue workers per stage, a response cache keyed by
`(source, query)` for idempotency / rate limits / audit, resumable runs. For ~1,000 rows the
staging matters more than the infra — a single process is honestly fine.

## Sources & strategy

Source *kinds*, ordered by precision-per-effort, each with its failure mode. The strategy is a
waterfall with corroboration — never "first hit wins":

1. **Official business registries** (state SoS filings and equivalents): principals, officers,
   registered agents. High trust for *who owns this*; almost never an email/phone; lags reality
   (renamed/dissolved entities).
2. **The company's own web presence** (site found via name+address search → contact/about pages):
   the best source for *contact details the business chose to publish*. Fails by matching a
   similarly-named company's site (entity-resolution risk), or yielding only `info@` inboxes.
3. **Directories / map listings** (Google Business Profile-class, Yelp-class): a phone tied to
   the *address* — a strong corroborator and disambiguator; rarely names a decision-maker.
4. **B2B people-enrichment vendors** (Apollo/Clearbit-class): convenient role+email data; fails by
   staleness and by recycling *guesses* as facts. Treat as **leads to verify, never as
   verification**.
5. **Inference** (email-pattern guessing + MX/deliverability checks): last resort, always labeled
   as inference, confidence hard-capped, never auto-contact-eligible on its own.

Rules of evidence: one source = a hypothesis; two independent sources agreeing = evidence;
registry name + own-site email + directory phone converging on one person = high confidence.
Sources that **contradict** each other (two different "owners") get flagged for review — never
averaged away.

## Quality

- **Dedupe, two layers.** Input layer: canonical `(name, address)` key collapses duplicate rows.
  Candidate layer: the same person reached via two sources **merges and corroborates** (one
  contact, higher confidence) instead of emitting twice — person key = normalized name +
  overlapping email/phone.
- **Confidence score (0–100), explainable rules — not a black box** — so a reviewer can audit any
  number:
  `score = entity_match × (source_base + corroboration_bonus + role_certainty) − staleness_penalty`
  with hard caps: a single uncorroborated vendor value can't exceed ~60; pure inference can't
  exceed ~40, no matter what else is true.
- **Provenance**: no value without a citation. Every emitted field carries its source(s) and
  retrieval time. "Trust me" rows don't exist.
- **Cannot-verify is a first-class result**, not an empty cell, with a reason code:
  `no_candidates` / `below_threshold` / `conflicting_evidence` / `entity_match_uncertain` — all
  set `needs_human_review = true`.
- **False-positive stance**: in collections, confidently contacting the *wrong* person is the
  worst outcome — privacy harm, third-party disclosure risk, client brand damage — strictly worse
  than finding nothing. Default tuning is therefore precision over recall: abstain into the review
  queue rather than emit a plausible guess.

## Privacy / compliance

**Will:**
- Use official registries, what the business itself publishes, and licensed B2B data — with the
  lawful purpose recorded (AR collection on behalf of the client) and provenance + timestamps kept
  as the audit trail.
- Minimize: only decision-maker business contact data, only fields needed for outreach; retention
  bounded to the engagement; deletable on request.
- Treat sole proprietors as what they legally are — individuals. Their data is personal data even
  inside a "B2B" pipeline.

**Will not:**
- Scrape sources whose terms prohibit it (LinkedIn-class) or bypass technical controls; no
  gray-market data brokers; no consumer credit data.
- Present a guessed email as verified — inference is always labeled as such.
- Disclose the debt context during discovery (third-party disclosure rules bind even at the
  "finding contacts" stage — e.g., what a verification call is allowed to say).
- Reuse collected contacts beyond this engagement (purpose limitation).

Jurisdiction: the sample rows are US (FDCPA/TCPA lens), but a *global* logistics client may
include EU/UK debtors → those rows get a restricted source set (registries + own website only), a
documented legitimate-interest assessment, and no vendor enrichment.

## Clarifying questions

1. **What consumes the output — automated outreach or human collectors — and what does a wrong
   contact actually cost?**
   - Why it matters: this sets the precision/recall dial and the auto-accept threshold. A wrong
     contact inside an automated sequence is third-party disclosure risk at scale; a human dialer
     can absorb medium-confidence rows.
   - Default assumption: human-in-the-loop outreach, wrong contact treated as expensive →
     conservative thresholds, abstain liberally.
   - What changes: fully automated → require ≥2 independent corroborating sources to auto-accept
     and raise the threshold; human collectors → pass medium-confidence rows with reason codes;
     phone-first → add line-type detection (mobile vs office) before any call list ships.

2. **Are all ~1,000 debtor businesses US-based, or does the book include EU/UK rows?**
   - Why it matters: jurisdiction picks the rulebook (FDCPA/TCPA vs GDPR/PECR) and legally
     constrains which source classes I may use — per row, not globally.
   - Default assumption: US-only, since the sample CSV is all-US.
   - What changes: non-US rows run a restricted adapter set (registry + own website only), with a
     documented legitimate-interest basis and stricter retention.

3. **What does success look like numerically — coverage at what precision, and how much
   human-review capacity exists?**
   - Why it matters: "find the most contacts" and "never be wrong" are opposite tunings of the
     same pipeline, and review capacity decides where the `needs_human_review` threshold can sit.
   - Default assumption: optimize precision on auto-accepted rows (≳95%), best-effort coverage,
     review capacity for roughly the worst 20–30% of rows.
   - What changes: coverage-driven target → enable the inference tier and lower the threshold,
     with unverified rows clearly labeled; tiny review capacity → raise the auto-accept bar and
     return more cannot-verify; an explicit per-row budget → reorder the source waterfall by
     cost-per-verified-contact.

4. **Is there an existing enrichment stack or licensed vendor set I must use or avoid — and a
   suppression list (e.g., past complaints, do-not-contact)?**
   - Why it matters: licensed sources change both legality and architecture (their company IDs
     could become my canonical key); a suppression list is a hard compliance input, not a
     nice-to-have.
   - Default assumption: no existing stack; adapters are designed so any vendor slots in behind
     the same interface.
   - What changes: an existing vendor → its IDs become the canonical company key and the waterfall
     reorders around its strengths; a suppression list → becomes a pre-filter stage that runs
     before any lookup.

---

## Post-clarification addendum (Stage B — written after reading CLARIFICATIONS.md)

What the clarifications changed in the plan above, and what they confirmed:

1. **Persona priority corrected.** I assumed owner-first; the actual order is **AP manager →
   owner/founder → CFO/finance lead → office manager**. Ranking is implemented in that order.
   For this dataset of micro-businesses, registries rarely surface AP staff, so owner remains the
   practical top hit — the "owner usually *is* accounts payable" case from the plan.
2. **Threshold fixed at 70, with mandated behavior**: `confidence < 70` → empty
   `contact_email_or_phone` + `needs_human_review = true`. This replaces my "tunable threshold"
   assumption. My review-capacity question stays unanswered; the stated success metric confirms
   the plan's precision-over-recall stance (a high review rate on hard rows is a good result).
3. **Sources are exactly the three mock providers** (registry / listing / enrichment) behind the
   adapter interface from the plan — they map 1:1 onto source kinds 1–4. The inference tier
   (email-pattern guessing) is dropped: out of scope with mocks only. `provider_confidence` from
   the enrichment mock is treated as the vendor's self-report, never as my score (plan rule:
   vendors are leads to verify, not verification).
4. **US B2B only confirmed** → the per-row GDPR path from the plan is not built in this slice.
5. **Opt-out/suppression is mandatory**, not hypothetical (my question 4) → promoted to a built
   pre-filter stage that runs before any lookup.
6. **Still unanswered: who consumes the output** (my question 1) → my stated default stands:
   human-in-the-loop outreach, conservative auto-accept.
