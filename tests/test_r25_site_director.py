"""Ordinary destination portraits retain a readable person and a real second read."""
from copy import deepcopy
import unittest

from ds.create import create_portraits
from ds.visual_director import build_visual_director
from ds.compiler import compile_scene
from ds.frame_coordination import require_coordination


def first(brief):
    result=create_portraits(brief,count=1)
    assert result["delivery_status"]=="ready",result["questions"]
    return result["options"][0]


def attention(row):
    return next((r for r in build_visual_director(row["scene"])["relations"]
                 if r["id"]=="portrait.context-attention" and r["status"]=="ready"),None)


class SiteDirector(unittest.TestCase):
    def test_gate_and_cultivation_have_real_wider_side_without_shrinking_person(self):
        for brief,kind,carrier in (("一位女生在古城门前","gate","城门"),
                                   ("一位女生在茶园","garden","植被")):
            with self.subTest(brief=brief):
                row=create_portraits(brief)["options"][0]
                fields=row["scene"]["fields"]
                x,_,w,h=row["policy"]["planned_geometry"]["box"]
                self.assertAlmostEqual(h,.84)
                self.assertGreater(abs(x-(1-x-w)),.15)
                self.assertEqual(row["policy"]["scene_effects"]["context"]["kind"],kind)
                self.assertIn(carrier,fields["depth"]["value"])
                side="左侧" if x>1-x-w else "右侧"
                self.assertIn(side+"较大的空间",fields["depth"]["value"])
                cue=attention(row)
                self.assertIsNotNone(cue)
                self.assertIn(carrier,cue["cue"])
                self.assertIn(side,cue["cue"])
                self.assertIn("支撑",cue["cue"])
                self.assertIn("视线",cue["cue"])
                for key in ("subjects.a.pose","subjects.a.action","subjects.a.gaze"):
                    self.assertNotIn(key,fields)
                for invented in ("梯田","茶垄","采茶筐","小路","栏杆"):
                    self.assertNotIn(invented,row["prompt"])

    def test_coastal_arch_window_is_frame_not_generic_coast_only(self):
        row=first("一位女生在海边拱窗旁")
        fields=row["scene"]["fields"]
        method=row["policy"]["composition_method"]
        self.assertIsNotNone(method)
        self.assertEqual(method["id"],"atl-04-f67358ac8452")
        self.assertEqual(method["carrier"],"拱窗")
        self.assertAlmostEqual(row["policy"]["planned_geometry"]["box"][3],.84)
        self.assertIn("开口边缘",fields["depth"]["value"])
        self.assertIn("海",fields["depth"]["value"])
        self.assertNotIn("室内",fields["light"]["value"])
        self.assertIn("拱窗",attention(row)["cue"])
        self.assertTrue(require_coordination(compile_scene(row["scene"],delivery=True))["ok"])

    def test_stair_retains_existing_high_view_and_grounded_attention(self):
        row=first("一位女生在石质旋梯上")
        self.assertTrue(row["id"].endswith("/high-right"))
        self.assertAlmostEqual(row["policy"]["planned_geometry"]["box"][3],.55)
        self.assertIn("斜俯拍",row["scene"]["fields"]["camera.angle"]["value"])
        cue=attention(row)
        self.assertIsNotNone(cue)
        self.assertIn("旋梯",cue["cue"])
        self.assertIn("踏面",cue["cue"])
        self.assertNotIn("扶手",cue["cue"])
        self.assertNotIn("subjects.a.hand_gesture",row["scene"]["fields"])

    def test_existing_walk_keeps_real_action_and_gets_wider_side_direction(self):
        row=first("一位女生在茶园漫步")
        self.assertEqual(row["scene"]["fields"]["subjects.a.action"]["value"],"漫步")
        self.assertIsNone(attention(row))
        self.assertIn("行进方向朝画面",row["prompt"])
        self.assertNotIn("subjects.a.pose",row["scene"]["fields"])

    def test_author_motion_visibility_and_explicit_light_remain_authoritative(self):
        for brief in ("一位女生在古城门前，视线看向镜头",
                      "一位女生在茶园，站立不动",
                      "一位女生在海边拱窗旁，光线：伦勃朗光"):
            with self.subTest(brief=brief):
                row=create_portraits(brief)["options"][0]
                self.assertIsNone(attention(row))
        row=first("一位女生在古城门前")
        changed=deepcopy(row)
        changed["scene"]["goal"]="一位女生在古城门前，不要转动头部"
        changed["scene"]["fields"]["negative"]={"status":"specified","value":"不要转动头部","source":"author"}
        self.assertIsNone(attention(changed))

    def test_scene_replacement_and_exclusion_recompute_current_evidence(self):
        from ds.scene_visual_effects import stale_author_fact_effects
        from ds.shot_language import method_for_frame
        row=first("一位女生在古城门前")
        changed=deepcopy(row)
        scene=changed["scene"]
        scene["goal"]="一位女生在纯色墙前"
        scene["fields"]["scene"]={"status":"specified","value":"纯色墙前","source":"author"}
        self.assertIsNone(attention(changed))
        self.assertTrue(any(i["path"] in ("fields.depth","fields.light")
                            for i in stale_author_fact_effects(scene)))
        self.assertFalse(require_coordination(compile_scene(scene,delivery=True))["ok"])
        row=first("一位女生在海边拱窗旁")
        scene=deepcopy(row["scene"])
        scene["fields"]["negative"]={"status":"specified","value":"窗框","source":"author"}
        self.assertIsNone(method_for_frame(scene["fields"],goal=scene["goal"]))
        self.assertFalse(require_coordination(compile_scene(scene,delivery=True))["ok"])
        # Nearby named theme does not prove a physical cultivation site.
        row=first("一位女生在茶园主题咖啡馆")
        self.assertNotEqual(row["policy"]["scene_effects"]["context"]["kind"],"garden")

    def test_explicit_depth_or_primary_reader_does_not_add_new_attention(self):
        row=first("一位女生在古城门前")
        changed=deepcopy(row)
        changed["scene"]["fields"]["depth"]={"status":"specified","value":"背景采用简洁虚化","source":"author"}
        self.assertIsNone(attention(changed))
        row=create_portraits("一位女生在古城门前，第一眼看面部")["options"][0]
        self.assertIsNone(attention(row))

    def test_existing_horizontal_direction_reservation_is_not_overridden(self):
        row=first("女生在车站，行走，全身，横幅16:9")
        self.assertIn("不指定行进方向", row["scene"]["fields"]["depth"]["value"])
        self.assertNotIn("行进方向朝画面", row["prompt"])

    def test_full_director_does_not_assume_environment_from_unbound_typed_exclusions(self):
        row=first("一位女生在古城门前")
        changed=deepcopy(row)
        changed["scene"]["fields"]["framing"]={"status":"specified","value":{
            "description":"全身","excluded":["object:city-gate"]},"source":"author"}
        self.assertIsNone(attention(changed))
        self.assertFalse(require_coordination(compile_scene(changed["scene"],delivery=True))["ok"])
