"""Independent shot files must not bypass the appearance editing locks."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ds.appearance_controls import APPEARANCE_AXES, disabled_marks_instruction
from ds.identity_contract import audit_identity
from test_compiler import add_subject, field, make_scene

ROOT = Path(__file__).resolve().parents[1]


def portrait():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    return scene


def cast(*fixed, approved=None):
    details = {"face": "椭圆脸", "body": "自然肩线", "hair": "深色长发", "marks": "左颊浅痣"}
    result = {"id": "hero-a", "revision": 1, **details, "fixed": list(fixed)}
    if approved is not None:
        result["approved_changes"] = approved
    return {"cast": {"a": result}}


class AppearanceSeriesLocksTests(unittest.TestCase):
    def audit(self, baseline, frames):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "base.json"
            path.write_text(json.dumps(baseline, ensure_ascii=False), encoding="utf-8")
            command = [sys.executable, "-m", "ds", "audit-series", "-", "--baseline", str(path), "--json"]
            run = subprocess.run(command, cwd=ROOT, text=True, input=json.dumps(frames, ensure_ascii=False),
                                 capture_output=True, check=False)
            return run.returncode, json.loads(run.stdout)

    def test_all_independent_axes_respect_their_locked_umbrella_in_audit_cli(self):
        base = portrait()
        for parent in ("appearance", "hair"):
            base["fields"][f"subjects.a.{parent}"]["locked"] = True
        for axis in APPEARANCE_AXES:
            base["fields"][f"subjects.a.{axis}"] = field(f"已明确 {axis} 的外观")
        same, different, missing = deepcopy(base), deepcopy(base), deepcopy(base)
        for axis in APPEARANCE_AXES:
            different["fields"][f"subjects.a.{axis}"]["value"] = f"明显不同的 {axis}"
        del missing["fields"]["subjects.a.hair_color"]
        missing["fields"]["framing"] = field({"description":"脸部局部", "excluded":["subjects.a.hair_color"]})
        code, report = self.audit(base, [same, different, missing])
        self.assertEqual(code, 2, report)
        report = report["continuity"]
        self.assertFalse(report["ok"])
        changed = {r["path"] for r in report["violations"] if r["frame"] == 2}
        self.assertEqual(changed, {f"subjects.a.{axis}" for axis in APPEARANCE_AXES})
        self.assertIn("subjects.a.appearance", {r["related_path"] for r in report["violations"] if r["frame"] == 2})
        self.assertIn("subjects.a.hair", {r["related_path"] for r in report["violations"] if r["frame"] == 2})
        self.assertEqual([r["path"] for r in report["violations"] if r["frame"] == 3], ["subjects.a.hair_color"])

    def test_new_active_claim_under_parent_fails_but_unobserved_axes_and_neutral_marks_do_not(self):
        base = portrait()
        base["fields"]["subjects.a.appearance"]["locked"] = True
        base["fields"]["subjects.a.hair"]["locked"] = True
        neutral, different = deepcopy(base), deepcopy(base)
        neutral["fields"]["subjects.a.skin_detail"] = field(disabled_marks_instruction(
            "atl-24-c3831e358467", {"pattern":"无"}))
        neutral["fields"]["subjects.a.hair_style"] = field(None, status="not_applicable")
        different["fields"]["subjects.a.hair_color"] = field("白金色")
        different["fields"]["framing"] = field({"description":"仅局部", "excluded":["subjects.a.hair_color"]})
        self.assertEqual(self.audit(base, [neutral])[0], 0)
        code, result = self.audit(base, [neutral, different])
        self.assertEqual(code, 2)
        self.assertEqual([item["path"] for item in result["continuity"]["violations"]], ["subjects.a.hair_color"])

    def test_cast_identity_locks_attach_to_visual_leaves_without_blocking_approved_variation(self):
        base = portrait()
        base["production"] = cast("face", "marks", approved=["hair"])
        for axis, value in (
            ("iris_color","深棕"), ("skin_tone","中性浅色"), ("skin_detail","左颊浅痣"),
            ("hair_color","墨黑"), ("skin_finish","半哑光"),
        ):
            base["fields"][f"subjects.a.{axis}"] = field(value)
        allowed = deepcopy(base)
        allowed["fields"]["subjects.a.hair_color"]["value"] = "新选的栗棕"
        allowed["fields"]["subjects.a.skin_finish"]["value"] = "水润光泽"
        allowed["fields"]["subjects.a.expression"]["value"] = "改为轻微浅笑"
        allowed["fields"]["subjects.a.gaze"]["value"] = "看向杯口"
        self.assertFalse(audit_identity(base, [allowed]))
        self.assertEqual(self.audit(base, [allowed])[0], 0)
        forbidden = deepcopy(allowed)
        forbidden["fields"]["subjects.a.iris_color"]["value"] = "淡蓝"
        forbidden["fields"]["subjects.a.skin_tone"]["value"] = "中深橄榄底"
        forbidden["fields"]["subjects.a.skin_detail"] = field(None, status="not_applicable")
        code, result = self.audit(base, [forbidden])
        self.assertEqual(code, 2, result)
        issues = result["production"]["issues"]
        drift = [i for i in issues if i["code"] == "IDENTITY_APPEARANCE_AXIS_DRIFT"]
        self.assertEqual({i["path"].rsplit(".", 1)[-1] for i in drift}, {"iris_color","skin_tone","skin_detail"})
        self.assertTrue(all(i["related_path"].startswith("baseline.production.cast.a.") for i in drift))

    def test_independent_audit_rejects_fixed_broad_claim_rewrites_and_removals(self):
        for axis, dimension in (("appearance", "face"), ("appearance", "body"),
                                ("appearance", "marks"), ("hair", "hair")):
            with self.subTest(axis=axis, dimension=dimension):
                base = portrait()
                base["production"] = cast(dimension)
                path = f"subjects.a.{axis}"
                changed, omitted = deepcopy(base), deepcopy(base)
                changed["fields"][path]["value"] = "全新人物特征"
                del omitted["fields"][path]
                frames = [changed, omitted]
                code, result = self.audit(base, frames)
                self.assertEqual(code, 2, result)
                drift = [i for i in result["production"]["issues"] if i["code"] == "IDENTITY_SUBJECT_FIELD_DRIFT"]
                self.assertEqual([i["path"] for i in drift], [f"scenes[{i}].fields.{path}" for i in range(2)])
                # Preserve the prior fixed-hair diagnostic path for CLI clients.
                owner = (f"baseline.fields.{path}" if axis == "hair"
                         else f"baseline.production.cast.a.{dimension}")
                self.assertTrue(all(i["related_path"] == owner for i in drift))

    def test_whitelist_protects_only_declared_broad_identity_not_transient_axes(self):
        base = portrait()
        base["production"] = cast(approved=["hair"])
        base["fields"]["subjects.a.physiology"] = field("鼻翼微张")
        equivalent = deepcopy(base)
        equivalent["fields"]["subjects.a.appearance"]["value"] = " 椭圆脸、鼻梁有雀斑 "
        equivalent["fields"]["subjects.a.hair"]["value"] = "黑色短发"
        equivalent["fields"]["subjects.a.expression"]["value"] = "轻轻一笑"
        equivalent["fields"]["subjects.a.physiology"]["value"] = "内眼角微湿"
        self.assertEqual(self.audit(base, [equivalent])[0], 0)
        changed = deepcopy(equivalent)
        changed["fields"]["subjects.a.appearance"]["value"] = "新面貌"
        code, result = self.audit(base, [changed])
        self.assertEqual(code, 2, result)
        self.assertEqual([i["related_path"] for i in result["production"]["issues"]],
                         ["baseline.production.cast.a.face"])

    def test_unset_legacy_broad_fields_are_not_inferred_as_locked_claims(self):
        base = portrait()
        base["profile"] = "scene"
        base["production"] = cast("face")
        del base["fields"]["subjects.a.appearance"]
        shot = deepcopy(base)
        self.assertEqual(self.audit(base, [shot])[0], 0)
        shot["fields"]["subjects.a.appearance"] = field("人物外貌仅在此帧有描述")
        self.assertEqual(self.audit(base, [shot])[0], 0)

    def test_fixed_hair_backs_independent_shots_and_direct_leaf_locks_cannot_disappear(self):
        base = portrait()
        base["fields"]["subjects.a.hair"]["locked"] = True
        base["fields"]["subjects.a.hair_color"] = field("自然黑")
        base["production"] = cast("hair")
        changed = deepcopy(base)
        changed["fields"]["subjects.a.hair_color"]["value"] = "白金色"
        code, result = self.audit(base, [changed])
        self.assertEqual(code, 2)
        self.assertEqual(result["continuity"]["violations"][0]["code"], "protected_appearance_changed")
        self.assertEqual(result["production"]["issues"][0]["related_path"], "baseline.production.cast.a.hair")

        no_umbrella = deepcopy(base)
        no_umbrella["fields"]["subjects.a.hair"].pop("locked")
        no_umbrella.pop("production")
        no_umbrella["fields"]["subjects.a.hair_color"]["locked"] = True
        hidden = deepcopy(no_umbrella)
        hidden["fields"]["framing"] = field({"description":"裁掉头发", "excluded":["subjects.a.hair_color"]})
        del hidden["fields"]["subjects.a.hair_color"]
        code, result = self.audit(no_umbrella, [hidden])
        self.assertEqual(code, 2)
        self.assertEqual(result["continuity"]["violations"], [{
            "index":0,"frame":1,"path":"subjects.a.hair_color","code":"fixed_field_missing",
        }])

    def test_exact_leaf_locks_also_prevent_broad_rewrite_and_coherence_exact_stays_exact(self):
        base = portrait()
        base["fields"]["subjects.a.hair_color"] = field("墨黑", locked=True)
        changed = deepcopy(base)
        changed["fields"]["subjects.a.hair"]["value"] = "白金短发"
        code, result = self.audit(base, [changed])
        self.assertEqual(code, 2, result)
        self.assertEqual(result["continuity"]["violations"][0]["related_path"], "subjects.a.hair_color")
        exact = deepcopy(base)
        exact["fields"]["subjects.a.hair_color"].pop("locked")
        exact["coherence"] = {"fixed": {"subjects.a.hair": exact["fields"]["subjects.a.hair"]["value"]}}
        varied = deepcopy(exact)
        varied["fields"]["subjects.a.hair_color"]["value"] = "深栗"
        self.assertEqual(self.audit(exact, [varied])[0], 0)
        exact["coherence"]["fixed"]["subjects.a.hair_color"] = "墨黑"
        code, result = self.audit(exact, [varied])
        self.assertEqual(code, 2)
        self.assertEqual(result["continuity"]["violations"][0]["code"], "fixed_value_changed")

    def test_actor_alias_mapping_and_normalized_equivalent_identity_are_not_visual_changes(self):
        base = portrait()
        base["fields"] = {p.replace("subjects.a.", "character."): e for p,e in base["fields"].items()}
        base["fields"]["character.hair"]["locked"] = True
        base["fields"]["character.hair_color"] = field({"base": "自然黑", "shine":"柔光"})
        shot = deepcopy(base)
        shot["fields"] = {p.replace("character.", "subjects.main."): e for p,e in shot["fields"].items()}
        shot["fields"]["subjects.main.hair_color"]["value"] = {"shine":" 柔光 ", "base": " 自然黑"}
        self.assertEqual(self.audit(base, [shot])[0], 0)
        shot["fields"]["subjects.main.hair_color"]["value"] = {"shine":"柔光", "base": "白金"}
        code, result = self.audit(base, [shot])
        self.assertEqual(code, 2)
        self.assertEqual(result["continuity"]["violations"][0]["path"], "subjects.main.hair_color")


if __name__ == "__main__":
    unittest.main()
