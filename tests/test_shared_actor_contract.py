"""Declaration ownership and JSON text validity use the same grammar."""
import unittest

from ds.actor_applicability import actor_owners
from ds.identity_contract import _subject_keys


class SharedActorContractTests(unittest.TestCase):
    def test_identity_does_not_bind_undeclared_or_ambiguous_actor_paths(self):
        for fields in (
            {"subjects.ghost.imaginary_axis": {}},
            {"character.imaginary_axis": {}},
            {"subjects.main.appearance": {}, "character.hair": {}},
            {"subjects.a.hair": {}, "character.pose": {}},
        ):
            with self.subTest(fields=fields):
                self.assertEqual(actor_owners(fields), {})
                self.assertEqual(_subject_keys({"fields": fields}), {})
        for fields in ({"subjects.a.hair": {}}, {"character.hair": {}}):
            self.assertEqual(_subject_keys({"fields": fields}), actor_owners(fields))


if __name__ == "__main__":
    unittest.main()
