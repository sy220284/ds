"""Visible single-frame physiology is authored, optional and not inferred."""
from copy import deepcopy
import importlib.util
import unittest

if importlib.util.find_spec("ds.physiology"):
    from ds.physiology import format_physiology, physiology_schema, physiology_value_problem
else:
    format_physiology = physiology_schema = physiology_value_problem = None

CHANNELS = ("flushing", "sweat", "breathing", "swallow", "eye_redness", "tear_film", "pupil", "tremor",
            "goosebumps", "pallor", "under_eye")


def channel(region="额角", cue="有一颗小汗珠", strength="subtle"):
    return {"region":region,"cue":cue,"strength":strength}


class PhysiologyContract(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(physiology_value_problem, "physiology contract is missing")

    def test_schema_describes_exact_channels_strengths_and_no_default(self):
        schema=physiology_schema()
        self.assertEqual(tuple(schema["channels"]),CHANNELS)
        self.assertEqual(schema["strengths"],["subtle","moderate","strong"])
        self.assertEqual(schema["field"],"subjects.<id>.physiology")
        self.assertEqual(schema["alias"],"character.physiology")
        self.assertTrue(schema["optional"])
        self.assertIsNone(schema["defaults"])
        self.assertEqual(schema["scope"],"visible_single_frame")
        schema["channels"].clear()
        schema["strengths"].append("other")
        self.assertEqual(tuple(physiology_schema()["channels"]),CHANNELS)
        self.assertEqual(len(physiology_schema()["strengths"]),3)

    def test_each_channel_is_valid_by_itself_without_supplying_others(self):
        for name in CHANNELS:
            with self.subTest(channel=name):
                authored={"channels":{name:channel("指定部位","作者原句：局部轮廓微微变化")}}
                self.assertIsNone(physiology_value_problem(authored))
                rendered=format_physiology(authored)
                self.assertIn("指定部位",rendered)
                self.assertIn("作者原句：局部轮廓微微变化",rendered)
                self.assertIn(physiology_schema()["channels"][name],rendered)
                self.assertNotIn("；",rendered)
                self.assertNotIn("subtle",rendered)

    def test_frame_visible_prose_is_preserved_and_not_interpreted(self):
        prose="吸气瞬间上胸轻抬，颈侧轮廓微变；汗珠只在额角。"
        self.assertIsNone(physiology_value_problem(prose))
        self.assertEqual(format_physiology(prose),prose)

    def test_strength_is_per_channel_and_order_is_independent_of_object_keys(self):
        rows={"tremor":channel("手指","指尖出现细小抖动","strong"),
              "sweat":channel("额角","汗珠沿发际线停住","subtle"),
              "breathing":channel("胸口","胸廓略有抬起","moderate")}
        specs={"channels":rows}
        old=deepcopy(specs)
        lines=format_physiology(specs).split("；")
        self.assertEqual(specs,old)
        self.assertEqual(format_physiology({"channels":dict(reversed(list(rows.items())))}),"；".join(lines))
        self.assertEqual(len(lines),3)
        for line,name in zip(lines,("sweat","breathing","tremor")):
            with self.subTest(channel=name):
                self.assertIn(rows[name]["cue"],line)
                self.assertIn(physiology_schema()["strength_labels"][rows[name]["strength"]],line)
                self.assertNotIn("焦虑",line)
                self.assertNotIn("诊断",line)

    def test_empty_unknown_hybrid_and_wrong_types_are_rejected_without_projection(self):
        valid={"channels":{"sweat":channel()}}
        invalid=(None,True,7,[],{},"", " \t\n", "\ud800", {"channels":[]},{"channels":{}},
                 {"channels":{"unknown":channel()}}, {"channels":{"sweat":"额角有汗"}},
                 {"channels":{"sweat":{"region":"额角","cue":"汗珠"}}},
                 {"channels":{"sweat":{"region":"额角","cue":"汗珠","strength":2}}},
                 {"channels":{"sweat":channel(strength="subtle ")}},
                 {"channels":{"sweat":channel(region=" ")}},
                 {"channels":{"sweat":channel(cue="\ud800")}},
                 {"channels":{"sweat":channel(cue=[])}} ,
                 {"channels":{"sweat":{**channel(),"age":20}}},
                 {**valid,"strength":"strong"}, {**valid,"description":"额角有汗"},
                 {"channels":{"sweat":channel(),"breathing":channel(strength=False)}})
        for authored in invalid:
            with self.subTest(value=authored):
                self.assertTrue(physiology_value_problem(authored))
                self.assertEqual(format_physiology(authored),"")

    def test_multiple_invalid_channels_report_the_first_canonical_path(self):
        observations={"pallor":channel(strength="severe"),"flushing":channel(cue="")}
        for rows in (observations,dict(reversed(list(observations.items())))):
            self.assertIn("channels.flushing.cue",physiology_value_problem({"channels":rows}))
