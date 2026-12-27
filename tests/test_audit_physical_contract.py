"""Physical single-frame agreements, across typed and literal entry points."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.adaptive_parameters import recommend_parameters
from ds.compiler import compile_scene
from ds.method_application import compose_methods
from ds.methods import MethodError, render_method
from ds.optics import camera_report, explicit_pitch_conflict
from ds.spatial import validate_spatial_relations
from test_method_cli import run


ROOT = Path(__file__).resolve().parents[1]
SPLIT = "atl-09-ac28d091ba5c"
TILT = "atl-09-8184bf822c9c"


def field(value):
    return {"status": "specified", "value": value}


def scene():
    value = json.loads((ROOT / "examples/00-portrait-single.json").read_text())
    value["goal"] = "独立单人肖像"
    return value


def codes(report):
    return {i["code"] for i in report["issues"]}


def angle_scene(angle, pitch):
    s = scene()
    s["fields"]["camera.angle"] = field(angle)
    s["fields"]["camera.orientation"] = field({"pitch_deg": pitch})
    return s


def boxes():
    return [
        {"id": actor, "box": [.3, .3, .04, .2], "label": actor + "道具", "role": "背景道具", "layer": layer}
        for actor, layer in (("a", "foreground"), ("b", "midground"), ("c", "background"))
    ]


def left(a, b):
    return {"kind": "left_of", "a": a, "b": b, "tolerance": .1}


class PhysicalAuditTests(unittest.TestCase):
    def test_literal_numeric_angles_and_registered_shot_directions_conflict_with_typed_pitch(self):
        for angle, pitch in (
            ("仰拍15度", -40), ("俯拍15度", 40), ("仰拍15度", 70),
            ("低机位仰拍", -15), ("高机位俯拍15°", -50),
            ("从远处略高的位置俯看", 45), ("低机位略向上仰拍", -45),
            ("高机位斜俯视，展开地面层次", 45),
            ({"vertical": "轻微俯拍15度", "horizontal": "侧面"}, -70),
        ):
            with self.subTest(angle=angle, pitch=pitch):
                s = angle_scene(angle, pitch)
                self.assertTrue(explicit_pitch_conflict(s["fields"], pitch))
                report = compile_scene(s, delivery=True)
                self.assertFalse(report["ok"])
                self.assertIn("OPTICS_ANGLE_INTENT_CONFLICT", codes(report))
                self.assertIn("OPTICS_ANGLE_INTENT_CONFLICT", codes(camera_report(s["fields"])))

    def test_exact_pitch_tolerance_and_unresolved_positional_language(self):
        for angle, pitch in (
            ("仰拍15度", 14), ("俯拍15度", -16), ("机位高机位俯拍 15.5°", -16.5),
            ("低机位", -45), ("高机位", 25), ("不是仰拍15度", -15),
            ("高机位俯拍，从肩后看见一小段桌面", -5),
            ("仰拍15度或平拍", 0), ("镜头参考图写着“仰拍15度”", -20),
            ("从远处略高的位置俯看", -25),
        ):
            with self.subTest(angle=angle, pitch=pitch):
                self.assertTrue(compile_scene(angle_scene(angle, pitch), delivery=True)["ok"])

    def test_numeric_angle_cli_rejects_conflict(self):
        s = angle_scene("仰拍15度", -40)
        rc, out = run("compile", "-", "--delivery", "--json", data=json.dumps(s))
        self.assertNotEqual(rc, 0)
        self.assertIn("OPTICS_ANGLE_INTENT_CONFLICT", codes(out))

    def test_author_goal_angle_must_not_disagree_with_existing_pitch_even_when_angle_is_indeterminate(self):
        s = angle_scene("窗畔取景", -40)
        s["goal"] = "女生在窗边，仰拍15度"
        report = compile_scene(s, delivery=True)
        self.assertFalse(report["ok"], report["issues"])
        self.assertIn("GOAL_LITERAL_CONFLICT", codes(report))

    def test_typed_vertical_goal_conflict_without_pitch_matches_plain_angle(self):
        for angle in ("俯拍15度", {"vertical":"俯拍15度","horizontal":"侧面"},
                      {"vertical":"仰拍45度","horizontal":"侧面"}):
            with self.subTest(angle=angle):
                source=scene()
                source["goal"]="女生在窗边，仰拍15度"
                source["fields"]["camera.angle"]=field(angle)
                rc,report=run("compile","-","--delivery","--json",data=json.dumps(source))
                self.assertEqual(rc,2,report)
                self.assertIn("GOAL_LITERAL_CONFLICT",codes(report))

    def test_general_direction_and_precise_pitch_are_compatible_with_goal(self):
        for angle in ("仰拍", {"vertical":"仰拍","horizontal":"侧面"},
                      {"vertical":"低机位","horizontal":"侧面"}, "低机位"):
            with self.subTest(angle=angle):
                source=angle_scene(angle,15)
                source["goal"]="女生在窗边，仰拍15度"
                rc,report=run("compile","-","--delivery","--json",data=json.dumps(source))
                self.assertEqual(rc,0,report)
                self.assertTrue(compile_scene(source,delivery=True)["ok"])
                self.assertIn("15",report["prompt"])

    def test_angle_compatibility_uses_only_declared_direction_and_numeric_evidence(self):
        for goal, angle, ok in (
            ("仰拍15度","仰拍",False),  # Direction alone does not witness a precise angle.
            ("仰拍","仰拍15度",True),
            ("仰拍15度",{"vertical":"仰拍15°","horizontal":"侧面"},True),
            ("低机位",{"vertical":"俯拍15度","horizontal":"侧面"},False),  # Pitch does not imply height.
            ("低机位",{"vertical":"低机位俯拍15度","horizontal":"侧面"},True),
            ("低机位","低机位",True),
            ("俯拍15度",{"vertical":"低机位","horizontal":"侧面"},False),  # Height does not imply pitch.
            ("仰拍15度",{"vertical":"俯拍","horizontal":"侧面"},False),
            ("仰拍15度",{"vertical":"高机位仰拍25度","horizontal":"侧面"},False),
            ("俯拍15度",{"vertical":"顶视","horizontal":"侧面"},False),
            ("俯拍15度",{"vertical":"不是仰拍15度","horizontal":"侧面"},False),  # Negation is not evidence of a specific opposite pitch.
        ):
            with self.subTest(goal=goal,angle=angle):
                source=scene()
                source["goal"]="女生在窗边，"+goal
                source["fields"]["camera.angle"]=field(angle)
                result=compile_scene(source,delivery=True)
                self.assertEqual(result["ok"],ok,result["issues"])

    def test_numeric_pitch_witness_does_not_assert_height_or_override_direction(self):
        for goal, angle, pitch, ready in (
            ("俯拍15度", {"vertical":"低机位","horizontal":"侧面"}, -15, True),
            ("俯拍15度", "不是仰拍15度", -15, True),
            ("俯拍15度", "低机位", 15, False),
            ("低机位", "俯拍15度", -15, False),
            ("俯拍15度", "仰拍", -15, False),
            ("轻微俯拍", "俯拍", -10, True),
            ("轻微俯拍", "俯拍", -30, False),
        ):
            with self.subTest(goal=goal,angle=angle,pitch=pitch):
                source=angle_scene(angle,pitch)
                source["goal"]="女生在窗边，"+goal
                result=compile_scene(source,delivery=True)
                self.assertEqual(result["ok"],ready,result["issues"])
                if not ready:
                    self.assertTrue(codes(result) & {"GOAL_LITERAL_CONFLICT","OPTICS_ANGLE_INTENT_CONFLICT"})

    def test_left_relation_cycles_are_not_made_feasible_by_tolerance(self):
        for relations in (
            [left("a","b"),left("b","a")],
            [left("a","b"),left("b","c"),left("c","a")],
        ):
            with self.subTest(relations=relations):
                layout = {"anchors": boxes(), "relations": relations}
                self.assertIn("SPATIAL_RELATION_CYCLE", {i["code"] for i in validate_spatial_relations(layout)})
                s = scene()
                s["fields"]["layout"] = field(layout)
                rc, report = run("compile", "-", "--delivery", "--json", data=json.dumps(s))
                self.assertNotEqual(rc, 0)
                self.assertIn("SPATIAL_RELATION_CYCLE", codes(report))

    def test_directed_relations_are_partitioned_by_axis_and_acyclic_combinations_retained(self):
        # The horizontal chain may have a depth order in the other direction.
        layout = {"anchors": boxes(), "relations": [left("c","b"),left("b","a"),left("c","a"),
            {"kind":"in_front_of","a":"a","b":"b"},{"kind":"in_front_of","a":"b","b":"c"}]}
        self.assertEqual(validate_spatial_relations(layout), [])

    def test_occlusion_and_no_overlap_are_incompatible_despite_local_tolerances(self):
        anchors = boxes()[:2]
        anchors[0]["box"] = [.3,.3,.08,.2]
        anchors[1]["box"] = [.35,.3,.10,.3]
        layout = {"anchors": anchors, "relations": [
            {"kind":"occludes","a":"a","b":"b"},
            {"kind":"no_overlap","a":"b","b":"a","tolerance":.1}]}
        s = scene()
        s["fields"]["layout"] = field(layout)
        report = compile_scene(s, delivery=True)
        self.assertFalse(report["ok"])
        self.assertIn("SPATIAL_RELATION_CONFLICT", codes(report))

    def test_split_plane_requires_two_distinguishable_regions_and_advisor_never_reports_ready(self):
        for far in ("一件物件"," 一件物件 "):
            with self.subTest(far=far):
                chosen = {"near_subject":"一件物件","far_subject":far}
                with self.assertRaises(MethodError) as caught:
                    render_method(SPLIT, chosen)
                self.assertEqual(caught.exception.code, "CONSTRAINT_FAILED")
                # Fully fixed parameter assignment proves the conflict even
                # if the caller also sets the non-binding visual knobs.
                chosen.update(split="左右分区", seam="深色结构边")
                suggestion = recommend_parameters(SPLIT, chosen)
                self.assertEqual(suggestion["status"], "disabled", suggestion)
                self.assertIsNone(suggestion["recommended"])

    def test_split_plane_cannot_replace_a_distinct_existing_zone_or_leak_stale_zone(self):
        s = scene()
        s["fields"]["focus"] = field({"description":"作者焦点", "controls":{
            "focal_plane":{"mode":"split","zones":["门框","桌角"],"transition":"保持原过渡"},
            "lens_character":{"bokeh":"round"}}})
        original = deepcopy(s)
        for params in ({"near_subject":"一件物件","far_subject":"一件物件"},
                       {"near_subject":"不同近区","far_subject":"不同远区"}):
            for append in (False, True):
                with self.subTest(params=params, append=append):
                    with self.assertRaises(MethodError):
                        compose_methods(s, {"selections":[{"id":SPLIT,"params":params,"append":append}]}, render_method)
                    self.assertEqual(s, original)
        same = compose_methods(s, {"selections":[{"id":SPLIT,
                    "params":{"near_subject":"门框","far_subject":"桌角"}}]},render_method)
        self.assertEqual(same["fields"]["focus"]["value"]["controls"], original["fields"]["focus"]["value"]["controls"])
        self.assertTrue(compile_scene(same, delivery=True)["ok"])

    def test_split_plane_distinct_regions_from_actual_option_apply_in_cli(self):
        s=scene()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"params.json"
            p.write_text(json.dumps({"near_subject":"桌上书页","far_subject":"窗外树叶"}, ensure_ascii=False))
            rc, value=run("method","apply","-",SPLIT,"--params",str(p),"--json",data=json.dumps(s))
            self.assertEqual(rc,0,value)
            self.assertEqual(value["fields"]["focus"]["value"]["controls"]["focal_plane"]["zones"],["桌上书页","窗外树叶"])
            rc,result=run("compile","-","--delivery","--json",data=json.dumps(value))
            self.assertEqual(rc,0,result)

    def test_tilt_same_mode_cannot_silently_overwrite_explicit_plane_orientation(self):
        s=scene()
        s["fields"]["focus"]=field({"controls":{"focal_plane":{"mode":"tilted","orientation":"向下俯倾，约 3°"}}})
        with self.assertRaises(MethodError) as caught:
            compose_methods(s, {"selections":[{"id":TILT,"params":{"direction":"向上仰倾","tilt":7}}]},render_method)
        self.assertEqual(caught.exception.code,"METHOD_FOCAL_PLANE_CONFLICT")

    def test_equivalent_numeric_tilt_spelling_preserves_existing_orientation(self):
        source = scene()
        a = compose_methods(source, {"selections":[{"id":TILT,"params":{"tilt":3.0}}]}, render_method)
        old = deepcopy(a["fields"]["focus"]["value"]["controls"])
        try:
            b = compose_methods(a, {"selections":[{"id":TILT,"params":{"tilt":3}}]}, render_method)
        except MethodError as error:
            self.fail(f"Numerically equivalent tilt must replay: {error}")
        self.assertEqual(b["fields"]["focus"]["value"]["controls"], old)
        self.assertTrue(compile_scene(b, delivery=True)["ok"])

    def test_lit_shade_zone_must_have_different_explicit_light_sources(self):
        def light(id):
            return {"id":id,"role":"key","target":{"kind":"scene"},"azimuth_deg":0,"elevation_deg":30}
        for sources in ((None,None),("lamp",None),(None,"lamp"),("lamp","lamp"),("window","lamp")):
            with self.subTest(sources=sources):
                s=scene()
                rows=[{"region":"左侧面颊","role":role,**({"source_light":id} if id else {})}
                      for role,id in zip(("lit","shade"),sources)]
                s["fields"]["light"]=field({"lights":[light("lamp"),light("window")],"controls":{"zones":rows}})
                report=compile_scene(s,delivery=True)
                if sources[0] and sources[1] and sources[0]!=sources[1]:
                    self.assertTrue(report["ok"],report["issues"])
                else:
                    self.assertFalse(report["ok"])
                    self.assertIn("GLOBAL_LOOK_CONFLICT",codes(report))

    def test_unbound_lighting_zone_conflict_cli_and_different_regions_allowed(self):
        s=scene()
        s["fields"]["light"]=field({"description":"同一块面颊","controls":{"zones":[
            {"region":"左侧面颊","role":"lit"},{"region":"左侧面颊","role":"shade"}]}})
        rc, report=run("compile","-","--delivery","--json",data=json.dumps(s))
        self.assertNotEqual(rc,0)
        self.assertIn("GLOBAL_LOOK_CONFLICT",codes(report))
        s["fields"]["light"]["value"]["controls"]["zones"][1]["region"]="右侧面颊"
        self.assertTrue(compile_scene(s,delivery=True)["ok"])
