from copy import deepcopy
import json
import unittest

from ds.identity_contract import audit_identity, describe_identity, validate_identity

from test_compiler import add_subject, make_scene


def authored():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    add_subject(scene, "b")
    scene["refs"] = [
        {"id": "img-a", "role": "identity", "subject": "a", "path": "private-identity.jpg"},
        {"id": "top-b", "role": "hair", "subject": "b"},
        {"id": "room", "role": "scene", "path": "private-scene.jpg"},
    ]
    scene["production"] = {
        "cast": {
            "a": {
                "id": "canonical-person-a", "revision": "r1", "label": "递信者",
                "face": {"shape": "椭圆脸", "eyes": "偏长眼型"}, "body": "肩线窄",
                "hair": "深棕长发", "marks": ["左颊浅痣"],
                "fixed": ["face", "marks"], "approved_changes": ["hair"],
            },
            "b": {"id": "canonical-person-b", "revision": 1, "face": "圆脸", "fixed": ["face"]},
        },
        "reference_bindings": [
            {"ref_id": "img-a", "subject": "a", "parts": ["face", "marks"],
             "regions": {"face": [.15, .2, .5, .55]}, "priority": 75},
            {"ref_id": "top-b", "parts": ["hair"]},
            {"ref_id": "room", "parts": ["scene"], "regions": {"scene": [0, 0, 1, 1]}},
        ],
    }
    return scene


def codes(issues):
    return {item["code"] for item in issues}


class IdentityContractTests(unittest.TestCase):
    def test_visual_contract_keeps_reference_and_reusable_metadata_private(self):
        scene = authored()
        before = deepcopy(scene)
        self.assertFalse(validate_identity(scene))
        text = "\n".join(describe_identity(scene))
        for label in ("递信者", "椭圆脸", "偏长眼型", "肩线窄", "深棕长发", "左颊浅痣", "圆脸"):
            self.assertIn(label, text)
        for secret in ("private-identity.jpg", "private-scene.jpg", "canonical-person-a", "canonical-person-b",
                       "production.cast", "img-a", "top-b", "r1", "0.15", "priority"):
            self.assertNotIn(secret, text)
        self.assertEqual(scene, before)

    def test_unknown_subject_reference_and_duplicate_identity_are_errors(self):
        scene = authored()
        scene["production"]["cast"]["unknown"] = {"id": "unattached", "revision": 1}
        scene["production"]["cast"]["b"]["id"] = scene["production"]["cast"]["a"]["id"]
        scene["production"]["reference_bindings"].append({"ref_id": "unknown-ref", "subject": "a", "parts": ["hair"]})
        scene["production"]["reference_bindings"].append({"ref_id": "img-a", "subject": "b", "parts": ["face"]})
        result = validate_identity(scene)
        self.assertTrue({
            "IDENTITY_UNKNOWN_SUBJECT", "IDENTITY_DUPLICATE_ID", "IDENTITY_UNKNOWN_REFERENCE",
            "IDENTITY_DUPLICATE_BINDING", "IDENTITY_REFERENCE_OWNER_CONFLICT",
        }.issubset(codes(result)))
        for row in result:
            self.assertEqual(row["severity"], "error")
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def test_regions_are_part_scoped_and_normalized_without_inference(self):
        scene = authored()
        first = scene["production"]["reference_bindings"][0]
        first.update(regions={"face": [.7, .4, .4, .2], "hair": [0, False, 1, 1]}, priority=True)
        result = validate_identity(scene)
        self.assertIn("IDENTITY_INVALID_REGION", codes(result))
        self.assertIn("IDENTITY_REGION_NOT_BOUND", codes(result))
        self.assertIn("IDENTITY_INVALID_PRIORITY", codes(result))

    def test_role_boundary_and_fixed_approval_overlap_are_explicit_errors(self):
        scene = authored()
        scene["production"]["cast"]["a"]["approved_changes"].append("face")
        scene["production"]["cast"]["b"]["fixed"].append("hair")
        scene["production"]["reference_bindings"][1]["parts"] = ["body"]
        self.assertTrue({
            "IDENTITY_POLICY_CONFLICT", "IDENTITY_FIXED_DETAIL_REQUIRED", "IDENTITY_REFERENCE_ROLE_CONFLICT",
        }.issubset(codes(validate_identity(scene))))

    def test_audit_normalizes_exact_values_and_allows_only_approved_identity_changes(self):
        base = authored()
        same = deepcopy(base)
        same["production"]["cast"]["a"]["face"] = {"eyes": " 偏长眼型 ", "shape": " 椭圆脸 "}
        same["production"]["cast"]["a"]["hair"] = "扎起长发"
        same["fields"]["subjects.a.expression"]["value"] = "笑容更自然"
        self.assertFalse(audit_identity(base, [same]))
        modified = deepcopy(same)
        modified["production"]["cast"]["a"]["face"]["shape"] = "方脸"
        modified["production"]["cast"]["a"]["body"] = "宽肩"
        modified["production"]["cast"]["a"]["fixed"] = []
        modified["production"]["cast"]["b"]["revision"] = 2
        result = audit_identity(base, [same, modified])
        self.assertTrue({
            "IDENTITY_FIXED_DRIFT", "IDENTITY_CHANGE_NOT_APPROVED", "IDENTITY_REVISION_DRIFT",
        }.issubset(codes(result)))
        self.assertTrue(all(row["path"].startswith("scenes[1].") for row in result))

    def test_audit_reports_missing_cast_and_locked_legacy_appearance(self):
        base = authored()
        base["fields"]["subjects.a.appearance"]["locked"] = True
        changed = deepcopy(base)
        changed["fields"]["subjects.a.appearance"]["value"] = "新定义"
        result = audit_identity(base, [changed])
        self.assertIn("IDENTITY_SUBJECT_FIELD_DRIFT", codes(result))
        removed = deepcopy(base)
        del removed["production"]["cast"]["a"]
        self.assertIn("IDENTITY_CAST_MISSING", codes(audit_identity(base, [removed])))

    def test_duplicate_identity_diagnostic_is_canonical_across_object_key_order(self):
        first = authored()
        cast = first["production"]["cast"]
        cast["b"]["id"] = cast["a"]["id"]
        second = deepcopy(first)
        second["production"]["cast"] = dict(reversed(list(second["production"]["cast"].items())))
        self.assertEqual(validate_identity(first), validate_identity(second))
        issue = validate_identity(first)[0]
        self.assertEqual(issue["path"], "production.cast.b.id")
        self.assertEqual(issue["related_path"], "production.cast.a.id")

    def test_character_alias_identity_can_be_bound_by_main_without_revealing_ref_id(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        scene["fields"] = {key.replace("subjects.a.", "character."): value for key, value in scene["fields"].items()}
        scene["production"] = {
            "cast": {"main": {"id": "single-hero", "revision": 1, "face": "右上眉一条淡纹"}},
            "reference_bindings": [{"ref_id": "ref-face", "parts": ["face"]}],
        }
        scene["refs"] = [{"id": "ref-face", "role": "identity", "subject": "main"}]
        self.assertFalse(validate_identity(scene))
        self.assertEqual(describe_identity(scene), ["主体的辨识细节：面部：右上眉一条淡纹"])

    def test_no_production_metadata_preserves_legacy(self):
        old = make_scene()
        self.assertEqual(validate_identity(old), [])
        self.assertEqual(describe_identity(old), [])
        self.assertEqual(audit_identity(old, [authored()]), [])


if __name__ == "__main__":
    unittest.main()
