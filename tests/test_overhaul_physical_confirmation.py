"""Confirming residual prose cannot waive a proved same-frame contradiction."""
import unittest
from ds.create import create_portraits
from ds.flow_contract import confirm_intent
from ds.compiler import compile_scene
from ds.intent_planner import plan_intent


class PhysicalConfirmation(unittest.TestCase):
    def test_impossible_current_relations_do_not_become_ready_after_confirmation(self):
        for clause in ("走路，双脚同时离地","已经落地，双脚悬空",
                       "单膝跪地，双膝均触地",
                       "嘴唇闭合，正在张嘴打哈欠",
                       "双手都空着，左手拿咖啡杯",
                       "两脚完全出画"):
            with self.subTest(clause=clause):
                brief="成年女生在公园，全身，9:16，"+clause
                p=plan_intent(brief,_include_choices=False)
                # Hard source conflict or a strict current-frame geometry
                # rejection is sufficient; mere unparsed-prose acceptance isn't.
                try:
                    r=create_portraits(brief,count=1)
                    if r["delivery_status"]=="needs_confirmation":
                        s=confirm_intent(r["options"][0]["scene"])
                    else:
                        s=r["options"][0]["scene"]
                    out=compile_scene(s,delivery=True)
                    self.assertFalse(out["ok"],{"clause":clause,"plan":p["conflicts"],"issues":out["issues"]})
                except ValueError as exc:
                    self.assertTrue(getattr(exc,"code",None),str(exc))

    def test_compatible_current_states_are_not_overgeneralized(self):
        for clause in ("走路，右脚脚尖触地","坐着，双脚悬空","双膝跪地",
                       "嘴唇微张，正在张嘴打哈欠","左手空手，右手拿咖啡杯"):
            with self.subTest(clause=clause):
                p=plan_intent("女生在公园，全身，"+clause,_include_choices=False)
                self.assertFalse(p["conflicts"],p["conflicts"])

    def test_modal_and_represented_contradiction_is_not_current_state(self):
        for clause in ("如果跳起，双脚悬空","海报写着“单膝跪地，双膝均触地”",
                       "走路或者跳跃，尚未决定","双脚同时离地？"):
            with self.subTest(clause=clause):
                p=plan_intent("女生在公园，"+clause,_include_choices=False)
                self.assertFalse(any("当前相位" in c.get("message","") or "膝" in c.get("message","")
                                     for c in p["conflicts"]),p["conflicts"])


    def test_strict_replay_rejects_a_manually_retained_conflicting_goal(self):
        from copy import deepcopy
        original=create_portraits("女生在公园，全身，9:16",count=1)["options"][0]["scene"]
        for clause in ("走路，双脚同时离地","已经落地，双脚悬空",
                       "单膝跪地，双膝均触地","嘴唇闭合，正在张嘴打哈欠",
                       "双手都空着，左手拿咖啡杯","两脚完全出画"):
            with self.subTest(clause=clause):
                scene=deepcopy(original)
                scene["goal"]="女生在公园，全身，9:16，"+clause
                out=compile_scene(scene,delivery=True)
                self.assertFalse(out["ok"],out)
                self.assertTrue(any(i.get("severity")=="error" and i.get("code")!="INTENT_CONFIRMATION_REQUIRED"
                                    for i in out["issues"]),out["issues"])

    def test_same_hand_obligations_cannot_be_submitted_as_residual_prose(self):
        from copy import deepcopy
        original=create_portraits('女生在公园，全身，9:16',count=1)['options'][0]['scene']
        for clause in ('左手同时必须空着又必须握住咖啡杯',
                       '左手必须空着，同时左手必须握住咖啡杯',
                       '左手空着又握住咖啡杯', '左手握住咖啡杯并且空着',
                       '双手必须空着且右手拿咖啡杯'):
            with self.subTest(clause=clause):
                brief='女生在公园，全身，9:16，'+clause
                plan=plan_intent(brief,_include_choices=False)
                self.assertTrue(any(x['path']=='subjects.a.hand_gesture' for x in plan['conflicts']),plan['conflicts'])
                scene=deepcopy(original);scene['goal']=brief
                result=compile_scene(scene,delivery=True)
                self.assertFalse(result['ok'],result)
                self.assertTrue(any(i.get('severity')=='error' and i.get('code')!='INTENT_CONFIRMATION_REQUIRED' for i in result['issues']))
        for clause in ('左手一开始空着，随后握住咖啡杯','左手空着且右手必须握住咖啡杯',
                       '左手可以空着或者握住咖啡杯','如果左手空着又握住咖啡杯',
                       '海报写着“左手空着又握住咖啡杯”','左手空着又握住咖啡杯？'):
            with self.subTest(clause=clause):
                p=plan_intent('女生在公园，'+clause,_include_choices=False)
                self.assertFalse(any(x['path']=='subjects.a.hand_gesture' for x in p['conflicts']),p['conflicts'])
