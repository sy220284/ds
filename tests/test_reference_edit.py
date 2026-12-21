"""Offline, synthetic reference policy tests."""
import unittest
from ds import reference_edit as edit


def rule(ref, target, policy="preserve", evidence="observed"):
    return dict(ref_id=ref, target=target, policy=policy, evidence=evidence)


def spec(rows):
    return {"refs":[{"id":"base","role":"edit_base","path":"not-a-real-file.png"},{"id":"alt","role":"other"}],
            "fields":{"subjects.a.hair":{"status":"specified","value":"低束发","locked":True},
                      "layout":{"status":"specified","value":{"anchors":[{"id":"cup","label":"陶杯"}]}}},
            "production":{"reference_bindings":[{"ref_id":i,"regions":{"face":[0,0,.2,.3]}} for i in ("base","alt")],
                          "reference_edits":rows}}


class ReferenceEditTests(unittest.TestCase):
    def test_opt_in_only(self):
        self.assertEqual(edit.describe_reference_edits({}), [])
        self.assertEqual(edit.validate_reference_edits({}), [])

    def test_preserve_unknown_does_not_add_invented_detail(self):
        s = spec([{**rule("base","region:face",evidence="unknown"),"note":"隐去此备注"}])
        self.assertEqual(edit.validate_reference_edits(s),[])
        text = edit.describe_reference_edits(s)[0]
        self.assertIn("未知",text)
        self.assertNotIn("隐去此备注",text)
        self.assertNotIn("not-a-real-file",text)

    def test_same_bound_output_target_conflicts_across_references(self):
        s = spec([rule("base","anchor:cup"),rule("alt","anchor:cup","remove")])
        self.assertIn("REFERENCE_EDIT_POLICY_CONFLICT", {i["code"] for i in edit.validate_reference_edits(s)})
        self.assertEqual(edit.describe_reference_edits(s), [])

    def test_two_references_same_region_name_are_distinct(self):
        self.assertEqual(edit.validate_reference_edits(spec([rule("base","region:face"),
                                                              rule("alt","region:face","remove")])), [])

    def test_unknown_reference_and_immutable_target_are_rejected(self):
        codes = {i["code"] for i in edit.validate_reference_edits(
            spec([rule("ghost","anchor:cup"),rule("base","field:subjects.a.hair","change")]))}
        self.assertEqual(codes, {"REFERENCE_EDIT_UNKNOWN_REF","REFERENCE_EDIT_LOCK_CONFLICT"})

    def test_explicit_anchor_must_keep_cannot_be_removed(self):
        s = spec([rule("base","anchor:cup","remove")])
        s["fields"]["layout"]["value"]["anchors"][0]["keep"] = True
        self.assertEqual(edit.validate_reference_edits(s)[0]["code"], "REFERENCE_EDIT_VISIBILITY_CONFLICT")

    def test_rejects_bad_target_policy_unknown_keys_and_duplicates(self):
        for rows in ([rule("base","anchor:missing")], [rule("base","anchor:cup","other")],
                     [{**rule("base","anchor:cup"),"confidence":1}],
                     [rule("base","anchor:cup"),rule("base","anchor:cup")], None):
            with self.subTest(rows=rows):
                self.assertTrue(edit.validate_reference_edits(spec(rows)))

    def test_frame_visibility_against_policy(self):
        s = spec([rule("base","anchor:cup")])
        s["fields"]["framing"] = {"status":"specified","value":{"excluded":["cup"]}}
        self.assertEqual(edit.validate_reference_edits(s)[0]["code"],"REFERENCE_EDIT_VISIBILITY_CONFLICT")

    def test_ref_bound_to_another_subject_is_not_reused(self):
        s = spec([rule("base","field:subjects.a.hair")])
        s["production"]["reference_bindings"][0]["subject"] = "b"
        self.assertEqual(edit.validate_reference_edits(s)[0]["code"],"REFERENCE_EDIT_SUBJECT_CONFLICT")
