"""Cross-command regressions for the coherent-frame audit."""
import json
import unittest
from copy import deepcopy
from test_compiler import make_scene, add_subject, field
from ds.compiler import compile_scene, validate_scene
from ds.frame_review import frame_review_plan
from ds.render_preflight import preflight_render
from ds.light_study import build_light_study, LightStudyError
from ds.scene_context import revise_goal_context
from ds.compact_prompt import compact_prompt
from ds.render.render_service import prepare_render_prompt
from ds.composition_plan import plan_composition
from ds.series import audit_series

def portrait():
    scene = make_scene("portrait")
    add_subject(scene, "a")
    scene["fields"]["layout"] = field({"anchors": [
        {"id": "face", "label": "人物脸部", "role": "主体", "subject": "a", "box": [.2,.2,.2,.3], "keep": True},
        {"id": "sign", "label": "广告牌", "role": "背景", "box": [.8,.2,.1,.1], "keep": False},
    ]})
    return scene

class CoherentFrameTests(unittest.TestCase):
    def test_nested_exclusion_matches_top_level(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"shot":"中景", "controls":{"excluded":["anchor:sign"]}})
        top = deepcopy(scene)
        top["fields"]["framing"] = field({"shot":"中景","excluded":["anchor:sign"]})
        self.assertEqual(compile_scene(scene)["prompt"], compile_scene(top)["prompt"])
        nested_render = prepare_render_prompt(compile_scene(scene), "unified", None)
        top_render = prepare_render_prompt(compile_scene(top), "unified", None)
        self.assertEqual(nested_render["prompt"], top_render["prompt"])
        self.assertIn("需出画", nested_render["prompt"])
        self.assertIn("广告牌", nested_render["prompt"])
        self.assertNotIn("广告牌的归一化框位", nested_render["prompt"])
        self.assertEqual(frame_review_plan(scene)["requirements"], frame_review_plan(top)["requirements"])
        self.assertNotIn("layout.anchor:sign", [i["id"] for i in frame_review_plan(scene)["requirements"]])

    def test_offscreen_projection_shared_by_review_and_handoff(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"subject_visibility":{"a":{"mode":"offscreen"}}})
        scene["production"] = {"delivery":{"count":1,"independent":True,"width_px":1500,"height_px":1000}}
        backend = {"name":"fake","evidence":"declared","sizes":[{"width_px":1500,"height_px":1000}],
                   "layout_controls":{"evidence":"declared","features":{"regions":"conditioned"}}}
        result = preflight_render(scene, backend, layout_policy={"regions":"required"})
        self.assertTrue(result["ok"], result)
        self.assertNotIn("face", [r["id"] for r in result["layout_preflight"]["handoff"]["regions"]])
        self.assertNotIn("layout.anchor:face", [r["id"] for r in frame_review_plan(scene)["requirements"]])
        self.assertIn("face", [r["id"] for r in scene["fields"]["layout"]["value"]["anchors"]])
        unified = prepare_render_prompt(compile_scene(scene), "unified", None)
        self.assertIn("人物本镜在画外，不入画", unified["prompt"])
        self.assertNotIn("人物脸部", unified["prompt"])
        self.assertFalse(any(row["path"] == "fields.layout.value.anchors.0.box"
                             for row in unified["prompt_projection"]["semantic_trace"]))

    def test_structured_goal_reconciliation(self):
        scene = portrait()
        scene["goal"] = "人物穿红色衬衫。"
        scene["fields"]["subjects.a.clothing"] = field({"description":"红色衬衫"})
        updated = deepcopy(scene)
        new = {"description":"蓝色衬衫"}
        updated["fields"]["subjects.a.clothing"]["value"] = new
        revise_goal_context(scene, updated, {"subjects.a.clothing":new})
        self.assertEqual(updated["goal"], "人物穿蓝色衬衫。")
        self.assertEqual(updated["provenance"]["original_goal"], scene["goal"])

    def test_hands_only_cannot_study_facial_lighting(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"subject_visibility":{"a":{"mode":"partial","parts":["hands"]}}})
        with self.assertRaises(LightStudyError):
            build_light_study(scene)

    def test_compact_retains_material_difference_in_scale(self):
        small = portrait()
        large = deepcopy(small)
        small["fields"]["layout"]["value"]["anchors"][0]["box"] = [.25,.27,.1,.16]
        large["fields"]["layout"]["value"]["anchors"][0]["box"] = [.125,.17,.35,.36]
        self.assertNotEqual(compact_prompt(compile_scene(small))["prompt"], compact_prompt(compile_scene(large))["prompt"])
        a = prepare_render_prompt(compile_scene(small), "unified", None)
        b = prepare_render_prompt(compile_scene(large), "unified", None)
        self.assertNotEqual(a["prompt"], b["prompt"])
        for rendered, authored in ((a,small), (b,large)):
            box = authored["fields"]["layout"]["value"]["anchors"][0]["box"]
            self.assertTrue(any(row["path"] == "fields.layout.value.anchors.0.box"
                                and row["precision"] == "literal_required" and row["value"] == box
                                and row["cue"] in rendered["prompt"]
                                for row in rendered["prompt_projection"]["semantic_trace"]))

    def test_series_anchor_rename_is_not_real_composition_change(self):
        scene = portrait()
        scene["fields"]["framing"] = field({"shot":"中景"})
        scene["fields"]["camera.angle"] = field({"vertical":"平视","horizontal":"正面"})
        scene["fields"]["subjects.a.pose"] = field({"stance":"站立"})
        scene["fields"]["composition"] = field({"arrangement":"三分"})
        layout = scene["fields"]["layout"]["value"]
        layout["anchors"][0]["box"] = [1/3-.1,.2,.2,.3]
        layout["attention"] = ["face"]
        request = {"layers":[{"id":"thirds","method":"atl-04-cf9e3946d821","role":"skeleton","scope":"frame",
                              "params":{"subject_line":"左侧纵向三分线"},"bindings":{"subject":"anchor:face"}}]}
        scene = plan_composition(scene, request, apply=True)
        renamed = json.loads(json.dumps(scene).replace('"face"', '"new-face"').replace('anchor:face', 'anchor:new-face'))
        expected = audit_series([scene,scene])["pairs"][0]["assessment"]["kind"]
        self.assertEqual(expected, "firm_duplicate")
        self.assertEqual(audit_series([scene,renamed])["pairs"][0]["assessment"]["kind"], expected)

def rooftop():
    scene = portrait()
    scene["goal"] = "楼顶收衣的生活瞬间"
    scene["fields"]["layout"] = field({"anchors":[
        {"id":"face","label":"人物脸部","role":"主体","subject":"a","box":[.59,.21,.18,.23]},
        {"id":"shirt","label":"白衬衫","role":"道具","box":[.15,.12,.26,.34]},
        {"id":"clip","label":"衣夹","role":"道具","box":[.39,.17,.04,.07]},
        {"id":"jar","label":"插花玻璃罐","role":"道具","box":[.58,.63,.2,.22]}],
        "attention":["face","clip","jar"]})
    scene["production"] = {"blocking":{"objects":{key:{"kind":"prop","label":label}
        for key,label in (("clip","衣夹"),("jar","插花玻璃罐"),("shirt","白衬衫"))},
        "actors":{"a":{"hands":{"right":"object:clip","left":"object:jar"}}}}}
    return scene

def story():
    return {"effect":"anticipation","subject":"a","cue_anchor":"shirt","mechanism":"approach",
            "evidence":"风使白衬衫贴向脸","reaction":"偏头抬手挡布，露出笑容"}

class CoordinationTests(unittest.TestCase):
    def test_unexplained_multiple_props_are_reviewable_not_deleted(self):
        scene = rooftop()
        result = compile_scene(scene, delivery=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["coordination_status"], "needs_review")
        self.assertIn("HARMONY_PROP_DUTY_REVIEW", {i["code"] for i in result["issues"]})
        self.assertIn("插花玻璃罐", result["prompt"])
        self.assertEqual(result["scene"], scene)

    def test_typed_story_cannot_require_occupied_hand_to_be_free(self):
        scene = rooftop()
        relation = {**story(), "left_hand_contact":"free"}
        scene["fields"]["scene"] = field({"controls":{"story_relations":[relation]}})
        result = validate_scene(scene, strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("HARMONY_HAND_CONFLICT", {i["code"] for i in result["issues"]})

    def test_coherent_event_and_declared_prop_duties(self):
        scene = rooftop()
        layout = scene["fields"]["layout"]["value"]
        layout["anchors"] = [a for a in layout["anchors"] if a["id"] != "jar"]
        layout["attention"] = ["face","shirt","clip"]
        del scene["production"]["blocking"]["actors"]["a"]["hands"]["left"]
        del scene["production"]["blocking"]["objects"]["jar"]
        scene["fields"]["scene"] = field({"description":"楼顶晾衣","controls":{
            "event_beat":{"event":"阵风吹起白衫","phase":"onset","evidence":"白衫鼓起"},
            "story_relations":[{**story(),"left_hand_contact":"free","right_hand_contact":"object:clip"}],
            "element_duties":[{"anchor":"face","role":"primary","reason":"表情是反应落点"},
                              {"anchor":"shirt","role":"support","reason":"触发人物反应"},
                              {"anchor":"clip","role":"support","reason":"交代收衣动作"}]}})
        result = compile_scene(scene, delivery=True)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["coordination_status"], "ready")
        self.assertIn("白衬衫", compact_prompt(result)["prompt"])
        review = frame_review_plan(scene)
        self.assertIn("harmony.event", [r["id"] for r in review["requirements"]])
        self.assertIn("harmony.visual_unity", [r["id"] for r in review["requirements"]])
        self.assertFalse(review["media_read"])

    def test_review_warns_for_unresolved_prose_reaction(self):
        scene = rooftop()
        scene["fields"]["scene"] = field({"controls":{"story_relations":[story()]}})
        result = validate_scene(scene, strict=True)
        self.assertTrue(result["ok"])
        self.assertIn("HARMONY_REACTION_REVIEW", {i["code"] for i in result["issues"]})

    def test_explicit_priority_conflict_without_composition_plan(self):
        scene = rooftop()
        scene["fields"]["visual_priority"] = field("先看插花玻璃罐，再看人物脸部")
        result = validate_scene(scene, strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("HARMONY_PRIORITY_CONFLICT", {i["code"] for i in result["issues"]})

    def test_over_orchestration_is_not_preview_only(self):
        scene = rooftop()
        request = {"intent":{"statement":"脸部优先","primary":"anchor:face","supporting":["anchor:clip","anchor:jar"]},
                   "layers":[{"id":f"weight-{i}","role":"weight","method":"atl-04-61232d8de576",
                              "params":{"empty_share_pct":55+i,"empty_surface":"光线均匀的墙面","anchor_position":"画面右下"}}
                              for i in range(9)]}
        candidate = plan_composition(scene, request, apply=True)
        result = compile_scene(candidate, delivery=True)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["coordination_status"], "needs_review")
        self.assertIn("HARMONY_OVER_ORCHESTRATION", {i["code"] for i in result["issues"]})

    def test_static_scene_needs_no_event(self):
        scene = make_scene("scene")
        result = compile_scene(scene)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["coordination_status"], "ready")
        self.assertNotIn("harmony.event", [r["id"] for r in frame_review_plan(scene)["requirements"]])

class DeliveryRegressions(unittest.TestCase):
    def cli(self, scene, *args):
        from test_cli import run_cli
        proc = run_cli(*args, data=json.dumps(scene))
        return proc.returncode, json.loads(proc.stdout)

    def test_coherence_gate_withholds_only_when_requested(self):
        scene = rooftop()
        code, legacy = self.cli(scene,"compile","-","--delivery","--prompt-style","compact","--json")
        self.assertEqual(code,0)
        self.assertTrue(legacy["prompt"])
        code, gated = self.cli(scene,"compile","-","--delivery","--require-coordination","--prompt-style","compact","--json")
        self.assertEqual(code,2)
        self.assertFalse(gated["prompt"])
        self.assertEqual(gated["coordination_status"],"needs_review")
        self.assertIsNone(gated["scene"])
        self.assertEqual(gated["source_trace"]["status"], "omitted")
        code, explicit = self.cli(scene,"compile","-","--delivery","--require-coordination","--prompt-style","compact","--json","--include-source")
        self.assertEqual(code,2)
        self.assertFalse(explicit["prompt"])
        self.assertEqual(explicit["scene"],legacy["scene"])
        code, report = self.cli(scene,"validate","-","--strict","--require-coordination","--json")
        self.assertEqual(code,2)
        self.assertIn("COORDINATION_REVIEW_REQUIRED",{i["code"] for i in report["issues"]})

    def test_layout_map_and_review_with_all_subject_anchors_offscreen(self):
        scene = portrait()
        scene["fields"]["layout"]["value"]["anchors"].pop()
        scene["fields"]["framing"] = field({"subject_visibility":{"a":{"mode":"offscreen"}}})
        code, mapped = self.cli(scene,"layout-map","-","--json")
        self.assertEqual(code,0,mapped)
        self.assertEqual(mapped["regions"],[])
        self.assertEqual(mapped["excluded_region_ids"],["face"])
        review = frame_review_plan(scene)
        self.assertIn("framing.subject_scope:a",{r["id"] for r in review["requirements"]})
        self.assertNotIn("layout.anchor:face",{r["id"] for r in review["requirements"]})

    def test_template_and_light_study_sync_goal(self):
        from test_scene_templates import _example
        from ds.scene_templates import plan_scene_template
        identity, scene, params, _ = _example(0)
        scene["goal"] = "人物位于画面右侧。"
        scene["fields"]["composition"] = field("人物位于画面右侧")
        after = plan_scene_template(scene, identity, params, replace=["composition.description"])["scene"]
        self.assertNotIn("人物位于画面右侧",after["goal"])
        self.assertEqual(after["provenance"]["original_goal"],scene["goal"])
        scene = portrait()
        scene["goal"] = "人物接受左前方窗光。"
        scene["fields"]["light"] = field("左前方窗光")
        study = build_light_study(scene)
        self.assertEqual(len(study["shots"]),6)
        for shot in study["shots"]:
            self.assertNotIn("左前方窗光",shot["prompt"])
            self.assertEqual(shot["scene"]["provenance"]["original_goal"],scene["goal"])

    def test_story_gaze_must_match_existing_target(self):
        scene = rooftop()
        scene["fields"]["subjects.a.gaze"] = field({"target":"object:clip"})
        scene["fields"]["scene"] = field({"controls":{"story_relations":[{**story(),"reaction_gaze_target":"object:jar"}]}})
        result = validate_scene(scene,strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("HARMONY_GAZE_CONFLICT",{i["code"] for i in result["issues"]})

    def test_holistic_review_not_replaced_by_geometry_pass(self):
        from ds.frame_review import review_frame
        scene = rooftop()
        plan=frame_review_plan(scene)
        items=[{"id":r["id"],"state":"pass",
                **({"note":"合成结构观测，包含明确手部接触"} if r.get("evidence_required") else {})}
               for r in plan["requirements"] if not r["id"].startswith("harmony.")]
        result=review_frame(scene,{"plan_id":plan["plan_id"],"items":items})
        self.assertFalse(result["ready"])
        self.assertEqual(result["assessment"]["structural_observations"],"passed")
        self.assertEqual(result["assessment"]["artistic_observations"],"incomplete")
        self.assertFalse(result["media_read"])

    def test_compact_light_carries_visible_lighting_not_review_wording(self):
        scene = portrait()
        shot=build_light_study(scene)["shots"][0]["scene"]
        full=compile_scene(shot)
        result=compact_prompt(full)
        self.assertEqual(result["prompt_projection"]["version"],3)
        self.assertNotIn("复核：",result["prompt"])
        self.assertNotIn("灯位参数：",result["prompt"])
        self.assertIn("参考色温",result["prompt"])
        self.assertIn("光照强度比",result["prompt"])
        self.assertIn("较弱",result["prompt"])
        self.assertTrue(any(row["reason"]=="review_metadata" for row in result["prompt_projection"]["omitted"]))
        unified = prepare_render_prompt(full, "unified", None)
        self.assertEqual(unified["prompt_projection"]["version"],10)
        for unwanted in ("复核：","灯位参数："):
            self.assertNotIn(unwanted,unified["prompt"])
        for expected in ("参考色温","光照强度比","较弱"):
            self.assertIn(expected,unified["prompt"])
        self.assertTrue(any(row["reason"]=="review_metadata" for row in unified["prompt_projection"]["omitted"]))

    def test_mechanical_pass_without_visible_evidence_is_unknown(self):
        from ds.frame_review import review_frame
        scene = rooftop()
        plan = frame_review_plan(scene)
        items = [{"id":row["id"],"state":"pass",
                  **({"note":"合成结构观测"} if row.get("evidence_required") and not row["id"].startswith("harmony.") else {})}
                 for row in plan["requirements"]]
        result = review_frame(scene,{"plan_id":plan["plan_id"],"items":items})
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(result["assessment"]["artistic_observations"],"incomplete")
        items = [{**row,**({"note":"观察者明确记录主次与持物关系"} if row["id"].startswith("harmony.") else {})} for row in items]
        self.assertTrue(review_frame(scene,{"plan_id":plan["plan_id"],"items":items})["ok"])

    def test_out_of_frame_hands_do_not_require_story_reaction_binding(self):
        scene = rooftop()
        scene["fields"]["framing"] = field({"subject_visibility":{"a":{"mode":"partial","parts":["face"]}}})
        scene["fields"]["scene"] = field({"controls":{"story_relations":[{**story(),"reaction":"抬眉露出惊讶神情"}]}})
        result = compile_scene(scene,delivery=True)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["coordination_status"],"ready")
        self.assertNotIn("HARMONY_REACTION_REVIEW",{i["code"] for i in result["issues"]})

    def test_multiple_visible_props_without_layout_still_reviewable_and_resolvable(self):
        scene = rooftop()
        del scene["fields"]["layout"]
        report = compile_scene(scene, delivery=True)
        self.assertTrue(report["ok"], report["issues"])
        self.assertEqual(report["coordination_status"], "needs_review")
        scene["fields"]["scene"] = field({"description":"楼顶收衣","controls":{"element_duties":[
            {"object":"clip","role":"support","reason":"说明收衣动作"},
            {"object":"jar","role":"context","reason":"顺手把花带入室内，弱化"},
        ]}})
        result = compile_scene(scene,delivery=True)
        self.assertTrue(result["ok"],result["issues"])
        self.assertEqual(result["coordination_status"],"ready")
        self.assertIn("插花玻璃罐",result["prompt"])
        self.assertIn("衣夹",result["prompt"])
        self.assertNotIn("layout",result["scene"]["fields"])

    def test_conflicting_explicit_priority_and_duty_without_attention(self):
        scene = rooftop()
        del scene["fields"]["layout"]["value"]["attention"]
        scene["fields"]["visual_priority"] = field({"anchor":"jar"})
        scene["fields"]["scene"] = field({"controls":{"element_duties":[
            {"anchor":"face","role":"primary","reason":"表情是主落点"},
            {"anchor":"clip","role":"support","reason":"收衣动作"},
            {"anchor":"jar","role":"support","reason":"带花回家"},
        ]}})
        result = validate_scene(scene,strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("HARMONY_PRIORITY_CONFLICT",{i["code"] for i in result["issues"]})

    def test_conflicting_secondary_read_cannot_hide_behind_matching_primary(self):
        scene = rooftop()
        scene["fields"]["visual_priority"] = field("先看人物脸部，再看插花玻璃罐，最后看衣夹")
        scene["fields"]["scene"] = field({"controls":{"element_duties":[
            {"anchor":"face","role":"primary","reason":"表情优先"},
            {"anchor":"clip","role":"support","reason":"收衣动作"},
            {"anchor":"jar","role":"support","reason":"把花带回室内"},
        ]}})
        result = validate_scene(scene,strict=True)
        self.assertFalse(result["ok"])
        self.assertIn("HARMONY_PRIORITY_CONFLICT",{i["code"] for i in result["issues"]})

    def test_unknown_priority_tail_requires_review_not_erasure(self):
        scene = portrait()
        scene["fields"]["layout"]["value"]["attention"] = ["face"]
        scene["fields"]["visual_priority"] = field("先看人物脸部，再读不可描述的背景线索")
        result = compile_scene(scene,delivery=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["coordination_status"],"needs_review")
        self.assertIn("HARMONY_PRIORITY_REVIEW",{i["code"] for i in result["issues"]})

    def test_object_primary_and_independent_prose_without_layout(self):
        scene = rooftop()
        del scene["fields"]["layout"]
        scene["fields"]["scene"] = field({"controls":{"element_duties":[
            {"object":"jar","role":"primary","reason":"花罐是主体"},
            {"object":"clip","role":"support","reason":"交代收衣"},
        ]}})
        scene["fields"]["visual_priority"] = field("先看衣夹")
        result = validate_scene(scene,strict=True)
        self.assertNotEqual(result["coordination_status"],"ready")
        scene["fields"]["visual_priority"] = field("插花玻璃罐")
        # Blocking labels are the only authoritative object names without layout.
        scene["production"]["blocking"]["objects"]["jar"]["label"] = "插花玻璃罐"
        self.assertEqual(validate_scene(scene,strict=True)["coordination_status"],"ready")
