"""End-to-end contract tests against the real challenge fixtures.

These pin the behaviors CLARIFICATIONS.md and mocks/README.md require:
below-threshold rows carry no contact, every emitted value has provenance,
and the deliberate trap rows (conflict, registered agent, generic inboxes,
missing companies) land in the review queue instead of the output.
"""
import csv
import io
import tempfile
import unittest
from pathlib import Path

from contact_finder.pipeline import (
    CSV_COLUMNS,
    THRESHOLD,
    find_contact,
    load_companies,
    run,
    write_csv,
)
from contact_finder.models import Company
from contact_finder.providers import MockProviderSet

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "data" / "companies.csv"
FIXTURES = ROOT / "mocks" / "enrichment_responses.json"


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = run(COMPANIES, FIXTURES)
        cls.by_name = {r.company.name: r for r in cls.results}

    def test_every_input_row_gets_a_result(self):
        self.assertEqual(len(self.results), len(load_companies(COMPANIES)))

    def test_accepted_rows_meet_threshold_with_channel_and_provenance(self):
        accepted = [r for r in self.results if not r.needs_human_review]
        self.assertTrue(accepted, "expected some auto-accepted rows")
        for r in accepted:
            self.assertGreaterEqual(r.confidence_score, THRESHOLD)
            self.assertTrue(r.contact_email_or_phone)
            self.assertTrue(r.contact_name)
            self.assertTrue(
                all(s.startswith("mock://") for s in r.sources) and r.sources,
                f"{r.company.name} lacks provenance",
            )

    def test_review_rows_never_carry_a_contact(self):
        for r in self.results:
            if r.needs_human_review:
                self.assertEqual(r.contact_email_or_phone, "", r.company.name)

    def test_agreeing_sources_score_high(self):
        cedar = self.by_name["Cedar Ridge Plumbing LLC"]
        self.assertFalse(cedar.needs_human_review)
        self.assertEqual(cedar.contact_name, "Daniel Ortega")
        self.assertEqual(
            cedar.contact_email_or_phone, "d.ortega@cedarridgeplumbing.com"
        )
        self.assertEqual(len(cedar.sources), 3, "all three providers should back it")

    def test_nickname_variants_merge_instead_of_splitting(self):
        ironclad = self.by_name["Ironclad Welding Shop"]
        self.assertFalse(ironclad.needs_human_review)
        self.assertEqual(ironclad.contact_name, "Robert Kowalski")

    def test_conflicting_sources_go_to_review(self):
        coastal = self.by_name["Coastal Breeze Pool Service"]
        self.assertTrue(coastal.needs_human_review)
        self.assertIn("conflicting_evidence", coastal.review_reasons)

    def test_registered_agent_is_not_a_decision_maker(self):
        northgate = self.by_name["Northgate HVAC Services"]
        self.assertTrue(northgate.needs_human_review)
        self.assertIn("role_not_decision_maker", northgate.review_reasons)

    def test_generic_inbox_guess_goes_to_review(self):
        riverside = self.by_name["Riverside Print & Sign"]
        self.assertTrue(riverside.needs_human_review)
        self.assertIn("generic_contact_only", riverside.review_reasons)

    def test_company_absent_from_all_sources_is_cannot_verify(self):
        redwood = self.by_name["Redwood Cabinetry"]
        self.assertTrue(redwood.needs_human_review)
        self.assertEqual(redwood.review_reasons, ["no_candidates"])
        self.assertEqual(redwood.sources, [])


class SuppressionTest(unittest.TestCase):
    def test_suppressed_company_is_never_looked_up(self):
        providers = MockProviderSet(FIXTURES)
        company = Company("Cedar Ridge Plumbing LLC", "4821 Maple Ave, Lincoln, NE")
        result = find_contact(company, providers, {"cedar ridge plumbing llc"})
        self.assertTrue(result.needs_human_review)
        self.assertEqual(result.review_reasons, ["suppressed"])
        self.assertEqual(result.evidence, [])
        self.assertEqual(result.contact_email_or_phone, "")


class OutputContractTest(unittest.TestCase):
    def test_csv_has_required_columns(self):
        results = run(COMPANIES, FIXTURES)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "contacts.csv"
            write_csv(results, out)
            with open(out, encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))
        self.assertEqual(rows[0], CSV_COLUMNS)
        self.assertEqual(len(rows) - 1, len(results))
        for required in ("contact_name", "contact_role", "contact_email_or_phone",
                         "confidence_score", "source", "needs_human_review"):
            self.assertIn(required, rows[0])


if __name__ == "__main__":
    unittest.main()
