"""Opt-in delivery checks, plus the shared exact anchor contradiction."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from ds.readiness import validate_readiness, validate_spatial_contract

from ds.compiler import compile_scene
from test_compiler import add_subject, field, make_scene


def codes(issues):
    return {row["code"] for row in issues}


def mug_layout(keep=None):
    anchor = {"id": "mug", "label": "瓷杯", "role": "焦点", "box": [.35, .4, .2, .2]}
    if keep is not None:
        anchor["keep"] = keep
    return {"anchors": [anchor]}


class ReadinessTests(unittest.TestCase):
    def test_legacy_product_still_compiles_but_delivery_requires_explicit_identity(self):
        file = Path(__file__).resolve().parents[1] / "examples" / "03-product.json"
        scene = json.loads(file.read_text(encoding="utf-8"))
        # Older authored scenes may identify the product only in scene prose.
        del scene["fields"]["product"]
        self.assertTrue(compile_scene(scene)["ok"])
        self.assertEqual(
            codes(validate_readiness(scene)),
            {"DELIVERY_PRODUCT_IDENTITY_REQUIRED"},
        )
        for value in ("无商标松绿釉陶杯", {"description": "松绿釉陶杯"}, {"name": "无字陶杯", "finish": "亮釉"}):
            with self.subTest(value=value):
                scene["fields"]["product"] = field(value)
                self.assertFalse(validate_readiness(scene))
        for value, status in (
            (" ", "specified"),
            ({"description": False}, "specified"),
            ({"finish": "磨砂"}, "specified"),
            (None, "not_applicable"),
        ):
            with self.subTest(value=value, status=status):
                scene["fields"]["product"] = field(value, status)
                self.assertIn("DELIVERY_PRODUCT_IDENTITY_REQUIRED", codes(validate_readiness(scene)))

    def test_booleans_and_boolean_only_nesting_are_not_visible_core_details(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        scene["fields"]["subjects.a.appearance"] = field(True)
        scene["fields"]["composition"] = field({"short": [False, None, {"mixed": [True, "  "]}]})
        scene["fields"]["light"] = field({"direction": "左上侧光", "fill": False})
        scene["fields"]["texture"] = field(["有釉面针孔", False])
        result = validate_readiness(scene)
        flagged_paths = {row["path"] for row in result if row["code"] == "DELIVERY_NONVISUAL_VALUE"}
        self.assertEqual(flagged_paths, {"subjects.a.appearance", "composition"})
        self.assertTrue(all(row["severity"] == "error" for row in result))

    def test_reference_subject_must_be_exact_known_owner_without_leaking_reference_path(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        scene["refs"] = [
            {"id": "global", "role": "light", "path": "never-open-this.jpg"},
            {"id": "ok", "role": "identity", "subject": "a"},
            {"id": "orphan", "role": "identity", "subject": "b", "path": "private-path.jpg"},
            {"id": "padded", "role": "clothing", "subject": " a "},
        ]
        snapshot = deepcopy(scene)
        result = validate_readiness(scene)
        self.assertEqual(scene, snapshot)
        self.assertEqual(
            [item["path"] for item in result if item["code"] == "DELIVERY_UNDECLARED_REF_SUBJECT"],
            ["refs[2].subject", "refs[3].subject"],
        )
        self.assertEqual(result[0]["related_path"], "subjects.b")
        self.assertNotIn("private-path.jpg", json.dumps(result))

        for path in tuple(scene["fields"]):
            if path.startswith("subjects.a."):
                scene["fields"][path.replace("subjects.a.", "character.")] = scene["fields"].pop(path)
        scene["refs"] = [{"id": "bound", "role": "identity", "subject": "main"}]
        self.assertFalse(validate_readiness(scene))

    def test_multi_person_reference_roles_need_explicit_owner(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        add_subject(scene, "b")
        roles = ["identity", "body", "hair", "clothing", "expression", "pose"]
        scene["refs"] = [{"id": role, "role": role} for role in roles]
        scene["refs"].extend({"id": role, "role": role} for role in ("style", "scene", "camera", "light"))
        result = validate_readiness(scene)
        self.assertEqual([row["path"] for row in result], [f"refs[{i}].subject" for i in range(len(roles))])
        self.assertEqual(codes(result), {"DELIVERY_REF_SUBJECT_REQUIRED"})
        self.assertTrue(all(row["related_path"] == "subjects" for row in result))
        for index in range(len(roles)):
            scene["refs"][index]["subject"] = "a" if index % 2 == 0 else "b"
        self.assertFalse(validate_readiness(scene))

        one = make_scene("portrait")
        add_subject(one, "a")
        one["refs"] = [{"id": "identity", "role": "identity"}]
        self.assertFalse(validate_readiness(one))

    def test_at_most_one_edit_base_but_it_may_share_an_image_with_another_role(self):
        scene = make_scene("portrait")
        add_subject(scene, "a")
        scene["refs"] = [
            {"id": "base", "role": "edit_base", "path": "same-image.jpg"},
            {"id": "identity", "role": "identity", "subject": "a", "path": "same-image.jpg"},
        ]
        self.assertFalse(validate_readiness(scene))
        scene["refs"].extend([
            {"id": "second", "role": "edit_base", "path": "never-open-secondary.jpg"},
            {"id": "third", "role": "edit_base"},
        ])
        result = validate_readiness(scene)
        self.assertEqual(codes(result), {"DELIVERY_MULTIPLE_EDIT_BASES"})
        self.assertEqual([row["path"] for row in result], ["refs[2].role", "refs[3].role"])
        self.assertTrue(all(row["related_path"] == "refs[0].role" for row in result))
        self.assertNotIn("never-open-secondary.jpg", json.dumps(result))

    def test_shared_visibility_conflict_matches_exact_keep_default(self):
        scene = make_scene()
        scene["fields"].update({
            "framing": field({"excluded": ["mug", "瓷杯"]}),
            "layout": field(mug_layout()),
        })
        result = validate_spatial_contract(scene["fields"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["code"], "FRAMING_LAYOUT_CONFLICT")
        self.assertEqual(result[0]["path"], "framing.excluded")
        self.assertEqual(result[0]["related_path"], "layout.anchors[0]")
        self.assertIn("FRAMING_LAYOUT_CONFLICT", codes(validate_readiness(scene)))

        scene["fields"]["layout"] = field(mug_layout(keep=False))
        self.assertFalse(validate_spatial_contract(scene["fields"]))
        scene["fields"]["layout"] = field(mug_layout())
        scene["fields"]["framing"] = field({"excluded": ["瓷杯", "different-id"]})
        self.assertFalse(validate_spatial_contract(scene["fields"]))
        scene["fields"]["framing"] = field(None, "not_applicable")
        self.assertFalse(validate_spatial_contract(scene["fields"]))

    def test_optional_anchor_can_become_required_by_ai_independent_layout_contract(self):
        scene = make_scene()
        layout = mug_layout(keep=False)
        layout["attention"] = ["mug"]
        scene["fields"].update({
            "framing": field({"excluded": ["mug"]}),
            "layout": field(layout),
        })
        result = validate_spatial_contract(scene["fields"])
        self.assertEqual(codes(result), {"FRAMING_LAYOUT_CONFLICT"})
        self.assertEqual(result[0]["related_path"], "layout.attention")

        del layout["attention"]
        layout["anchors"].append({"id": "table", "label": "桌子", "role": "陪体", "box": [.6, .1, .2, .2]})
        layout["relations"] = [{"kind": "left_of", "a": "mug", "b": "table"}]
        result = validate_spatial_contract(scene["fields"])
        self.assertEqual(codes(result), {"FRAMING_LAYOUT_CONFLICT"})
        self.assertEqual(result[0]["related_path"], "layout.relations")

    def test_unowned_internal_framing_conflict_stays_with_baseline_validator(self):
        scene = make_scene()
        scene["fields"].update({
            "framing": field({"visible": ["mug"], "excluded": ["mug"]}),
            "layout": field(mug_layout(keep=False)),
        })
        self.assertIn("FRAMING_CONFLICT", codes(compile_scene(scene)["issues"]))
        self.assertFalse(validate_spatial_contract(scene["fields"]))

    def test_library_is_side_effect_free_and_does_not_repeat_schema_errors(self):
        self.assertEqual(validate_readiness(None), [])
        self.assertEqual(validate_spatial_contract(None), [])
        self.assertEqual(validate_spatial_contract({
            "framing": field({"excluded": ["mug"]}), "layout": field({"anchors": ["malformed"]}),
        }), [])


if __name__ == "__main__":
    unittest.main()
