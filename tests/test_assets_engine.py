"""Normalized portrait asset registry and atomic scene-application regressions."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def scenario():
    scene = json.loads((ROOT / "examples/01-portrait.json").read_text(encoding="utf-8"))
    scene["fields"]["framing"]["value"] = {
        "description": "交接中景", "visible": ["seal", "a.left_hand"], "excluded": []}
    for actor in ("a", "b"):
        for axis in ("appearance", "hair", "clothing"):
            scene["fields"][f"subjects.{actor}.{axis}"].pop("locked", None)
    scene["production"] = {"blocking": {"objects": {"seal": {"kind": "prop", "label": "印章"}},
                                          "actors": {"a": {"phase": "hold"}}}}
    return scene


def asset(identifier, target, value, **meta):
    return {"id": identifier, "name": identifier, "target": target, "value": value, **meta}


class AssetsTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((ROOT / "ds" / "assets.py").is_file(), "asset engine missing")
        from ds.assets import AssetError, apply_assets, list_assets, load_asset_catalog, normalize_asset_catalog, show_asset
        self.apply, self.list, self.load, self.normalize, self.show, self.Error = (
            apply_assets, list_assets, load_asset_catalog, normalize_asset_catalog, show_asset, AssetError
        )

    def pack(self, *entries, presets=None):
        return self.normalize({"schema_version": 1, "assets": list(entries), "presets": presets or []})

    def expect_error(self, code, fn):
        with self.assertRaises(self.Error) as caught:
            fn()
        self.assertEqual(caught.exception.code, code, str(caught.exception))

    def test_explicit_file_provenance_and_concrete_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "local.json"
            path.write_text(json.dumps({"schema_version": 1, "assets": [
                asset("hair-a", "subjects.{subject}.hair", "长发低束",
                      tags=["发型:低束"], provenance={"kind": "local", "source_id": "h-01"}),
                asset("light-a", "light", "边缘斜侧光")]}), encoding="utf-8")
            pack = self.load(path)
        self.assertEqual([r["id"] for r in self.list(pack, dimension="subjects.a.hair", tag="发型:低束")],
                         ["hair-a"])
        self.assertEqual(self.show(pack, "hair-a")["provenance"], {"kind": "local", "source_id": "h-01"})
        self.assertEqual(self.show(pack, "light-a")["provenance"], {"kind": "local"})

    def test_apply_touches_only_requested_participant_and_preserves_source(self):
        initial = scenario()
        initial.pop("production")
        saved = deepcopy(initial)
        pack = self.pack(asset("hair-a", "subjects.{subject}.hair", "长发低束"))
        result = self.apply(initial, [{"id": "hair-a", "subject": "a"}], pack)
        self.assertEqual(initial, saved)
        self.assertEqual(result["fields"]["subjects.a.hair"]["value"], "长发低束")
        self.assertEqual(result["fields"]["subjects.a.hair"]["source"], "asset:hair-a")
        self.assertEqual(result["fields"]["subjects.b.hair"], initial["fields"]["subjects.b.hair"])
        self.expect_error("asset_missing_subject", lambda: self.apply(initial, [{"id": "hair-a"}], pack))

    def test_requirements_bind_named_people_props_and_explicit_visibility(self):
        pack = self.pack(asset(
            "pass-seal", "interaction", {
                "participants": ["{subject}", "{partner}"], "description": "交接{prop_label}"},
            bindings={"partner": "subject", "prop": "prop"},
            requirements={"min_actors": 2, "visible": ["{prop}", "{subject}.left_hand"]},
        ))
        selection = {"id": "pass-seal", "subject": "a", "bindings": {"partner": "b", "prop": "seal"}}
        base = scenario()
        base["production"]["blocking"]["actors"]["a"] = {"hands": {"left": "object:seal"}}
        out = self.apply(base, [selection], pack)
        self.assertEqual(out["fields"]["interaction"]["value"]["description"], "交接印章")
        self.assertEqual(out["fields"]["interaction"]["value"]["participants"], ["a", "b"])
        wrong = {**selection, "bindings": {"partner": "a", "prop": "seal"}}
        self.expect_error("asset_invalid_binding", lambda: self.apply(base, [wrong], pack))
        wrong = {**selection, "bindings": {"partner": "b", "prop": "ghost"}}
        self.expect_error("asset_invalid_binding", lambda: self.apply(base, [wrong], pack))
        base["fields"]["framing"]["value"] = "第一眼能看见印章"
        self.expect_error("asset_requirement", lambda: self.apply(base, [selection], pack))

    def test_no_partial_write_on_lock_and_duplicate_field(self):
        base = scenario()
        base.pop("production")
        base["fields"]["subjects.b.hair"]["locked"] = True
        saved = deepcopy(base)
        pack = self.pack(asset("hair-a", "subjects.{subject}.hair", "长发低束"),
                         asset("hair-b", "subjects.{subject}.hair", "马尾"))
        self.expect_error("asset_locked_field", lambda: self.apply(base, [
            {"id": "hair-a", "subject": "a"}, {"id": "hair-b", "subject": "b"}
        ], pack))
        self.assertEqual(base, saved)
        self.expect_error("asset_conflict", lambda: self.apply(base, [
            {"id": "hair-a", "subject": "a"}, {"id": "hair-b", "subject": "a"}
        ], pack))

    def test_conflicting_tags_apply_only_where_the_actors_overlap(self):
        base = scenario()
        base.pop("production")
        pack = self.pack(asset("quiet-eye", "subjects.{subject}.gaze", "视线稳定", tags=["gaze:quiet"]),
                         asset("fast-eye", "subjects.{subject}.expression", "警觉眉",
                               conflicts={"tags": ["gaze:quiet"]}))
        self.apply(base, [{"id": "quiet-eye", "subject": "a"}, {"id": "fast-eye", "subject": "b"}], pack)
        self.expect_error("asset_conflict", lambda: self.apply(base, [
            {"id": "quiet-eye", "subject": "a"}, {"id": "fast-eye", "subject": "a"}
        ], pack))
        out = self.apply(base, [{"id": "quiet-eye", "subject": "a"}], pack)
        self.expect_error("asset_conflict", lambda: self.apply(out, [{"id": "fast-eye", "subject": "a"}], pack))

    def test_preset_expands_with_placeholders_and_never_guesses_actor(self):
        base = scenario()
        base.pop("production")
        pack = self.pack(asset("pose-a", "subjects.{subject}.pose", "稳定站立"),
                         asset("look-a", "subjects.{subject}.expression", "眼眉放松"),
                         presets=[{"id": "ready-a", "name": "准备态", "selections": [
                             {"id": "pose-a", "subject": "{subject}"},
                             {"id": "look-a", "subject": "{subject}"}]}])
        selected = {"id": "ready-a", "subject": "a"}
        result = self.apply(base, [selected], pack)
        self.assertEqual(result["fields"]["subjects.a.pose"]["source"], "asset:pose-a")
        self.assertEqual(result["fields"]["subjects.a.expression"]["source"], "asset:look-a")
        self.expect_error("asset_missing_subject", lambda: self.apply(base, [{"id": "ready-a"}], pack))

    def test_broad_appearance_asset_cannot_override_fixed_cast_face(self):
        base = scenario()
        base["production"] = {"cast": {"a": {"id": "actor-a", "revision": 1,
                                                  "label": "递物者", "face": "原有面部轮廓", "fixed": ["face"]}}}
        pack = self.pack(asset("change-face", "subjects.{subject}.appearance", "另一张脸"))
        self.expect_error("asset_locked_field", lambda: self.apply(base, [{"id": "change-face", "subject": "a"}], pack))

    def test_rejects_unsupported_metadata_and_prevents_untyped_overwrites(self):
        self.expect_error("asset_invalid_catalog", lambda: self.pack(
            asset("bad", "subjects.{subject}.pose", "text", invented=True)))
        self.expect_error("asset_invalid_catalog", lambda: self.pack(
            asset("bad", "subjects.{subject}.pose", "text {ghost}")))
        base = scenario()
        base.pop("production")
        base["fields"]["subjects.a.gaze"]["value"] = {"target": "subject:b"}
        pack = self.pack(asset("new-gaze", "subjects.{subject}.gaze", "盯着镜头"))
        self.expect_error("asset_conflict", lambda: self.apply(base, [{"id": "new-gaze", "subject": "a"}], pack))

    def test_prior_frustum_constraints_and_explicit_interaction_actors_survive(self):
        base = scenario()
        base.pop("production")
        base["fields"]["framing"]["value"] = {"description": "横幅", "excluded": ["seal"]}
        pack = self.pack(asset("frame-show", "framing", {"visible": ["seal"], "excluded": ["other"]}))
        saved = deepcopy(base)
        self.expect_error("asset_invalid_output", lambda: self.apply(base, [{"id": "frame-show"}], pack))
        self.assertEqual(base, saved)

    def test_support_type_nested_expectation_and_forbidden_idempotent_writes(self):
        base = scenario()
        base["production"]["blocking"]["actors"]["a"] = {"hands": {"left": "object:seal"}}
        base["production"]["blocking"]["objects"]["bench"] = {"kind": "support", "label": "木长椅"}
        base["production"]["look"] = {"environment": {"wind": {"state": "still"}}}
        pack = self.pack(asset("seat-a", "subjects.{subject}.pose", "坐在{seat_label}",
                               bindings={"subject": "subject", "seat": "support"},
                               requirements={"fields": {"production.look.environment.wind.state": "still",
                                                        "aspect_ratio": "3:2"}}))
        sel = {"id": "seat-a", "subject": "a", "bindings": {"seat": "bench"}}
        result = self.apply(base, [sel], pack)
        self.assertEqual(result["fields"]["subjects.a.pose"]["value"], "坐在木长椅")
        self.expect_error("asset_conflict", lambda: self.apply(result, [sel], pack,
                                                               forbidden_paths=("subjects.a",)))
        self.expect_error("asset_invalid_binding", lambda: self.apply(base, [
            {**sel, "bindings": {"seat": "seal"}}], pack))
        base["fields"]["aspect_ratio"]["value"] = "4:5"
        self.expect_error("asset_requirement", lambda: self.apply(base, [sel], pack))

    def test_joint_selection_can_satisfy_positive_visibility_without_order_dependence(self):
        base = scenario()
        base["production"]["blocking"]["actors"]["a"] = {"hands": {"left": "object:seal"}}
        base["fields"]["framing"]["value"] = {"description": "交接中景"}
        pack = self.pack(asset("frame-a", "framing", {"visible": ["seal"]}),
                         asset("gaze-a", "subjects.{subject}.gaze", "看向{prop_label}",
                               bindings={"prop": "prop"}, requirements={"visible": ["{prop}"]}))
        one = {"id": "frame-a"}
        other = {"id": "gaze-a", "subject": "a", "bindings": {"prop": "seal"}}
        self.expect_error("asset_requirement", lambda: self.apply(base, [other], pack))
        self.assertEqual(self.apply(base, [one, other], pack), self.apply(base, [other, one], pack))

    def test_asset_cannot_demote_global_only_exact_gaze_to_prose(self):
        base = scenario()
        base.pop("production")
        base["fields"]["interaction"] = {"status": "specified", "value": {
            "participants": ["a", "b"], "description": "交接", "gaze_targets": {"a": "subject:b"}}}
        pack = self.pack(asset("new-gaze", "subjects.{subject}.gaze", "盯着镜头"))
        self.expect_error("asset_conflict", lambda: self.apply(base, [{"id": "new-gaze", "subject": "a"}], pack))

    def test_post_validate_rejects_invalid_candidate_but_draft_missing_fields_are_ok(self):
        base = {"schema_version": 1, "goal": "站台等车", "profile": "portrait", "fields": {
            "subjects.a.appearance": {"status": "specified", "value": "成年乘客"}}}
        pack = self.pack(asset("pose-a", "subjects.{subject}.pose", "稳定站立"),
                         asset("bad-lens", "camera.lens_mm", "五十"))
        self.assertIn("subjects.a.pose", self.apply(base, [{"id": "pose-a", "subject": "a"}], pack)["fields"])
        self.expect_error("asset_invalid_output", lambda: self.apply(base, [{"id": "bad-lens"}], pack))


if __name__ == "__main__":
    unittest.main()
