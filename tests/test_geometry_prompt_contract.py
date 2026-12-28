"""The projected photo scale range has the same predeclared review policy."""
from copy import deepcopy
import unittest

from ds.create import create_portraits
from ds.compiler import compile_scene
from ds.compact_prompt import compact_prompt, layered_prompt
from ds.frame_review import frame_review_plan

RAIN="雨夜便利店门口，女生撑透明伞回头，霓虹反光，竖幅9:16"

def create(text,**kwargs):
    return create_portraits(text,**kwargs)["options"][0]

def line(row):
    return next(t for t in row["prompt"].splitlines() if "布局与保护：" in t)

def compact(scene):
    checked=compile_scene(scene,delivery=True)
    assert checked["ok"],checked
    return compact_prompt(checked)

class GeometryPromptContractTests(unittest.TestCase):
    def test_rain_range_and_joint_object_condition(self):
        row=create(RAIN)
        self.assertIn("完整人物轮廓占据画面大部分高度",line(row))
        self.assertIn("从头到脚入画",line(row))
        self.assertNotRegex(line(row),r"画高\s*\d+%")
        self.assertIn("持物手",line(row))
        self.assertIn("整把伞",line(row))
        self.assertEqual(row["prompt"].count("整把伞"),1)
        self.assertEqual(row["prompt"].count("伞面上方"),1)
        self.assertIn("重取景",line(row))
        self.assertIsNone(row["policy"]["joint_geometry"]["group_box"])
        self.assertEqual(row["policy"]["joint_geometry"]["status"],"conditional")
        self.assertNotIn("归一化",line(row))
        self.assertNotIn("conditional",line(row))
        self.assertIn("上方留边多于下方",line(row))
        metrics=row["policy"]["review_measurements"]["anchors"]["figure"]
        target=row["policy"]["planned_geometry"]["box"][3]
        self.assertAlmostEqual(target-metrics["height_fraction"],.74)
        self.assertAlmostEqual(target+metrics["height_fraction"],.78)

    def test_explicit_scale_not_replaced_with_soft_range(self):
        row=create(RAIN+"，人物占画高84%")
        self.assertEqual(row["prompt"].count("84%"),1)
        self.assertNotRegex(line(row),r"\d%–\d+%")
        self.assertIn("整把伞",line(row))
        self.assertIn("指定占高",line(row))

    def test_generated_joint_dedup_does_not_strip_author_framing(self):
        scene=create(RAIN)["scene"]
        authored=scene["fields"]["framing"]["value"]
        scene["fields"]["framing"]["source"]="user"
        prompt=compact(scene)["prompt"]
        self.assertIn(authored,prompt)

    def test_landmark_separate_ranges_and_remote_priority(self):
        row=create("女生站在海边灯塔旁的观景台，日落逆光，横幅16:9，远景")
        text=line(row)
        self.assertIn("人物全身：画面偏右，完整人物偏小",text)
        self.assertIn("从头到脚入画",text)
        self.assertIn("灯塔：轮廓中心靠左侧三分线",text)
        self.assertIn("地标完整轮廓中等尺度，保持可辨",text)
        self.assertIn("人物全身和灯塔轮廓不重叠",text)
        self.assertNotRegex(text,r"画高\s*\d+%")
        self.assertIn("不为脸部细节拉近",text)
        config=row["policy"]["review_measurements"]
        anchors={a["id"]:a for a in row["scene"]["fields"]["layout"]["value"]["anchors"]}
        for anchor_id,expected in (("figure",(.36,.40)),("landmark",(.44,.52))):
            h=anchors[anchor_id]["box"][3]
            tol=config["anchors"][anchor_id]["height_fraction"]
            self.assertAlmostEqual(h-tol,expected[0])
            self.assertAlmostEqual(h+tol,expected[1])
        self.assertEqual(anchors["figure"]["layer"],"midground")
        self.assertEqual(anchors["landmark"]["layer"],"background")
        plan=frame_review_plan(row["scene"],measurements=config)
        for r in plan["requirements"]:
            if r["kind"]=="anchor_measurement":
                self.assertEqual(config["anchors"][r["expected"]["anchor"]][r["expected"]["metric"]],r["expected"]["tolerance"])

    def test_meaningful_height_and_vertical_changes_are_model_visible(self):
        row=create("女生在天台，全身")
        s=deepcopy(row["scene"])
        a=s["fields"]["layout"]["value"]["anchors"][0]
        a["box"]=[.3,.10,.37,.55]
        upper=line(compact(s))
        a["box"]=[.3,.34,.37,.55]
        lower=line(compact(s))
        self.assertIn("53%–57%",upper)
        self.assertIn("上方留边少于下方",upper)
        self.assertIn("上方留边多于下方",lower)
        self.assertNotEqual(upper,lower)
        a["box"]=[.3,.35,.37,.38]
        self.assertIn("36%–40%",line(compact(s)))

    def test_face_and_half_ranges_are_visible_crop_not_full_figure(self):
        face=create("女生在窗边，面部特写，合上双眼，4:5")
        self.assertIn("面部轮廓中等至较大尺度（从发际线到下颌，不含头部外侧发丝）",line(face))
        self.assertIn("紧取面部特写，肩部至多在下边缘少量入画",line(face))
        self.assertNotIn("从头到脚",line(face))
        self.assertNotRegex(line(face),r"画高\s*\d+%")
        half=create("一位女生，场景：雨后街角，半身，4:5")
        self.assertIn("半身可见轮廓占据画面大部分高度，保留头顶与上半身",line(half))
        self.assertNotRegex(line(half),r"画高\s*\d+%")
        for row,role,expected in ((face,"面部",(.57,.67)),(half,"人物上半身",(.77,.83))):
            anchor=row["scene"]["fields"]["layout"]["value"]["anchors"][0]
            self.assertEqual(anchor["role"],role)
            self.assertEqual(anchor["box"],row["policy"]["planned_geometry"]["box"])
            tol=row["policy"]["review_measurements"]["anchors"]["figure"]["height_fraction"]
            self.assertAlmostEqual(anchor["box"][3]-tol,expected[0])
            self.assertAlmostEqual(anchor["box"][3]+tol,expected[1])
            if role=="人物上半身":
                # Align the chosen .80 torso size to the actual lower
                # canvas edge; translation must not inflate its height.
                self.assertAlmostEqual(anchor["box"][3],.80)
                self.assertAlmostEqual(anchor["box"][1]+anchor["box"][3],1.)
                self.assertAlmostEqual(anchor["box"][2]*(4/5)/anchor["box"][3],.64)
        self.assertNotIn("从头到脚",line(half))
        self.assertIn("figure",half["policy"]["review_measurements"]["anchors"])
        # The default 9:16 is narrower: the protected central upper-body
        # outline must fit horizontally instead of insisting on the 4:5 height.
        narrow=create("一位女生，场景：雨后街角，半身")
        anchor=narrow["scene"]["fields"]["layout"]["value"]["anchors"][0]
        self.assertEqual(narrow["scene"]["fields"]["aspect_ratio"]["value"],"9:16")
        self.assertEqual(anchor["role"],"人物上半身")
        self.assertEqual(anchor["box"],narrow["policy"]["planned_geometry"]["box"])
        self.assertAlmostEqual(anchor["box"][2],.88)
        self.assertAlmostEqual(anchor["box"][3],.7734375)
        self.assertAlmostEqual(anchor["box"][1]+anchor["box"][3],1.)
        self.assertAlmostEqual(narrow["policy"]["review_measurements"]["anchors"]["figure"]["height_fraction"],.03)
        self.assertNotIn("从头到脚",line(narrow))


    def test_explicit_face_range_not_overwritten(self):
        row=create("女生在窗边，面部特写，面部占画高55–60%")
        self.assertIn("55–60%",row["prompt"])
        self.assertNotRegex(line(row),r"\d%–\d+%")

    def test_full_figure_default_measures_match_candidate_including_pose_width(self):
        for text in ("女生在天台，全身","女生在天台，侧躺，横幅16:9"):
            row=create(text)
            m=row["policy"]["review_measurements"]["anchors"]["figure"]
            check=frame_review_plan(row["scene"],measurements="figures")
            self.assertEqual(m,{r["expected"]["metric"]:r["expected"]["tolerance"] for r in check["requirements"] if r["kind"]=="anchor_measurement"})
            if "侧躺" in text:
                self.assertNotIn("保持当前远景",line(row))

    def test_display_band_never_extends_declared_numeric_target(self):
        from ds.planned_visual_geometry import numeric_height_band
        anchor={"box":[.1,.1,.3,.6379]}
        band=numeric_height_band(anchor,{"height_fraction":.02})
        lo,hi=(float(piece.rstrip("%"))/100 for piece in band.split("–"))
        self.assertGreaterEqual(lo,.6179)
        self.assertLessEqual(hi,.6579)

    def test_nonphoto_and_locked_layout_remain_legacy(self):
        row=create("女生在海边，全身",direction="eastern-ink-space")
        self.assertNotRegex(line(row),r"\d%–\d+%")
        scene=create("女生在天台，全身")["scene"]
        scene["fields"]["layout"]["locked"]=True
        self.assertIn("身体中线距左边",line(compact(scene)))
        self.assertNotRegex(line(compact(scene)),r"\d%–\d+%")
        legacy=layered_prompt(compile_scene(scene,delivery=True))
        self.assertNotRegex(legacy["prompt"],r"\d%–\d+%")

if __name__=="__main__":unittest.main()
