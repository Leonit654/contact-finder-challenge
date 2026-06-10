import unittest

from contact_finder.models import Candidate, SourceRecord
from contact_finder.scoring import (
    CAP_NO_PERSON,
    CAP_REGISTERED_AGENT,
    CAP_SINGLE_SOURCE,
    MAX_SCORE,
    score_candidate,
    score_company_evidence,
)


def _record(provider, **kwargs):
    return SourceRecord(provider=provider, source_url=f"mock://{provider}/x", **kwargs)


def _candidate(records, agreement, role=None):
    return Candidate(
        display_name="Jane Doe", role=role, records=records, agreement=agreement
    )


class ScoreCandidateTest(unittest.TestCase):
    def test_corroboration_beats_single_source(self):
        single = _candidate(
            [_record("registry", person_name="Jane Doe", role="Owner")],
            {"registry": "seed"},
            role="Owner",
        )
        corroborated = _candidate(
            [
                _record("registry", person_name="Jane Doe", role="Owner"),
                _record("listing", person_name="Jane Doe", phone="+1-555-0100"),
            ],
            {"registry": "seed", "listing": "strong"},
            role="Owner",
        )
        single_score, _ = score_candidate(single, has_conflict=False)
        corroborated_score, _ = score_candidate(corroborated, has_conflict=False)
        self.assertGreater(corroborated_score, single_score)

    def test_single_source_is_capped(self):
        cand = _candidate(
            [_record("registry", person_name="Jane Doe", role="Owner")],
            {"registry": "seed"},
            role="Owner",
        )
        score, reasons = score_candidate(cand, has_conflict=False)
        self.assertLessEqual(score, CAP_SINGLE_SOURCE)
        self.assertIn("single_uncorroborated_source", reasons)

    def test_registered_agent_is_capped_and_flagged(self):
        cand = _candidate(
            [
                _record("registry", person_name="Jane Doe", role="Registered Agent"),
                _record("listing", person_name="Jane Doe", phone="+1-555-0100"),
            ],
            {"registry": "seed", "listing": "strong"},
            role="Registered Agent",
        )
        score, reasons = score_candidate(cand, has_conflict=False)
        self.assertLessEqual(score, CAP_REGISTERED_AGENT)
        self.assertIn("role_not_decision_maker", reasons)

    def test_conflict_is_capped_and_flagged(self):
        cand = _candidate(
            [
                _record("registry", person_name="Jane Doe", role="Owner"),
                _record("listing", person_name="Jane Doe", phone="+1-555-0100"),
            ],
            {"registry": "seed", "listing": "strong"},
            role="Owner",
        )
        score, reasons = score_candidate(cand, has_conflict=True)
        self.assertLessEqual(score, 55)
        self.assertIn("conflicting_evidence", reasons)

    def test_weak_vendor_self_confidence_scores_below_strong(self):
        def with_confidence(value):
            return _candidate(
                [
                    _record("registry", person_name="Jane Doe", role="Owner"),
                    _record("enrichment", email="j.doe@x.com", provider_confidence=value),
                ],
                {"registry": "seed", "enrichment": "strong"},
                role="Owner",
            )
        weak_score, _ = score_candidate(with_confidence(40), has_conflict=False)
        strong_score, _ = score_candidate(with_confidence(85), has_conflict=False)
        self.assertGreater(strong_score, weak_score)

    def test_score_never_claims_certainty(self):
        cand = _candidate(
            [
                _record("registry", person_name="Jane Doe", role="Owner"),
                _record("listing", person_name="Jane Doe", phone="+1-555-0100"),
                _record(
                    "enrichment",
                    email="j.doe@x.com",
                    phone="+1-555-0100",
                    provider_confidence=99,
                ),
            ],
            {"registry": "seed", "listing": "strong", "enrichment": "strong"},
            role="Owner",
        )
        score, _ = score_candidate(cand, has_conflict=False)
        self.assertLessEqual(score, MAX_SCORE)


class ScoreCompanyEvidenceTest(unittest.TestCase):
    def test_no_person_is_capped_below_threshold(self):
        records = [
            _record("listing", phone="+1-555-0100"),
            _record("enrichment", email="office@x.com", phone="+1-555-0100",
                    provider_confidence=66),
        ]
        score, reasons = score_company_evidence(records)
        self.assertLessEqual(score, CAP_NO_PERSON)
        self.assertIn("no_decision_maker_identified", reasons)

    def test_generic_only_inbox_is_flagged(self):
        records = [_record("enrichment", email="info@x.com", provider_confidence=41)]
        _, reasons = score_company_evidence(records)
        self.assertIn("generic_contact_only", reasons)


if __name__ == "__main__":
    unittest.main()
