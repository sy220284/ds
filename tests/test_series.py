import copy
import json
import unittest

from ds.series import audit_series


def field(value, status="specified"):
    return {"value": value, "status": status}


def layout(ax=.18, *, width=.22, swap=False):
    return {"anchors": [
        {"id":"a-body","label":"人物甲","role":"主体","subject":"b" if swap else "a",
         "box":[ax,.25,width,.60],"layer":"midground"},
        {"id":"b-body","label":"人物乙","role":"主体","subject":"a" if swap else "b",
         "box":[.62,.27,.19,.63],"layer":"midground"},
    ]}


def portrait(with_layout=True):
    fields = {
        "framing":field({"shot":"双人中景","visible":["双手","两人的脸"]}),
        "composition":field({"arrangement":"并列"}),
        "camera.angle":field({"vertical":"平视","horizontal":"正面"}),
        "subjects.a.pose":field({"stance":"站立","action":"抬手"}),
        "subjects.b.pose":field({"stance":"站立","action":"托住物件"}),
        "scene":field("有风的旧桥"),
        "style":field("自然纪实"),
    }
    if with_layout:
        fields["layout"] = field(layout())
    return {"schema_version":1,"profile":"portrait","goal":"双人合影","fields":fields}


def change(scene, path, value, status="specified"):
    result = copy.deepcopy(scene)
    result["fields"][path] = field(value,status)
    return result


def pair(report, left, right):
    return next(entry for entry in report["pairs"] if (entry["left"],entry["right"]) == (left,right))


class SeriesTests(unittest.TestCase):
    def test_ten_frames_different_styles_cannot_hide_series_repeats(self):
        base = portrait()
        decorative = change(change(base,"scene","室内候车区"),"style","水彩画，背景花纹丰富")
        slightly_shifted = change(base,"layout",layout(.205))
        noticeably_shifted = change(base,"layout",layout(.31))
        changed_shot = change(base,"framing",{"shot":"全景","visible":["从头到脚"]})
        changed_pose = change(base,"subjects.a.pose",{"stance":"站立","action":"放下手"})
        different_arrangement = change(base,"composition",{"arrangement":"对角线"})
        partial = {"fields":{"framing":base["fields"]["framing"]}}
        no_boxes = portrait(False)
        swapped_owners = change(base,"layout",layout(swap=True))
        frames=[base,decorative,slightly_shifted,noticeably_shifted,changed_shot,changed_pose,
                different_arrangement,partial,no_boxes,swapped_owners]

        report = audit_series(frames)
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["scenes"]),10)
        self.assertEqual(report["summary"]["total_pairs"],45)
        self.assertEqual(sum(report["summary"][k] for k in ("exact","near","distinct","not_comparable")),45)
        expected={1:"exact",2:"near",3:"distinct",4:"distinct",5:"near",6:"distinct",7:"not_comparable",8:"exact",9:"distinct"}
        self.assertEqual({i:pair(report,0,i)["kind"] for i in range(1,10)},expected)
        matched=pair(report,0,1)
        self.assertEqual(matched["confidence"],"structured")
        self.assertTrue(matched["suggested_axes"])
        self.assertNotIn("style",matched["compared_dimensions"])
        self.assertNotIn("scene",matched["compared_dimensions"])
        self.assertIn("pose",pair(report,0,5)["changed_dimensions"])
        self.assertIn("layout",pair(report,0,2)["changed_dimensions"])
        self.assertIn("layout",pair(report,0,3)["changed_dimensions"])
        self.assertEqual(pair(report,0,3)["evidence"][-1]["method"],"normalized_geometry")
        self.assertEqual(frames[0],portrait())
        json.dumps(report, allow_nan=False)

    def test_partial_unknown_does_not_turn_similarity_into_repetition(self):
        a = {"fields":{"framing":field("中景"),"camera.angle":field("平视"),"composition":field(None,"unknown")}}
        b = copy.deepcopy(a)
        b["fields"]["subjects.a.pose"]=field("坐姿")
        result = pair(audit_series([a,b]),0,1)
        self.assertEqual(result["kind"],"not_comparable")
        self.assertEqual(set(result["compared_dimensions"]),{"shot","angle"})
        self.assertEqual(result["suggested_axes"],[])

    def test_exact_text_is_reported_as_heuristic_not_semantic(self):
        a = {"fields":{"framing":field("中 景。"),"camera.angle":field("ＦＲＯＮＴ！"),
                       "composition":field("双人， 并列"),"character.pose":field("站立")}}
        b = {"fields":{"framing":field("中景"),"camera.angle":field("front"),"composition":field("双人并列"),
                       "subjects.main.pose":field("站立")}}
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual((result["kind"],result["confidence"]),("exact","textual_heuristic"))
        self.assertTrue(all(x["method"]=="normalized_text" for x in result["evidence"]))

    def test_structured_shot_and_arrangement_ignore_non_geometric_adjectives(self):
        base = portrait()
        b = change(change(base,"framing",{"shot":"双人中景","description":"云雾缭绕"}),
                   "composition",{"arrangement":"并列","description":"夜雾与水汽弥漫"})
        c = change(base,"framing",{"shot":"双人中景","visible":["只留手"]})
        self.assertEqual(pair(audit_series([base,b]),0,1)["kind"],"exact")
        self.assertEqual(pair(audit_series([base,c]),0,1)["kind"],"distinct")

    def test_material_geometry_trumps_repeat_of_text_or_lack_of_other_dimensions(self):
        a={"fields":{"layout":field(layout())}}
        b={"fields":{"layout":field(layout(width=.35))}}
        p=pair(audit_series([a,b]),0,1)
        self.assertEqual(p["kind"],"distinct")
        self.assertEqual(p["compared_dimensions"],["layout"])
        self.assertTrue(any(item.get("size_delta",0)>.1 for item in p["evidence"][0]["anchors"]))
        self.assertEqual(pair(audit_series([a,a]),0,1)["kind"],"not_comparable")

    def test_wrong_or_unmatched_geometry_is_not_evidence_of_repeat(self):
        a=portrait()
        b=change(a,"layout",{"anchors":[{"id":"random","role":"edge","label":"布景", "box":[.1,.1,.2,.2]}]})
        c=change(a,"layout",{"anchors":[{"id":"a-body","role":"主体","label":"人", "box":[.8,.2,.4,.5]}]})
        for changed in (b,c):
            result=pair(audit_series([a,changed]),0,1)
            self.assertEqual(result["kind"],"not_comparable")
            self.assertNotIn("layout",result["compared_dimensions"])

    def test_new_background_anchor_and_reserved_area_do_not_mask_repeat(self):
        a=portrait()
        b=copy.deepcopy(a)
        data=b["fields"]["layout"]["value"]
        data["anchors"].append({"id":"mountain","role":"decor","label":"远山","box":[.22,.07,.36,.09],"layer":"background"})
        data["reserved"]=[{"id":"copy","label":"留字区","box":[.1,0,.7,.08]}]
        self.assertEqual(pair(audit_series([a,b]),0,1)["kind"],"exact")

    def test_changed_pose_subject_cannot_be_declared_unchanged_by_missing_subject(self):
        a=portrait()
        b=copy.deepcopy(a)
        b["fields"]["subjects.b.pose"]=field(None,"unknown")
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual(result["kind"],"not_comparable")
        pose=next(e for e in result["evidence"] if e["dimension"]=="pose")
        self.assertFalse(pose["complete"])

    def test_focal_length_difference_is_explicit_but_not_composition_proof(self):
        a=change(portrait(),"camera.lens_mm",35)
        b=change(a,"camera.lens_mm",70)
        report=audit_series([a,b])
        result=pair(report,0,1)
        self.assertEqual(result["kind"],"exact")
        self.assertEqual(result["optics"],{"left_lens_mm":35,"right_lens_mm":70,"changed":True})
        self.assertEqual(report["scenes"][1]["lens_mm"],70)
        self.assertNotIn("camera.lens_mm",result["compared_dimensions"])

    def test_invalid_batch_reports_input_error_without_throwing(self):
        for invalid in ({}, [None], []):
            with self.subTest(data=invalid):
                result=audit_series(invalid)
                self.assertFalse(result["ok"])
                self.assertEqual(result["pairs"],[])

    def test_attention_first_focus_changes_even_with_identical_boxes(self):
        a=portrait()
        a["fields"]["layout"]["value"]["attention"]=["a-body","b-body"]
        b=copy.deepcopy(a)
        b["fields"]["layout"]["value"]["attention"].reverse()
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual((result["kind"],result["confidence"]),("distinct","structured"))
        focus=result["evidence"][-1]["attention"]
        self.assertTrue(focus["first_focus_changed"])
        self.assertEqual((focus["left"],focus["right"]),(["a-body","b-body"],["b-body","a-body"]))
        self.assertTrue(all(e["result"]=="same" for e in result["evidence"][-1]["anchors"]))

    def test_attention_id_rename_uses_anchor_binding_and_missing_order_is_not_multiple_choice(self):
        a=portrait()
        a["fields"]["layout"]["value"]["attention"]=["a-body","b-body"]
        b=copy.deepcopy(a)
        layout=b["fields"]["layout"]["value"]
        layout["anchors"][0]["id"]="renamed"
        layout["attention"][0]="renamed"
        self.assertEqual(pair(audit_series([a,b]),0,1)["kind"],"exact")
        del layout["attention"]
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual(result["kind"],"not_comparable")
        self.assertEqual(result["evidence"][-1]["attention"]["result"],"incomplete")

    def test_tail_reorder_and_relation_edits_are_not_sole_proof_of_new_composition(self):
        a=portrait()
        data=a["fields"]["layout"]["value"]
        data["anchors"].append({"id":"back-lamp","role":"照明线索","label":"尾灯","layer":"background",
                                "keep":False,"box":[.85,.05,.1,.1]})
        data["attention"]=["a-body","b-body","back-lamp"]
        data["relations"]=[{"kind":"left_of","a":"a-body","b":"b-body"}]
        b=copy.deepcopy(a)
        b_data=b["fields"]["layout"]["value"]
        b_data["attention"]=["a-body","back-lamp","b-body"]
        b_data["relations"]=[{"kind":"no_overlap","a":"a-body","b":"b-body"}]
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual(result["kind"],"near")
        evidence=result["evidence"][-1]
        self.assertFalse(evidence["attention"]["first_focus_changed"])
        self.assertEqual(evidence["relations"]["result"],"near")
        self.assertIn("back-lamp",{entry["left_id"] for entry in evidence["anchors"]})
        b_data["anchors"][-1]["box"]=[.68,.05,.1,.1]
        self.assertEqual(pair(audit_series([a,b]),0,1)["kind"],"distinct")

    def test_geometry_uses_authoring_tolerance_and_relation_semantics(self):
        a=portrait()
        ad=a["fields"]["layout"]["value"]
        ad["anchors"][0]["box"][0]=-1e-11
        ad["relations"]=[{"kind":"no_overlap","a":"a-body","b":"b-body"}]
        b=copy.deepcopy(a)
        bd=b["fields"]["layout"]["value"]
        bd["relations"]=[{"kind":"no_overlap","a":"b-body","b":"a-body","tolerance":0.01}]
        result=pair(audit_series([a,b]),0,1)
        self.assertEqual(result["kind"],"exact")
        self.assertEqual(result["evidence"][-1]["relations"]["result"],"same")
        bd["relations"]=[{"kind":"occludes","a":"a-body","b":"b-body"}]
        self.assertEqual(pair(audit_series([a,b]),0,1)["kind"],"not_comparable")
