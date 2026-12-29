"""Disjoint exact authored endpoint boxes cannot imply a current contact."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from test_r11_contact_contracts import scene, contact, compile_handoff


def anchor(id_,label,role,box,subject=None,keep=True):
    result={"id":id_,"label":label,"role":role,"box":box,"keep":keep}
    if subject:
        result["subject"]=subject
    return result


def source(*,legacy=False,body=False):
    s=scene()
    actors=s["production"]["blocking"]["actors"]
    if legacy:
        actors["a"]["hands"]={"left":"object:cup"}
    elif body:
        actors["a"]["contacts"]=[contact("left_elbow","body:a:left_knee","bear")]
    else:
        actors["a"]["contacts"]=[contact("left_hand","object:cup","grip",grip="precision")]
    a=anchor("endpoint","明确接触部位","左肘" if body else "左手",[.10,.3,.10,.1],"a")
    b=anchor("receiver","目标接触部位","左膝" if body else "物件",[.75,.3,.1,.15],"a" if body else None)
    s["fields"]["layout"]={"status":"specified","value":{"anchors":[a,b]}}
    if not body:
        s["fields"]["layout"]["value"]["controls"]={"bindings":{"receiver":"object:cup"}}
    return s


class BodyContactGeometry(unittest.TestCase):
    def conflicts(self,s,delivery=True):
        result=compile_scene(s,delivery=delivery)
        return result,[i for i in result["issues"] if i["code"]=="HARMONY_CONTACT_GEOMETRY_CONFLICT"]

    def test_grip_disjoint_boxes_block_readable_prompt_and_final_handoff(self):
        s=source()
        original=deepcopy(s)
        for delivery in (False,True):
            with self.subTest(delivery=delivery):
                result,issues=self.conflicts(s,delivery)
                self.assertFalse(result["ok"],result)
                self.assertEqual(1,len(issues))
                self.assertEqual("production.blocking.actors.a.contacts.0.target",issues[0]["path"])
                self.assertEqual(["endpoint"],issues[0]["source_anchors"])
                self.assertEqual(["receiver"],issues[0]["target_anchors"])
        rc,out=compile_handoff(s)
        self.assertEqual(rc,2,out)
        self.assertIsNone(out["prompt"])
        self.assertEqual(s,original)

    def test_review_and_method_recommendation_reject_same_invalid_geometry(self):
        from ds.frame_review import frame_review_plan, FrameReviewError
        from ds.adaptive_parameters import recommend_parameters
        s=source()
        with self.assertRaises(FrameReviewError) as caught:
            frame_review_plan(s)
        self.assertIn("HARMONY_CONTACT_GEOMETRY_CONFLICT",
                      [i["code"] for i in caught.exception.details["issues"]])
        report=recommend_parameters("ratio-golden-grid",{},scene=s)
        self.assertNotEqual("ready",report["status"])
        self.assertIn("HARMONY_CONTACT_GEOMETRY_CONFLICT",
                      [i["code"] for i in report["reasons"]])

    def test_legacy_hand_and_typed_body_endpoint_share_the_geometry_guard(self):
        for legacy,body,path in ((True,False,"production.blocking.actors.a.hands.left"),
                                 (False,True,"production.blocking.actors.a.contacts.0.target")):
            with self.subTest(legacy=legacy,body=body):
                s=source(legacy=legacy,body=body)
                result,issues=self.conflicts(s)
                self.assertFalse(result["ok"],result)
                self.assertEqual([path],[i["path"] for i in issues])
                # Bounding boxes may touch at an edge or overlap; this
                # does not prove actual fingers or force but must not fail.
                s["fields"]["layout"]["value"]["anchors"][1]["box"][0]=.2
                result,issues=self.conflicts(s)
                self.assertTrue(result["ok"],result)
                self.assertFalse(issues)

    def test_absent_or_unbound_endpoint_evidence_never_becomes_geometry(self):
        for variant in ("unbound_object","unknown_body_role","optional_box","reflection","missing"):
            with self.subTest(variant=variant):
                s=source()
                layout=s["fields"]["layout"]["value"]; a,b=layout["anchors"]
                if variant=="unbound_object":
                    layout.pop("controls")
                elif variant=="unknown_body_role":
                    a["role"]="动作焦点";a["label"]="左手" # label alone is not a typed part
                elif variant=="optional_box":
                    a["keep"]=False
                elif variant=="reflection":
                    a.pop("subject")
                    layout["controls"]["bindings"]["endpoint"]="reflection:subject:a"
                else:
                    layout["anchors"].pop(0)
                result,issues=self.conflicts(s)
                self.assertFalse(issues,result)

    def test_distinct_alternative_part_boxes_do_not_fabricate_disjointness(self):
        s=source()
        s["fields"]["layout"]["value"]["anchors"].append(
            anchor("another-hand","另一处明确左手框","左手",[.72,.3,.1,.1],"a")
        )
        result,issues=self.conflicts(s)
        self.assertFalse(issues,result)

    def test_attached_part_can_satisfy_parent_contact_but_detached_part_cannot(self):
        s=source()
        s["production"]["blocking"]["objects"]["lid"]={"kind":"prop","label":"杯盖","part_of":"object:cup"}
        layout=s["fields"]["layout"]["value"]
        layout["anchors"].append(anchor("lid","杯盖","物件",[.18,.3,.05,.1]))
        layout["controls"]["bindings"]["lid"]="object:lid"
        result,issues=self.conflicts(s)
        self.assertTrue(result["ok"],result)
        self.assertFalse(issues)
        record=s["production"]["blocking"]["actors"]["a"]
        record["action_stage"]={"action":"jar_open","phase":"separated","target":"object:cup","part":"object:lid"}
        record["contacts"].append(contact("right_hand","object:lid","grip"))
        result,issues=self.conflicts(s)
        self.assertFalse(result["ok"],result)
        self.assertEqual(["receiver"],issues[0]["target_anchors"])

if __name__=="__main__":
    unittest.main()
