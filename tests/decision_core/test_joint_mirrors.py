"""Authored carriers can select one of two equivalent, feasible design sides."""
import copy
import unittest

from ds.decision_engine import design, validate


def plan(brief):
    report = design(brief)
    p = report["options"][0]
    assert validate(p)["status"] == report["status"]
    return p


def route(method="thirds", x=.32):
    return {"aspect_ratio":"1:1","framing":"medium","techniques":[method,"leading-lines"],
            "relations":{"regions":[{"id":"P","role":"primary","shape_ratio":.18},
                                    {"id":"S","role":"support","anchor":[.03,.12]}],
                         "links":[{"kind":"leads-to","from":"S","to":"P","technique":"leading-lines",
                                   "points":[[.03,.12],[.19,.3],[x,.5]]}]}}


def light(normal=(1,0,.1)):
    return {"constraints":{"key_elevation_deg":20},"techniques":["side-light"],
            "relations":{"regions":[{"id":"P","role":"primary","surface":{"normal":list(normal)}}],
                         "lights":[{"id":"K","role":"key","effects":[
                             {"region":"P","kind":"diffuse","direct":True}]}]}}


class JointMirrors(unittest.TestCase):
    def test_either_thirds_golden_or_five_grid_side_can_receive_the_route(self):
        for method,l in (("thirds",1/3),("golden-ratio",(3-5**.5)/2),("five-grid",.4)):
            for x in (l,1-l):
                with self.subTest(method=method,target=x):
                    b=route(method,x+.01)
                    p=plan(b)
                    self.assertAlmostEqual(p["decisions"]["composition"]["anchor"][0],x)
                    self.assertEqual(p["validation"]["status"],"valid")
                    self.assertEqual(p["author_brief"],b)

    def test_route_does_not_override_author_or_borrow_unselected_links(self):
        for mode in ("owner","explicit-space","ambiguous","unselected","wrong-bound-link","unknown-width","outside-height"):
            with self.subTest(mode=mode):
                b=route()
                if mode=="owner":b["constraints"]={"anchor":[.7,.5]}
                if mode=="explicit-space":b["constraints"]={"negative_space":"left"}
                if mode=="ambiguous":
                    b["relations"]["links"].append({**b["relations"]["links"][0],"points":[[.03,.12],[.68,.5]]})
                if mode=="unselected":b["techniques"]=["thirds"]
                if mode=="wrong-bound-link":
                    b["relations"]["links"].append({**b["relations"]["links"][0],"points":[[.03,.12],[.68,.5]]})
                    b["techniques"][1]={"id":"leading-lines","scope":{"link":1}}
                if mode=="unknown-width":del b["relations"]["regions"][0]["shape_ratio"]
                if mode=="outside-height":b["relations"]["links"][0]["points"][-1][1]=.01
                p=plan(b)
                self.assertAlmostEqual(p["decisions"]["composition"]["anchor"][0],.7 if mode=="owner" else 2/3)

    def test_side_light_chooses_unique_front_facing_mirror_at_same_source(self):
        for sign in (-1,1):
            b=light((sign,0,.1));p=plan(b)
            self.assertEqual(p["decisions"]["lighting"]["key_azimuth_deg"],65*sign)
            self.assertEqual(p["relations"]["lights"][0]["azimuth_deg"],65*sign)
            self.assertGreater(p["relations"]["illumination"]["P"][0]["incidence_cosine"],0)
            self.assertEqual(p["author_brief"],b)

    def test_explicit_equal_mirror_is_not_a_style_deviation_in_frame_or_light_scope(self):
        for bound in (False,True):
            for angle in (-65,65,425,23):
                with self.subTest(bound=bound,angle=angle):
                    b=light((0,0,1))
                    b["constraints"]={}
                    if bound:b["techniques"]=[{"id":"side-light","scope":{"light":"K"}}]
                    b["relations"]["lights"][0].update(azimuth_deg=angle,elevation_deg=20)
                    p=plan(b);codes={i["code"] for i in p["validation"]["issues"]}
                    self.assertEqual(p["relations"]["lights"][0]["azimuth_deg"],angle)
                    self.assertEqual("TECHNIQUE_EXPRESSION_NOTE" in codes,angle==23)

    def test_scoped_light_uses_its_own_receivers_only(self):
        b=light()
        b["techniques"]=[{"id":"side-light","scope":{"light":"K"}}]
        b["relations"]["regions"].append({"id":"B","role":"support","surface":{"normal":[-1,0,.1]}})
        b["relations"]["lights"].append({"id":"F","role":"fill","effects":[{"region":"B","kind":"diffuse","direct":True}]})
        p=plan(b)
        self.assertEqual(p["relations"]["lights"][0]["azimuth_deg"],65)
        self.assertNotIn("azimuth_deg",p["relations"]["lights"][1])

    def test_missing_or_conflicting_evidence_never_flips_side(self):
        for case in ("no_elevation","no_normal","indirect","path","inert","rim","both_sides_feasible","opposing_receivers"):
            with self.subTest(case=case):
                b=light()
                src=b["relations"]["lights"][0];e=src["effects"][0]
                if case=="no_elevation":b["constraints"]={}
                if case=="no_normal":b["relations"]["regions"][0].pop("surface")
                if case=="indirect":e["direct"]=False
                if case=="path":e["direct"]=False;e["path"]=[{"region":"P","interaction":"reflection","factor":.5}]
                if case=="inert":src["strength"]=0
                if case=="rim":e["kind"]="rim"
                if case=="both_sides_feasible":b=light((0,0,1))
                if case=="opposing_receivers":
                    b["relations"]["regions"].append({"id":"B","role":"support","surface":{"normal":[-1,0,.1]}})
                    src["effects"].append(dict(copy.deepcopy(e),region="B"))
                p=plan(b)
                self.assertEqual(p["decisions"]["lighting"]["key_azimuth_deg"],-65)
    def test_geometry_never_escapes_parent_or_protected_child_to_hit_a_path(self):
        b=route(); b["constraints"]={"visible_height":.4}
        b["relations"]["regions"][0].update(parent="outer")
        b["relations"]["regions"].extend([
            {"id":"outer","role":"support","box":[.4,.15,.52,.7]},
            {"id":"child","role":"support","parent":"P","box":[.78,.51,.005,.01],"protected":True}])
        p=plan(b); comp=p["decisions"]["composition"]
        left,top,w,h=comp["primary_box"]
        self.assertLessEqual(left,.78); self.assertGreaterEqual(left+w,.785-1e-9)
        self.assertGreaterEqual(left,.4-1e-9); self.assertLessEqual(left+w,.92+1e-9)
        self.assertLessEqual(top,.51); self.assertGreaterEqual(top+h,.52-1e-9)
        self.assertNotIn("anchor_basis",comp)
        self.assertTrue(any(i["code"]=="PATH_ENDPOINT_NOTE" for i in p["validation"]["issues"]))

    def test_opposed_paths_and_unknown_target_do_not_change_with_link_order(self):
        b=route();rows=b["relations"]["links"]
        rows.append({**rows[0],"points":[[.03,.12],[.68,.5]]})
        for _ in range(2):
            self.assertAlmostEqual(plan(b)["decisions"]["composition"]["anchor"][0],2/3)
            rows.reverse()

    def test_explicit_untagged_curve_link_can_bind_a_grid_side(self):
        b=route();b["techniques"][1]={"id":"c-curve","scope":{"link":0}}
        row=b["relations"]["links"][0]
        row.pop("technique");row.update(shape="c-curve",points=[[.07,.8],[.02,.68],[.07,.55],[.32,.5]])
        p=plan(b)
        self.assertAlmostEqual(p["decisions"]["composition"]["anchor"][0],1/3)
        self.assertEqual(p["decisions"]["composition"]["anchor_basis"]["links"],[0])

    def test_elevation_is_three_dimensional_and_not_clamped_at_the_zenith(self):
        for elev,normal,expected in ((92,[-1,0,0],65),(92,[1,0,0],-65),(90,[-1,0,0],-65)):
            with self.subTest(elev=elev,normal=normal):
                b=light(normal);b["constraints"]["key_elevation_deg"]=elev
                p=plan(b)
                self.assertEqual(p["decisions"]["lighting"]["key_azimuth_deg"],expected)
                self.assertEqual(p["relations"]["lights"][0]["vector"],p["decisions"]["lighting"]["key_vector"])

    def test_295_degree_explicit_source_remains_untouched(self):
        b=light((0,0,1));b["constraints"]["key_azimuth_deg"]=295
        p=plan(b)
        self.assertEqual(p["decisions"]["lighting"]["key_azimuth_deg"],295)
        self.assertNotIn("TECHNIQUE_EXPRESSION_NOTE",{i["code"] for i in p["validation"]["issues"]})

    def test_label_does_not_prove_single_path_shape_or_select_a_side(self):
        for style in ("closed-loop","s-curve","c-curve","v-convergence"):
            with self.subTest(style=style):
                b=route()
                b["techniques"][1]=style
                b["relations"]["links"][0].update(technique=style,shape="straight",points=[[.03,.12],[.32,.5]])
                p=plan(b)
                self.assertAlmostEqual(p["decisions"]["composition"]["anchor"][0],2/3)
                self.assertNotIn("anchor_basis",p["decisions"]["composition"])

    def test_real_s_curve_can_resolve_mirror_when_target_is_unlocked(self):
        b=route()
        b["techniques"][1]="s-curve"
        b["relations"]["links"][0].update(technique="s-curve",shape="s-curve",points=[[.04,.24],[.3,.24],[.05,.40],[.32,.5]])
        p=plan(b)
        self.assertAlmostEqual(p["decisions"]["composition"]["anchor"][0],1/3)
        self.assertEqual(p["validation"]["status"],"valid")
