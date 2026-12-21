"""Generic camera-facing look specifications, without source images."""
import copy
import json
import unittest

try:
    from ds import look_contract
except ImportError:
    look_contract = None


def scene():
    return {
        "schema_version":1, "goal":"递伞", "profile":"portrait",
        "fields":{
            "subjects.ning.appearance":{"status":"specified","value":"成熟虚构人物"},
            "light":{"status":"specified","value":"自然窗光加人工补光"},
        },
        "production":{
            "look":{
                "environment":{"time":"傍晚","weather":"雨刚停","wind":{
                    "state":"present","direction":"left_to_right","strength":"light",
                }},
                "palette":{
                    "apricot":{"color":"暖杏","role":"accent","region":"袖口"},
                    "slate":{"color":"青灰蓝","role":"dominant"},
                },
                "subjects":{
                    "ning":{
                        "garments":[{
                            "id":"coat","region":"上身","cut":"短立领、窄袖","material":"棉斜纹",
                            "pattern":"细竖纹","colors":{"衣身":"slate","袖口":"apricot"},
                            "wind_response":"下摆往画面右侧轻离身体",
                            "motion":"抬臂使肘弯形成压缩褶",
                        }],
                        "hair_wind_response":"鬓角发丝向右飘",
                        "hair_motion":"转头时发尾略滞后",
                    },
                },
            },
        },
    }


class LookContractTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(look_contract, "typed look module not yet implemented")

    def report(self, datum):
        return look_contract.validate_look(datum)

    def test_shared_wind_color_regions_and_garment_notes_render_apart(self):
        datum = scene()
        original = copy.deepcopy(datum)
        self.assertEqual(self.report(datum), [])
        lines = look_contract.describe_look(datum)
        self.assertTrue(all(type(line) is str for line in lines))
        joined = "；".join(lines)
        self.assertEqual(joined.count("由画面左向右"), 1)
        for text in (
            "傍晚", "雨刚停", "微风", "青灰蓝", "主色", "暖杏", "点色", "主体 ning",
            "上身", "短立领、窄袖", "棉斜纹", "细竖纹", "衣身青灰蓝", "袖口暖杏",
            "下摆往画面右侧轻离身体", "鬓角发丝向右飘", "抬臂使肘弯形成压缩褶",
            "转头时发尾略滞后",
        ):
            self.assertIn(text, joined)
        self.assertNotIn("slate", joined)
        self.assertEqual(datum, original)

    def test_still_shuts_off_explicit_wind_reactions_but_not_body_motion(self):
        datum = scene()
        look = datum["production"]["look"]
        look["environment"]["wind"] = {"state":"still"}
        errors = self.report(datum)
        self.assertEqual(sum(i["code"]=="LOOK_WIND_DISABLED" for i in errors), 2)
        self.assertTrue(all("production.look.environment.wind" in i["related_paths"] for i in errors))
        with self.assertRaises(ValueError):
            look_contract.describe_look(datum)
        person = look["subjects"]["ning"]
        del person["hair_wind_response"]
        del person["garments"][0]["wind_response"]
        self.assertEqual(self.report(datum), [])
        joined = "；".join(look_contract.describe_look(datum))
        self.assertIn("无风", joined)
        self.assertIn("发尾略滞后", joined)
        self.assertIn("压缩褶", joined)

    def test_wind_response_needs_shared_wind_and_present_has_direction(self):
        datum = scene()
        del datum["production"]["look"]["environment"]["wind"]
        self.assertEqual({i["code"] for i in self.report(datum)}, {"LOOK_WIND_UNDECLARED"})
        datum["production"]["look"]["environment"]["wind"] = {"state":"present"}
        self.assertIn("LOOK_WIND_DIRECTION", {i["code"] for i in self.report(datum)})
        datum["production"]["look"]["environment"]["wind"] = {"state":"still","direction":"left_to_right"}
        self.assertIn("LOOK_STILL_WIND_DETAIL", {i["code"] for i in self.report(datum)})

    def test_unbound_person_color_unknown_keys_and_duplicate_garment_are_errors(self):
        datum = scene()
        look = datum["production"]["look"]
        owner = look["subjects"].pop("ning")
        look["subjects"]["ghost"] = owner
        owner["garments"][0]["colors"]["袖口"] = "no_such_color"
        look["palette"]["apricot"]["glare"] = 50
        owner["garments"].append(copy.deepcopy(owner["garments"][0]))
        issues = self.report(datum)
        self.assertTrue({
            "LOOK_UNKNOWN_SUBJECT", "LOOK_UNKNOWN_COLOR", "LOOK_UNKNOWN_KEY", "LOOK_DUPLICATE_GARMENT",
        } <= {i["code"] for i in issues})
        json.dumps(issues, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def test_absent_look_and_unrelated_production_fields_are_unchanged(self):
        datum = scene()
        datum["production"] = {"other": {"anything": "left untouched"}}
        self.assertEqual(self.report(datum), [])
        self.assertEqual(look_contract.describe_look(datum), [])

    def test_character_alias_main_is_supported(self):
        datum = scene()
        fields = datum["fields"]
        fields["character.appearance"] = fields.pop("subjects.ning.appearance")
        look = datum["production"]["look"]
        look["subjects"]["main"] = look["subjects"].pop("ning")
        self.assertEqual(self.report(datum), [])
        self.assertIn("主体 main", "；".join(look_contract.describe_look(datum)))

    def test_look_schema_can_be_round_tripped_without_embedded_private_paths(self):
        shape = look_contract.look_schema()
        json.dumps(shape, ensure_ascii=False, allow_nan=False)
        self.assertIn("subjects", shape)
        self.assertIn("palette", shape)


if __name__ == "__main__":
    unittest.main()
