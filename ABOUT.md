# ABOUT.md

## Why this role

I've worked both halves of this problem: backend/data engineering for financial platforms
(CARDO AI, Genpact) and agentic AI systems for an enterprise client at CGI — where most of my
time went into making LLM output trustworthy enough to act on. Collections is a domain where a
confident wrong answer lands on a real person, so "AI-native" has to mean building the
verification, provenance, and abstain machinery, not just the happy path.

## How you work with AI tools

Plan-first: I fix the architecture, tradeoffs, and acceptance criteria before the AI writes
anything, then direct it stage by stage and review each diff against the plan. Day to day that's
Claude Code for implementation, LangChain/LangGraph when the deliverable is itself an agent. On
this challenge: the AI was kept away from the gated files until PLAN.md was committed, and the
scoring stance (precision over recall, hard caps, abstain on doubt) was mine before any code
existed. I trust the model on mechanical breadth — implementation against a spec, tests,
edge-case sweeps — and override it on judgment and anything compliance-shaped: at CGI its first
design let the LLM decide when a multi-step task was complete; I replaced that with explicit
completion checks in the graph state, because the model grading its own work was exactly the
failure mode we were hired to remove.

## Your last project (structured — this is the pre-filter)

Agentic AI assistant workflows for an enterprise telecom client at CGI (LangGraph + RAG).

- **One ambiguity** you faced and how you resolved it:
  The spec said the assistant should "handle" failed downstream lookups — retry, skip, or
  escalate was undefined. I asked the client lead, shipped the conservative default while waiting
  (escalate to a human queue with the full tool-call trace), and documented the assumption in the
  PR. The answer came back "retry once, then escalate" — a one-line change.

- **One tradeoff** you made and why:
  Free-form ReAct agent vs a constrained LangGraph state machine. The free agent handled more
  demo cases; I chose the graph, trading coverage for debuggability — when a production run went
  wrong, support read state transitions instead of interpreting a model transcript.

- **One mistake** you made and what you changed:
  I shipped a RAG pipeline validated by eyeballing demo questions; in production it retrieved a
  stale policy doc and answered confidently from it. Fix: freshness rule at index time plus an
  eval set with stale-document traps. The habit change: no LLM feature ships without an eval
  harness, because eyeballing only tests the questions you thought to ask.

- **One review comment** that made you change your mind:
  On a PR adding a retry-with-the-LLM loop for malformed tool arguments: "don't ask the model to
  fix what a schema can reject." Schema validation caught it deterministically — and the retry
  loop had been hiding a prompt bug. I now keep hard validation outside the model; the hard caps
  in this challenge's scorer are the same instinct.

## Anything you'd improve about THIS challenge or our CLAUDE.md

- CLAUDE.md's "never use negative words in user-facing text" fights what this challenge rewards:
  honest cannot-verify states. I'd scope it to tone ("no blame, always a next step") rather than
  banning the vocabulary.
- `review-candidate.yml` pastes the raw PR diff into the reviewer prompt and regex-extracts
  "Weighted Score" from free text — a diff can address the reviewing model directly. I'd delimit
  the diff as untrusted data and have the model emit structured findings that a non-LLM step
  scores.
- The mock fixtures are keyed by exact `company_name`, which quietly removes the
  entity-resolution risk the plan worries about most. One trap row — same name, different city —
  would let the slice prove that gate instead of describing it.
