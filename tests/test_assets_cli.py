"""CLI wiring tests; asset registry and safeguards have their own engine tests."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import ModuleType

from test_cli import capture_main


class _AssetError(ValueError):
    def __init__(self, code, path, details=None):
        self.code = code
        self.path = path
        self.details = details
        super().__init__(code)


class AssetCommandTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.engine = ModuleType("ds.assets")
        self.engine.asset_schema = lambda: {"schema_version":1,"dimensions":{"hair":"发型","gaze":"视线"}}
        self.engine.load_asset_catalog = lambda path=None: {"test_catalog":path}

        def list_assets(catalog, dimension=None, tag=None, query=None):
            self.calls.append(("list",dimension,tag,query,catalog["test_catalog"]))
            return [{"id":"fixture.hair","dimension":"hair","label":"低束长发"}]

        self.engine.list_assets = list_assets
        self.engine.show_asset = lambda catalog, identity: {
            "id":identity,"kind":"asset","dimension":"hair","catalog":catalog["test_catalog"]
        }

        def target(asset_id, subject):
            field = "expression" if asset_id == "fixture.expression" else "hair"
            return f"subjects.{subject}.{field}"

        def apply_asset(scene, asset_id, *, subject=None, bindings=None, catalog=None):
            self.calls.append(("apply",asset_id,subject,bindings))
            path=target(asset_id, subject)
            result=deepcopy(scene)
            if result["fields"].get(path,{}).get("locked"):
                raise _AssetError("asset_locked_field",path,{"asset_id":asset_id})
            value = "嘴角刚放松，眼睑微垂" if asset_id == "fixture.expression" else "栗色长发低束"
            result["fields"][path]={"status":"specified","value":value, "source":f"asset:{asset_id}"}
            return result

        def apply_assets(scene,selections,catalog=None,*,forbidden_paths=(),_goal_decision=None):
            if _goal_decision is not None:
                self.assertEqual(_goal_decision, scene["goal"])
                self.calls.append(("goal_decision",_goal_decision))
            result=deepcopy(scene)
            for entry in selections:
                path=target(entry["id"],entry.get("subject"))
                if path in forbidden_paths:
                    raise _AssetError("asset_conflict",path,{"related_path":path})
                result=apply_asset(result,entry["id"],subject=entry.get("subject"),
                                   bindings=entry.get("bindings"),catalog=catalog)
            return result

        self.engine.apply_asset=apply_asset
        self.engine.apply_assets=apply_assets
        self.context=patch.dict(sys.modules,{"ds.assets":self.engine})
        self.context.start()
        self.addCleanup(self.context.stop)
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def event(self, *args, data=""):
        code,text=capture_main(*args,stdin=data)
        return code,json.loads(text)

    def jsonfile(self,name,value):
        path=self.root/name
        path.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")
        return str(path)

    def test_bare_guide_and_json_schema_keep_existing_cli_style(self):
        code,message=capture_main("assets")
        self.assertEqual(code,0)
        self.assertIn("素材",message)
        self.assertIn("ds assets",message)
        self.assertEqual(self.event("assets","--json")[1]["dimensions"]["hair"],"发型")
        self.assertEqual(self.event("assets","schema","--json")[1]["dimensions"]["gaze"],"视线")
        self.assertEqual(self.event("--json","assets","show","fixture.hair")[1]["id"],"fixture.hair")

    def test_concrete_subject_shortcut_and_chinese_dimension_forward_filters(self):
        self.assertEqual(self.event("assets","--dimension","subjects.a.hair","--json")[0],0)
        self.assertEqual(self.calls[-1],("list","subjects.a.hair",None,None,None))
        self.assertEqual(self.event("assets","list","--dimension","发型","--tag","长发",
                                    "--query","低束","--catalog","local.json","--json")[0],0)
        self.assertEqual(self.calls[-1],("list","发型","长发","低束","local.json"))

    def test_apply_and_atomic_error_surface_without_partial_scene(self):
        draft={"schema_version":1,"goal":"肖像测试","profile":"portrait",
               "fields":{"subjects.a.appearance":{"status":"specified","value":"脸型已知"}}}
        options=self.jsonfile("bindings.json",{"pin":"银簪"})
        code,result=self.event("assets","apply","-","fixture.hair","--subject","a",
                               "--bindings",options,"--json",data=json.dumps(draft))
        self.assertEqual(code,0,result)
        self.assertEqual(result["fields"]["subjects.a.hair"]["source"],"asset:fixture.hair")
        self.assertEqual(self.calls[-1],("apply","fixture.hair","a",{"pin":"银簪"}))
        draft["fields"]["subjects.a.hair"]={"status":"specified","value":"保留发型","locked":True}
        code,result=self.event("assets","apply","-","fixture.hair","--subject","a",
                               "--json",data=json.dumps(draft))
        self.assertEqual(code,2)
        self.assertNotIn("fields",result)
        self.assertEqual(result["error"]["code"],"asset_locked_field")
        self.assertEqual(result["error"]["path"],"subjects.a.hair")

    def test_draft_is_explicit_and_recomputes_pending_coverage(self):
        brief=json.dumps({"goal":"主体可辨","profile":"portrait","subjects":["a"],
                          "prepare":["subjects.a.mouth_expression"]})
        code,ordinary=self.event("draft","-","--json",data=brief)
        self.assertEqual(code,0,ordinary)
        self.assertEqual(self.calls,[])
        self.assertEqual(ordinary["scene"]["fields"]["subjects.a.hair"]["value"],"披肩散发")
        selections=self.jsonfile("selections.json",{"selections":[{"id":"fixture.hair","subject":"a"}]})
        code,answer=self.event("draft","-","--assets",selections,"--json",data=brief)
        self.assertEqual(code,0,answer)
        self.assertEqual(answer["scene"]["fields"]["subjects.a.hair"]["value"],"栗色长发低束")
        self.assertNotIn("subjects.a.hair",answer["coverage"]["missing"])
        self.assertNotIn("subjects.a.hair",answer["scaffolded"])
        self.assertNotIn("subjects.a.appearance",answer["scaffolded"])
        self.assertTrue(any(row["path"]=="subjects.a.mouth_expression" and not row["required"] for row in answer["next"]))
        code,draft=self.event("draft","-","--assets",selections,"--scene-only","--json",data=brief)
        self.assertEqual(code,0)
        self.assertEqual(draft,answer["scene"])

    def test_series_assets_are_per_shot_and_do_not_bleed_to_next_shot(self):
        base=json.loads((Path(__file__).resolve().parents[1]/"examples/01-portrait.json").read_text())
        beats=self.jsonfile("beats.json",{"beats":[
            {"id":"a-expr","purpose":"手松开后的表情","assets":[{"id":"fixture.expression","subject":"a"}]},
            {"id":"original","purpose":"另一张图保留原神态","changes":{"camera.angle":"略侧面平视"}},
        ]})
        code,out=self.event("series-plan","-","--beats",beats,"--json",data=json.dumps(base))
        self.assertEqual(code,0,out)
        path="subjects.a.expression"
        self.assertEqual(out["scenes"][0]["fields"][path]["source"],"asset:fixture.expression")
        self.assertIn(("goal_decision","手松开后的表情"),self.calls)
        self.assertEqual(out["scenes"][1]["fields"][path],base["fields"][path])
        self.assertIn("嘴角刚放松",out["shots"][0]["prompt"])
        self.assertNotIn("嘴角刚放松",out["shots"][1]["prompt"])

    def test_beat_overlap_with_explicit_fields_or_methods_refuses_every_shot(self):
        base=json.loads((Path(__file__).resolve().parents[1]/"examples/01-portrait.json").read_text())
        path="subjects.a.expression"
        base["fields"][path]={"status":"specified","value":"嘴角刚放松，眼睑微垂",
                              "source":"asset:fixture.expression"}
        for other in ({"changes":{path:base["fields"][path]["value"]}},
                      {"selections":[{"id":"atl-17-314529bdb61a","subject":"a"}]}):
            with self.subTest(other=other):
                beats=self.jsonfile("beats.json",{"beats":[
                    {"id":"safe","purpose":"第一张本可编译","changes":{"camera.angle":"正面平视"}},
                    {"id":"blocked","purpose":"第二张重复写同一个眼睑字段",
                     "assets":[{"id":"fixture.expression","subject":"a"}],**other},
                ]})
                code,out=self.event("series-plan","-","--beats",beats,"--json",data=json.dumps(base))
                self.assertEqual(code,2,out)
                self.assertNotIn("shots",out)
                self.assertEqual(out["error"]["code"],"beat_write_overlap")
                self.assertEqual(out["error"]["beat_index"],2)
                self.assertEqual(out["error"]["paths"],[path])

    def test_dual_stdin_and_empty_selection_errors_are_atomic(self):
        code,error=self.event("draft","-","--assets","-","--json")
        self.assertEqual((code,error["error"]["code"]),(2,"stdin_conflict"))
        path=self.jsonfile("empty.json",{"selections":[]})
        code,error=self.event("assets","compose","-","--selections",path,
                              "--json",data='{"fields":{}}')
        self.assertEqual((code,error["error"]["code"]),(2,"asset_invalid_selections"))
        self.assertNotIn("scene",error)


if __name__=="__main__":
    unittest.main()
