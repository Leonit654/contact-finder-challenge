import unittest

from contact_finder.normalize import (
    MATCH_CONFLICT,
    MATCH_NONE,
    MATCH_STRONG,
    MATCH_WEAK,
    email_name_match,
    is_generic_inbox,
    match_names,
    split_name_and_role,
)


class MatchNamesTest(unittest.TestCase):
    def test_exact_match_is_strong(self):
        self.assertEqual(match_names("Daniel Ortega", "Daniel Ortega"), MATCH_STRONG)

    def test_initial_plus_surname_is_strong(self):
        self.assertEqual(match_names("S. Murphy", "Sean Murphy"), MATCH_STRONG)

    def test_nickname_plus_surname_is_strong(self):
        self.assertEqual(match_names("Bob Kowalski", "Robert Kowalski"), MATCH_STRONG)

    def test_titles_are_ignored(self):
        self.assertEqual(match_names("Dr. Emily Hart", "Emily Hart"), MATCH_STRONG)

    def test_first_name_only_is_weak(self):
        self.assertEqual(match_names("Jeff", "Jeff Daniels"), MATCH_WEAK)

    def test_distinct_full_names_conflict(self):
        self.assertEqual(match_names("Tina Alvarez", "Marcus Webb"), MATCH_CONFLICT)

    def test_same_surname_different_first_conflicts(self):
        self.assertEqual(match_names("Karen Liu", "David Liu"), MATCH_CONFLICT)

    def test_empty_is_none(self):
        self.assertEqual(match_names(None, "Karen Liu"), MATCH_NONE)


class EmailNameMatchTest(unittest.TestCase):
    def test_initial_dot_surname_is_strong(self):
        self.assertEqual(
            email_name_match("d.ortega@cedarridge.com", "Daniel Ortega"), MATCH_STRONG
        )

    def test_first_name_only_is_weak(self):
        self.assertEqual(email_name_match("karen@bayview.com", "Karen Liu"), MATCH_WEAK)

    def test_nickname_local_part_is_weak(self):
        self.assertEqual(
            email_name_match("bob@ironclad.com", "Robert Kowalski"), MATCH_WEAK
        )

    def test_generic_inbox_never_matches(self):
        self.assertEqual(email_name_match("info@shop.com", "Ina Fox"), MATCH_NONE)

    def test_unrelated_local_part_is_none(self):
        self.assertEqual(email_name_match("zelda@shop.com", "Karen Liu"), MATCH_NONE)


class HelpersTest(unittest.TestCase):
    def test_generic_inbox_detection(self):
        self.assertTrue(is_generic_inbox("office@sunbeltroofingaz.com"))
        self.assertTrue(is_generic_inbox("sales@anchormarine.co"))
        self.assertFalse(is_generic_inbox("d.ortega@cedarridgeplumbing.com"))

    def test_split_inline_role(self):
        self.assertEqual(split_name_and_role("Jeff (manager)"), ("Jeff", "manager"))
        self.assertEqual(split_name_and_role("Maria Gomez"), ("Maria Gomez", None))


if __name__ == "__main__":
    unittest.main()
