"""Performance observations never impersonate identity, geometry, or image QA."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from ds.series import audit_series

ROOT = Path(__file__).resolve().parents[1]


def frame(**extra):
    value = {
        "schema_version": 1, "profile": "portrait", "goal": "人物望向窗边",
        "fields": {
            "subjects.a.appearance": {"status":"specified","value":"虚构人物，椭圆脸"},
            "subjects.a.pose": {"status":"specified","value":"靠在窗边"},
            "camera.angle": {"status":"specified","value":"平视"},
            "framing": {"status":"specified","value":"近景"},
            "composition": {"status":"specified","value":"窗框在右"},
        },
    }
    value["fields"].update({path:{"status":"specified","value":raw} for path,raw in extra.items()})
    return value


def face(axis, value, actor="a"):
    return {f"subjects.{actor}.{axis}":value}


class FacialPerformanceAuditTests(unittest.TestCase):
    def performance(self, *scenes, **kwargs):
        found = audit_series(list(scenes), **kwargs)
        self.assertTrue(found["ok"], found)
        self.assertIn("facial_performance", found)
        return found["facial_performance"]

    def test_legacy_audit_stays_identical_and_does_not_report_inactive_or_static_features(self):
        first = frame(**{"subjects.a.iris_color":"深棕","subjects.a.face_shape":"椭圆"})
        second = deepcopy(first)
        legacy = audit_series([first, second])
        self.assertNotIn("facial_performance", legacy)
        second["fields"]["subjects.a.eyelids"] = {"status":"unknown","value":None}
        second["fields"]["subjects.a.gaze_expression"] = {"status":"not_applicable","value":None}
        self.assertEqual(audit_series([first, second]), legacy)

    def test_repeated_face_is_not_resolved_by_differing_style_or_identity_or_framing(self):
        first = frame(**face("eyelids",{"state":"half_open"}))
        second = deepcopy(first)
        second["fields"]["subjects.a.appearance"]["value"] = "虚构人物，方脸"
        second["fields"]["style"] = {"status":"specified","value":"水墨"}
        second["fields"]["framing"]["value"] = "中景"
        untouched = audit_series([frame(),frame(framing="中景")])
        actual = audit_series([first,second])
        report = actual.pop("facial_performance")
        self.assertEqual(actual["pairs"], untouched["pairs"])
        self.assertEqual(actual["summary"], untouched["summary"])
        self.assertEqual(report["pairs"][0]["classification"], "same_signature")
        self.assertEqual(report["pairs"][0]["confirmed_changed_axes"], [])
        self.assertTrue(report["pairs"][0]["warnings"])
        self.assertEqual(report["actual_image"],"not_inspected")

    def test_limited_smile_synonyms_and_structure_have_different_verdicts(self):
        one = frame(**face("mouth_expression","浅笑"))
        two = frame(**face("mouth_expression","微笑"))
        three = frame(**face("mouth_expression","闭唇浅笑，嘴角向一侧收紧"))
        report = self.performance(one,two,three)
        self.assertEqual([p["classification"] for p in report["pairs"]],
                         ["equivalent_expression","unconfirmed_change"])
        a = frame(**face("mouth_expression",{"state":"parted","smile_intensity":"subtle","teeth_visible":False}))
        b = frame(**face("mouth_expression",{"state":"parted","smile_intensity":"subtle","teeth_visible":True}))
        pair = self.performance(a,b)["pairs"][0]
        self.assertEqual(pair["classification"],"confirmed_change")
        self.assertEqual(pair["confirmed_changed_axes"],["mouth_expression"])

    def test_structure_and_prose_can_join_only_on_exact_known_states(self):
        a = frame(**face("eyelids",{"state":"closed"}))
        b = frame(**face("eyelids","眼睑闭合"))
        c = frame(**face("eyelids","眼睑半开"))
        result = self.performance(a,b,c)
        self.assertEqual([p["classification"] for p in result["pairs"]],
                         ["equivalent_expression","confirmed_change"])
        self.assertEqual(result["pairs"][1]["confirmed_changed_axes"],["eyelids"])

    def test_absent_axes_and_separate_subjects_cannot_be_claimed_as_visible_variation(self):
        a = frame(**{**face("eyelids","眼睑闭合"), **face("jaw_expression","下颌放松",actor="b")})
        b = frame(**face("brow_expression","眉峰略抬"))
        c = frame(**face("eyelids","眨眼瞬间",actor="b"))
        d = frame(**face("eyelids","眼睑闭合"))
        report = self.performance(a,b,c,d)
        self.assertEqual([(row["left"],row["right"],row["subject"],row["classification"]) for row in report["pairs"]],
                         [(0,1,"a","insufficient_overlap")])
        self.assertEqual(report["pairs"][0]["confirmed_changed_axes"],[])
        x = frame(**face("gaze_expression","定定注视"))
        y = deepcopy(x)
        x["production"] = {"cast":{"a":{"id":"one","revision":1}}}
        y["production"] = {"cast":{"a":{"id":"two","revision":1}}}
        self.assertEqual(self.performance(x,y)["pairs"],[])

    def test_explicit_repeat_keeps_classification_and_other_warnings(self):
        a = frame(**face("eyelids","半开"))
        a["fields"]["framing"]["value"] = {"shot":"近景","excluded":["face"]}
        policy = {"must_lock":[],"allow":[],"repeats":[{"left":0,"right":1,"reason":"静止凝视呼应"}]}
        report = self.performance(a,a,baseline=a,variation=policy)
        pair = report["pairs"][0]
        self.assertEqual(pair["classification"],"same_signature")
        self.assertEqual(pair["intent"],"intentional_repeat")
        self.assertEqual(pair["reason"],"静止凝视呼应")
        self.assertEqual(pair["warnings"],[])
        self.assertEqual([r["code"] for r in report["frames"][0]["warnings"]],["FACIAL_FACE_EXCLUDED"])

    def test_visibility_is_warning_only_and_requires_explicit_facts(self):
        axes = {**face("eyelids","眼睑半开"), **face("cheek_expression","面颊稍提")}
        a = frame(**axes, framing={"shot":"近景","excluded":["near-eye"]})
        b = frame(**axes, framing={"shot":"背影"})
        c = frame(**axes, framing={"shot":"远景"}, focus={"primary":"subjects.a.eyelids"})
        d = frame(**axes, framing={"shot":"极远景"})
        e = frame(**axes, **{"camera.lens_mm":24}, framing={"shot":"中景"})
        report = self.performance(a,b,c,d,e)
        frame_codes = [[r["code"] for r in shot["warnings"]] for shot in report["frames"]]
        self.assertEqual(frame_codes, [["FACIAL_NEAR_EYE_EXCLUDED"],["FACIAL_BACK_VIEW"],
                                       ["FACIAL_PRIMARY_FACE_IN_LONG_SHOT"],[],[]])
        self.assertEqual(report["frames"][0]["warnings"][0]["axes"],["eyelids"])

    def test_overlapping_typed_claims_do_not_prove_visible_change(self):
        a = frame(**face("mouth_expression",{"state":"closed","teeth_visible":False}))
        b = frame(**face("mouth_expression",{"smile_intensity":"subtle","teeth_visible":False}))
        c = frame(**face("mouth_expression",{"state":"parted","teeth_visible":False}))
        for pair in self.performance(a,b,c)["pairs"]:
            self.assertEqual(pair["classification"],"unconfirmed_change")
            self.assertEqual(pair["confirmed_changed_axes"],[])
        self.assertEqual(self.performance(a,c)["pairs"][0]["classification"],"confirmed_change")
        a = frame(**face("eyelids",{"state":"closed"}))
        b = frame(**face("eyelids",{"state":"blinking"}))
        self.assertEqual(self.performance(a,b)["pairs"][0]["classification"],"unconfirmed_change")

    def test_smile_phase_alone_does_not_prove_visibly_different_still(self):
        a = frame(**face("mouth_expression",{"state":"closed","smile_intensity":"subtle","smile_phase":"emerging"}))
        b = frame(**face("mouth_expression",{"state":"closed","smile_intensity":"subtle","smile_phase":"fading"}))
        self.assertEqual(self.performance(a,b)["pairs"][0]["classification"],"unconfirmed_change")

    def test_stock_back_asset_is_warned_but_quoted_and_conditional_prose_are_not(self):
        catalog = json.loads((ROOT/"ds/asset_data/portraits.json").read_text())
        back = next(x["value"] for x in catalog["assets"] if x["id"]=="shot-back-view")
        a = frame(**face("gaze_expression","落点集中"), **{"camera.angle":back})
        b = frame(**face("gaze_expression","落点集中"),framing="面部不入画。")
        c = frame(**face("gaze_expression","落点集中"),framing="海报上有“面部不入画”。")
        d = frame(**face("gaze_expression","落点集中"),framing="如果切背影，面部不入画。")
        report = self.performance(a,b,c,d)
        self.assertEqual([[r["code"] for r in shot["warnings"]] for shot in report["frames"]],
                         [["FACIAL_BACK_VIEW"],["FACIAL_FACE_EXCLUDED"],[],[]])

    def test_composite_emotion_asset_and_typed_expression_are_first_class(self):
        catalog = json.loads((ROOT/"ds/asset_data/facial_expressions.json").read_text())
        emotions = {a["id"]:a["value"] for a in catalog["assets"] if a["id"].startswith("emotion-")}
        self.assertGreaterEqual(len(emotions),29)
        for identity,value in emotions.items():
            a = frame(**{"subjects.a.expression":value})
            a["fields"]["subjects.a.expression"]["source"] = "asset:"+identity
            report = self.performance(a)
            self.assertIn("expression",report["frames"][0]["subjects"][0]["signature"])

        plain = frame(**{"subjects.a.expression":{"description":"彼此静静看着"}})
        self.assertNotIn("facial_performance",audit_series([plain]))
        own = frame(**{"subjects.a.expression":{"mouth":"parted","teeth_visible":False}})
        peer = frame(**face("mouth_expression",{"state":"closed","teeth_visible":False}))
        pair = self.performance(own,peer)["pairs"][0]
        self.assertEqual(pair["classification"],"confirmed_change")
        self.assertEqual(pair["confirmed_changed_axes"],["mouth_expression"])

    def test_emotion_asset_id_never_substitutes_for_the_authored_value(self):
        a = frame(**{"subjects.a.expression":{"description":"同一份可见文本"}})
        b = deepcopy(a)
        a["fields"]["subjects.a.expression"]["source"] = "asset:emotion-gentle"
        b["fields"]["subjects.a.expression"]["source"] = "asset:emotion-appreciative"
        pair = self.performance(a,b)["pairs"][0]
        self.assertEqual(pair["classification"],"same_signature")
        self.assertEqual(pair["confirmed_changed_axes"],[])

    def test_actual_audit_cli_exit_code_and_read_only_trace(self):
        a = frame(**face("mouth_expression","微笑"))
        b = frame(**face("mouth_expression","浅笑"))
        b["fields"]["framing"]["value"] = {"shot":"近景","excluded":["face"]}
        payload = json.dumps([a,b],ensure_ascii=False)
        before = deepcopy([a,b])
        cp = subprocess.run([sys.executable,"-B","-m","ds","audit-series","-","--json"],
                            input=payload,text=True,capture_output=True,cwd=ROOT)
        self.assertEqual(cp.returncode,0,cp.stdout or cp.stderr)
        result = json.loads(cp.stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(result["facial_performance"]["pairs"][0]["classification"],"equivalent_expression")
        self.assertEqual(result["facial_performance"]["frames"][1]["warnings"][0]["code"],"FACIAL_FACE_EXCLUDED")
        self.assertEqual([a,b], before)


if __name__ == "__main__":
    unittest.main()
