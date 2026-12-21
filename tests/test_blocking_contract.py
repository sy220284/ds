"""Validate authored physical-intent links without inferring visual mechanics."""
from copy import deepcopy
import unittest

from ds.blocking_contract import describe_blocking, validate_blocking


def entry(value, status="specified"):
    return {"status":status,"value":value}


def scene():
    return {
        "fields": {
            "subjects.a.appearance":entry("虚构甲"),
            "subjects.b.appearance":entry("虚构乙"),
            "subjects.a.gaze":entry({"target":"subject:b","description":"朝伙伴"}),
        },
        "production":{"blocking":{
            "objects":{
                "floor":{"kind":"support","label":"木地板"},
                "mug":{"kind":"prop","label":"白色陶杯"},
                "dish":{"kind":"prop","label":"盘子"},
            },
            "actors":{"a":{
                "phase":"hold",
                "support":{"target":"object:floor","weight":"left"},
                "hands":{"right":"object:mug"},
                "gaze":{"target":"subject:b","head_direction":"left","eye_direction":"up_left",
                        "lids":"half_open","mouth":"closed"},
            }},
        }},
    }


class BlockingContractTests(unittest.TestCase):
    def test_absent_is_optional_and_valid_authored_links_project_as_visual_words(self):
        self.assertEqual(validate_blocking({"fields":{}}),[])
        self.assertEqual(describe_blocking({"fields":{}}),[])
        item=scene()
        before=deepcopy(item)
        self.assertEqual(validate_blocking(item),[])
        lines=describe_blocking(item)
        self.assertTrue(lines)
        self.assertIn("木地板",lines[0])
        self.assertIn("右手接触白色陶杯",lines[0])
        self.assertIn("视线落在主体 b",lines[0])
        self.assertIn("眼睛朝左上",lines[0])
        for token in ("object:","subject:","half_open","source","blocking"):
            self.assertNotIn(token,lines[0])
        self.assertEqual(item,before)

    def test_airborne_blocks_weight_even_with_legacy_airborne_phase(self):
        a=scene()
        actor=a["production"]["blocking"]["actors"]["a"]
        for values in ({"airborne":True},{"phase":"airborne"}):
            with self.subTest(values=values):
                candidate=deepcopy(a)
                candidate["production"]["blocking"]["actors"]["a"].update(values)
                issues=validate_blocking(candidate)
                self.assertIn("BLOCKING_AIRBORNE_SUPPORT",{i["code"] for i in issues})
                self.assertEqual(describe_blocking(candidate),[])
        actor["phase"]="airborne"
        actor["airborne"]=False
        del actor["support"]
        self.assertIn("BLOCKING_PHASE_AIRBORNE_CONFLICT",{i["code"] for i in validate_blocking(a)})

    def test_hands_single_contact_targets_can_share_one_prop_but_not_stack(self):
        a=scene()
        hand=a["production"]["blocking"]["actors"]["a"]["hands"]
        hand["left"]="object:mug"
        self.assertEqual(validate_blocking(a),[])  # support one thing with two hands
        hand["right"]=["object:mug","object:dish"]
        self.assertEqual([i["code"] for i in validate_blocking(a)],["BLOCKING_MULTIPLE_CONTACTS"])
        hand["right"]="object:missing"
        self.assertEqual([i["code"] for i in validate_blocking(a)],["BLOCKING_UNKNOWN_TARGET"])

    def test_unknown_actor_support_and_targets_are_reported_by_path(self):
        a=scene()
        data=a["production"]["blocking"]
        data["actors"]["c"]={"phase":"step"}
        data["actors"]["a"]["support"]["target"]="object:mug"
        data["actors"]["a"]["gaze"]["target"]="subject:missing"
        errors={i["code"]:i["path"] for i in validate_blocking(a)}
        self.assertEqual(errors["BLOCKING_UNKNOWN_ACTOR"],"production.blocking.actors.c")
        self.assertEqual(errors["BLOCKING_NOT_SUPPORT"],"production.blocking.actors.a.support.target")
        self.assertEqual(errors["BLOCKING_UNKNOWN_TARGET"],"production.blocking.actors.a.gaze.target")

    def test_existing_typed_gaze_controls_target_text_is_not_parsed(self):
        a=scene()
        actor=a["production"]["blocking"]["actors"]["a"]
        a["fields"]["interaction"]=entry({"gaze_targets":{"a":"subject:b"}})
        actor["gaze"]["target"]="camera:lens"
        items=validate_blocking(a)
        self.assertEqual([i["code"] for i in items],["BLOCKING_GAZE_CONFLICT"])
        self.assertEqual(items[0]["path"],"production.blocking.actors.a.gaze.target")
        a["fields"]["subjects.a.gaze"]=entry("也许朝向身边的人，文字不推断")
        a["fields"]["interaction"]["status"]="unknown"
        a["fields"]["interaction"]["value"]=None
        self.assertEqual(validate_blocking(a),[])
        del a["fields"]["interaction"]
        actor["gaze"]["target"]="object:mug"
        a["fields"]["subjects.a.gaze"]=entry({"target":"白色陶杯"})
        self.assertEqual(validate_blocking(a),[])  # exact, declared matching label

    def test_camera_look_and_head_orientation_are_separate(self):
        a=scene()
        a["fields"]["subjects.a.gaze"]=entry("camera:lens")
        a["production"]["blocking"]["actors"]["a"]["gaze"].update(
            target="camera:lens",head_direction="right",eye_direction="left")
        self.assertEqual(validate_blocking(a),[])
        line=describe_blocking(a)[0]
        self.assertIn("头部转向右",line)
        self.assertIn("眼睛朝左",line)
        self.assertIn("视线落在镜头",line)

    def test_malformed_non_scalar_lookups_fail_cleanly(self):
        a=scene()
        actor=a["production"]["blocking"]["actors"]["a"]
        actor["phase"]={}
        actor["gaze"]["lids"]=[]
        actor["support"]["weight"]=["both"]
        codes={i["code"] for i in validate_blocking(a)}
        self.assertTrue({"BLOCKING_INVALID_PHASE","BLOCKING_INVALID_GAZE","BLOCKING_INVALID_WEIGHT"}<=codes)
