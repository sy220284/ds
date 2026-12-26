"""Discovery uses registered writes, not a guessed primary dimension."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from ds.assets import load_asset_catalog, list_assets, normalize_asset_catalog
from ds.dimensions import axis_for_path
from ds.intent_search import discover_choices, _registered_id_kinds
from ds.scene_templates import get_scene_template, list_scene_templates
from test_cli import run_cli
import test_scene_templates as template_tests
from test_scene_templates import _example


def cli(*args):
    result=run_cli(*args,"--json")
    if result.returncode:
        raise AssertionError(result.stdout+result.stderr)
    return json.loads(result.stdout)


class DiscoveryWriteDimensionsTests(unittest.TestCase):
    def test_registered_template_matches_every_output_axis_without_primary(self):
        identity="spiral-stair-scale"
        schema=cli("template","show",identity)
        self.assertEqual(schema["write_fields"],["composition","framing","layout"])
        for query in (identity,"螺旋楼梯"):
            for axis,label in (("composition","构图"),("framing","景别"),("layout","布局")):
                for kind in ((),("--kind","template")):
                    with self.subTest(query=query,axis=axis,kind=kind):
                        report=cli("discover",query,*kind,"--dimension",label,"--limit","20")
                        self.assertIn(identity,[r["id"] for r in report["results"]],report)
                        row=next(r for r in report["results"] if r["id"]==identity)
                        self.assertEqual(row["catalog_kind"],"template")
                        self.assertNotIn("dimension",row)
                        self.assertNotIn("target",row)
                        self.assertEqual(row["write_fields"],schema["write_fields"])
                        self.assertEqual(row["matched_write_paths"],[axis])
                        self.assertEqual(row["matched_by"],"write")
                        self.assertTrue(report["candidate_only"])
                        self.assertFalse(report["applied"])
        for axis in ("pose","gaze","aspect_ratio"):
            report=cli("discover",identity,"--kind","template","--dimension",axis)
            self.assertEqual((report["status"],report["total"],report["results"]),("no_match",0,[]))
        # An input requirement is not an output axis, generic wording is not
        # permission to select a specialty scene, actorless filters still hold.
        report=cli("discover","螺旋楼梯","--kind","template","--dimension","composition","--profile","product")
        self.assertEqual(report["total"],0)
        report=cli("discover",identity,"--kind","template","--dimension","composition","--profile","product")
        self.assertIn("context_note",report["results"][0])

    def test_template_contract_coverage_and_actual_application_agree(self):
        identity,scene,params,_=_example(0)
        contract=get_scene_template(identity)
        before=deepcopy(scene)
        code,applied=template_tests.SceneTemplateCliTests().operation("apply",identity,scene,params)
        self.assertEqual(code,0,applied)
        writes={k for k in scene["fields"].keys()|applied["fields"].keys()
                if scene["fields"].get(k)!=applied["fields"].get(k)}
        self.assertEqual(writes,set(contract["write_fields"]))
        self.assertEqual(scene,before)
        coverage=cli("assets","coverage")
        by_axis={r["dimension"]:r for r in coverage["dimensions"]}
        for row in list_scene_templates():
            spec=get_scene_template(row["id"])
            axes={axis_for_path(p) for p in spec["write_fields"]}
            self.assertEqual({axis for axis,r in by_axis.items() if row["id"] in r["template_output_ids"]},axes)
            for axis in axes:
                result=discover_choices(row["id"],kind="template",dimension=axis)
                hit=result["results"][0]
                self.assertEqual(result["total"],1)
                self.assertEqual(hit["write_fields"],spec["write_fields"])
                self.assertEqual(hit["matched_write_paths"],[p for p in spec["write_fields"] if axis_for_path(p)==axis])

    def test_related_recovery_lists_template_actual_outputs_and_replays_constraint(self):
        r=cli("discover","spiral-stair-scale","--kind","template","--dimension","pose",
              "--profile","portrait","--limit","1","--details")
        self.assertEqual((r["status"],r["total"]),("no_match",0))
        self.assertEqual({h["dimension"] for h in r["related_searches"]},{"composition","framing","layout"})
        for hint in r["related_searches"]:
            axis=hint["dimension"]
            self.assertEqual(hint["write_paths"],[axis])
            self.assertEqual(hint["example_id"],"spiral-stair-scale")
            self.assertEqual(hint["catalog_kind"],"template")
            cmd=hint["next_command"]
            for flag,val in (("--kind","template"),("--profile","portrait"),("--limit","1")):
                self.assertEqual(cmd[cmd.index(flag)+1],val)
            self.assertIn("--details",cmd)
            replay=run_cli(*cmd[1:])
            self.assertEqual(replay.returncode,0,replay.stdout+replay.stderr)
            self.assertEqual(json.loads(replay.stdout)["results"][0]["id"],hint["example_id"])

    def test_actual_asset_preset_linked_discovery_not_primary_list_browsing(self):
        identity="portrait-direct-selfie"
        for axis in ("camera.angle","framing"):
            r=cli("discover",identity,"--kind","asset","--dimension",axis)
            self.assertEqual(r["total"],1)
            self.assertEqual(r["results"][0]["dimension"],"preset")
            self.assertEqual(r["results"][0]["matched_by"],"write")
            self.assertEqual(r["results"][0]["matched_write_paths"],[axis])
            self.assertEqual(list_assets(load_asset_catalog(),dimension=axis,query=identity),[])
        wrong=cli("discover",identity,"--kind","asset","--dimension","gaze")
        self.assertEqual((wrong["status"],wrong["total"]),("no_match",0))
        self.assertEqual({h["dimension"] for h in wrong["related_searches"]},{"camera.angle","framing"})
        self.assertTrue(all(h["write_paths"]==[h["dimension"]] for h in wrong["related_searches"]))
        management=cli("discover",identity,"--kind","asset","--dimension","preset")
        self.assertEqual(management["total"],1)
        self.assertEqual(management["results"][0]["dimension"],"preset")

    def test_method_recovery_keeps_existing_primary_and_linked_axes(self):
        identity="atl-01-3ebfb6c88887"
        report=cli("discover",identity,"--kind","method","--dimension","pose")
        self.assertEqual(report["total"],0)
        self.assertEqual({h["dimension"] for h in report["related_searches"]},{"camera.distance","camera.equivalent_focal_mm"})
        for hint in report["related_searches"]:
            self.assertEqual(hint["write_paths"],[hint["dimension"]])
            r=cli("discover",identity,"--kind","method","--dimension",hint["dimension"])
            row=r["results"][0]
            self.assertEqual(row["dimension"],"camera.distance")
            self.assertEqual(row["matched_by"],"primary" if hint["dimension"]=="camera.distance" else "linked")

    def test_atomic_asset_patch_path_and_preset_write_not_a_false_primary(self):
        catalog=normalize_asset_catalog({"schema_version":1,"assets":[
            {"id":"fixture.scene","name":"场景","target":"scene","value":"房间","patches":{"aspect_ratio":"4:5"}},
        ],"presets":[{"id":"fixture.preset","name":"组合","selections":[{"id":"fixture.scene"}]}]})
        before=deepcopy(catalog)
        _registered_id_kinds.cache_clear()
        try:
            with patch("ds.assets.load_asset_catalog",return_value=catalog):
                atomic=discover_choices("fixture.scene",kind="asset",dimension="aspect_ratio")
                self.assertEqual(atomic["total"],1)
                self.assertEqual(atomic["results"][0]["dimension"],"scene")
                self.assertEqual(atomic["results"][0]["matched_by"],"linked")
                self.assertEqual(atomic["results"][0]["matched_write_paths"],["aspect_ratio"])
                preset=discover_choices("fixture.preset",kind="asset",dimension="aspect_ratio")
                self.assertEqual(preset["total"],1)
                self.assertEqual(preset["results"][0]["dimension"],"preset")
                self.assertEqual(preset["results"][0]["matched_write_paths"],["aspect_ratio"])
                self.assertEqual(discover_choices("fixture.scene",kind="asset",dimension="pose")["total"],0)
        finally:
            _registered_id_kinds.cache_clear()
        self.assertEqual(catalog,before)


if __name__=="__main__":
    unittest.main()
