"""Explicit art direction checks; never delegate prose interpretation to a model."""
import copy
import json
import unittest

try:
    from ds import coherence
except ImportError:
    coherence = None

from ds.methods import render_method


def f(value, status="specified", **metadata):
    return {"value": value, "status": status, **metadata}


class CoherenceTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(coherence, "coherence policy not implemented")

    def test_clear_global_monochrome_against_full_frame_high_saturation(self):
        fields = {"style": f("纯黑白摄影"), "palette": f("全画面高饱和多彩配色")}
        result = coherence.validate_coherence(fields)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["severity"], "error")
        self.assertEqual(result[0]["code"], "COHERENCE_COLOR_CONFLICT")
        self.assertEqual({result[0]["path"], *result[0]["related_paths"]}, {"style", "palette"})
        self.assertEqual(result, coherence.validate_coherence(dict(reversed(list(fields.items())))))
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode()

    def test_explicit_structured_whole_frame_color_modes_can_conflict(self):
        fields = {
            "style": f({"color_mode": "black_and_white", "scope": "whole_frame"}),
            "palette": f({"color_mode": "full_color", "scope": "whole_frame"}),
        }
        self.assertEqual(coherence.validate_coherence(fields)[0]["code"], "COHERENCE_COLOR_CONFLICT")
        fields["palette"]["value"]["scope"] = "sleeve_only"
        self.assertEqual(coherence.validate_coherence(fields), [])

    def test_color_detector_preserves_hybrid_accents_and_combined_illumination(self):
        for fields in (
            {"style": f("黑白基底，仅领口留一点珊瑚红"), "palette": f("局部珊瑚红点色")},
            {"style": f("自然纪实摄影，水彩般晕染"), "light": f("自然侧光和人工扩散补光混用")},
            {"palette": f("冷青灰铺底，暖琥珀作点色"), "light": f("窗外偏冷，桌灯偏暖")},
            {"style": f("近中性用色"), "palette": f("全画面高饱和多彩配色", "unknown")},
            {"style": f("纯黑白摄影"), "palette": f("招牌写“花园；全画面高饱和多彩配色；欢迎”")},
            {"style": f("不要纯黑白摄影"), "palette": f("全画面高饱和多彩配色")},
            {"style": f("纯黑白摄影？"), "palette": f("全画面高饱和多彩配色")},
            {"style": f("黑白条纹的围巾"), "palette": f("全画面高饱和多彩配色")},
        ):
            with self.subTest(fields=fields):
                self.assertEqual(coherence.validate_coherence(fields), [])

    def test_builtin_method_provenance_and_instruction_detect_composition_conflict(self):
        gray = render_method("atl-06-b5a77a947e00")
        colored = render_method("atl-06-c3ca280ef77e")
        for record, other, opposite in [
            (gray, "style", "全图高饱和配色"),
            (colored, "style", "纯灰阶画面"),
        ]:
            with self.subTest(method=record["id"]):
                bind = f(record["instruction"], source=f"method:{record['id']}")
                issues = coherence.validate_coherence({"palette":bind, other:f(opposite)})
                self.assertEqual(issues[0]["code"], "COHERENCE_COLOR_CONFLICT")
                self.assertIn(record["id"], issues[0]["message"])
        stale = {"style":f("纯灰阶画面"),
                 "palette":f("只做局部暖灰奶油质感", source=f"method:{colored['id']}")}
        self.assertEqual(coherence.validate_coherence(stale), [])

    def test_genuinely_appended_opposite_palette_recipes_fail(self):
        gray = render_method("atl-06-b5a77a947e00")
        colored = render_method("atl-06-c3ca280ef77e")
        fields = {"palette":f(
            gray["instruction"] + "；" + colored["instruction"],
            source=f"method:{gray['id']} + method:{colored['id']}",
        )}
        report = coherence.validate_coherence(fields)
        self.assertEqual(report[0]["path"], "palette")
        self.assertEqual(report[0]["code"], "COHERENCE_COLOR_CONFLICT")

    def test_same_exact_object_and_frame_zone_cannot_be_both_required_and_forbidden(self):
        fields = {
            "composition": f("桌沿导向前景；「信封」必须在画面左侧；双手均可见。"),
            "negative": f("信封不得出现在画面左侧。"),
        }
        report = coherence.validate_coherence(fields)
        self.assertEqual(report[0]["code"], "COHERENCE_ZONE_CONFLICT")
        self.assertEqual(report[0]["path"], "negative")
        self.assertIn("composition", report[0]["related_paths"])
        self.assertIn("信封", report[0]["message"])
        self.assertIn("左侧", report[0]["message"])

    def test_zone_checks_do_not_guess_other_objects_sides_or_preferences(self):
        positive = f("信封必须在画面左侧。")
        for updates in (
            {"negative":f("纸镇不得出现在画面左侧。")},
            {"negative":f("信封不得出现在画面右侧。")},
            {"negative":f("信封不得出现在画面左侧和花盆旁。")},
            {"negative":f("尽量不要让信封出现在画面左侧。")},
            {"negative":f("信封不得出现在画面左侧的前景。")},
            {"negative":f("信封不得出现在画面左侧？")},
            {"negative":f("招牌上写“须知；信封不得出现在画面左侧；谢谢”")},
        ):
            with self.subTest(updates=updates):
                self.assertEqual(coherence.validate_coherence({"composition":positive,**updates}), [])

    def test_exclusive_full_frame_medium_conflicts_across_style_and_post(self):
        cases = (
            (f("全画面仅采用实拍摄影"), f("整幅画面只用手绘插画")),
            (f({"render_medium":"photography", "scope":"whole_frame"}),
             f({"render_medium":"3d", "scope":"whole_frame"})),
        )
        for style, post in cases:
            with self.subTest(style=style, post=post):
                report = coherence.validate_coherence({"style":style, "post":post})
                self.assertEqual(len(report), 1)
                self.assertEqual(report[0]["code"], "COHERENCE_MEDIUM_CONFLICT")
                self.assertEqual({report[0]["path"], *report[0]["related_paths"]}, {"style", "post"})

    def test_cinematic_illustration_and_explicit_mixed_medium_are_compatible(self):
        cases = (
            {"style": f("纯手绘插画"), "aesthetics":f("电影感布光和镜头层次")},
            {"style": f("实拍底图加局部手绘笔触"), "post":f("真人照片和插画混合合成")},
            {"style": f({"render_medium":"photography", "scope":"whole_frame"}),
             "post": f({"render_medium":"illustration", "scope":"background_only"})},
            {"style": f("全画面仅实拍摄影？"), "post":f("纯手绘插画")},
        )
        for fields in cases:
            with self.subTest(fields=fields):
                self.assertEqual(coherence.validate_coherence(fields), [])

    def test_fixed_bible_exactly_checks_active_values_without_mutation(self):
        fields = {"style": f("清净自然纪实"), "light": f({"direction":"窗左", "description":"保留色层"}),
                  "palette":f(["青灰","暖杏"], source="old-method")}
        policy = {"fixed": {"palette":["青灰","暖杏"], "style":"清净自然纪实",
                            "light":{"description":"保留色层", "direction":"窗左"}}}
        expected_fields, expected_policy = copy.deepcopy(fields), copy.deepcopy(policy)
        self.assertEqual(coherence.validate_coherence(fields, policy), [])
        self.assertEqual(fields, expected_fields)
        self.assertEqual(policy, expected_policy)
        campos = copy.deepcopy(fields)
        campos["palette"]["value"].reverse()
        self.assertEqual(coherence.validate_coherence(campos, policy)[0]["code"], "COHERENCE_FIXED_MISMATCH")

    def test_fixed_path_may_not_disappear_be_inactive_or_sneak_in_boolean_for_1(self):
        fields = {
            "style": f("照片", "unknown"),
            "camera.lens_mm": f(True),
        }
        policy = {"fixed": {"style":"照片", "palette":["暖杏"], "camera.lens_mm":1}}
        issues = coherence.validate_coherence(fields, policy)
        by_path = {issue["path"]:issue["code"] for issue in issues}
        self.assertEqual(by_path, {
            "coherence.fixed.style":"COHERENCE_FIXED_UNRESOLVED",
            "coherence.fixed.palette":"COHERENCE_FIXED_UNRESOLVED",
            "coherence.fixed.camera.lens_mm":"COHERENCE_FIXED_MISMATCH",
        })

    def test_invalid_and_non_json_policy_values_do_not_crash_validator(self):
        cyclic = []
        cyclic.append(cyclic)
        for policy in ([], {"tone": "warm"}, {"fixed": "style"}, {"fixed": {"style": cyclic}},
                       {"fixed": {"style": float("inf")}}, {"fixed": {5: "style"}}, {"fixed": {"style.": "X"}}):
            with self.subTest(policy=repr(policy)):
                issues = coherence.validate_coherence({"style":f("纪实")}, policy)
                self.assertTrue(issues)
                self.assertTrue(all(i["severity"] == "error" for i in issues))
                json.dumps(issues, ensure_ascii=False, allow_nan=False).encode()


if __name__ == "__main__":
    unittest.main()
