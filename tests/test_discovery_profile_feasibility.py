"""Actorless discovery needs a finite parameter witness, not just base count."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from test_cli import run_cli
from ds.methods import load_methods, render_method, MethodError


def cli(*args):
    process=run_cli(*args,"--json")
    if process.returncode:
        raise AssertionError(process.stdout+process.stderr)
    return json.loads(process.stdout)


class DiscoveryProfileFeasibilityTests(unittest.TestCase):
    def test_hyphen_query_related_commands_replay_all_real_axes(self):
        report=cli("discover","--query=-螺旋楼梯","--kind","template",
                   "--dimension","pose","--limit","1","--profile","portrait","--details")
        self.assertEqual((report["status"],report["total"]),("no_match",0))
        self.assertEqual({r["dimension"] for r in report["related_searches"]},{"composition","framing","layout"})
        for hint in report["related_searches"]:
            command=hint["next_command"]
            for flag,val in (("--kind","template"),("--profile","portrait"),("--limit","1")):
                self.assertEqual(command[command.index(flag)+1],val)
            self.assertIn("--details",command)
            replay=run_cli(*command[1:])
            self.assertEqual(replay.returncode,0,replay.stdout+replay.stderr)
            result=json.loads(replay.stdout)
            self.assertEqual(result["query"],"-螺旋楼梯")
            self.assertEqual(result["results"][0]["id"],"open-curve-stair-close")
            self.assertEqual(result["results"][0]["matched_write_paths"],[hint["dimension"]])

    def test_rack_focus_has_no_actorless_distinct_endpoint_choice(self):
        identity="atl-13-f4209da30ba7"
        with self.assertRaises(MethodError) as ex:
            render_method(identity,{"from":"后景物体","to":"后景物体"})
        self.assertEqual(ex.exception.code,"CONSTRAINT_FAILED")
        for profile in ("product","scene"):
            report=cli("discover","焦点转移","--kind","method","--profile",profile)
            self.assertNotIn(identity,{r["id"] for r in report["results"]},report)
            exact=cli("discover",identity,"--kind","method","--profile",profile)
            self.assertEqual(exact["results"][0]["id"],identity)
            self.assertIn("context_note",exact["results"][0])
            self.assertEqual(exact["results"][0]["actorless_parameter_status"],"impossible")
        for flag in ((),("--profile","portrait")):
            report=cli("discover","焦点转移","--kind","method",*flag)
            self.assertIn(identity,{r["id"] for r in report["results"]})

    def test_other_default_human_methods_with_real_actorless_choices_survive(self):
        cases=(
            ("地平线滚转","atl-13-0682a44c0bc4",{"anchor":"主体物件中心"}),
            ("推进","atl-13-e0ff6ac57af5",{"anchor":"核心道具"}),
            ("横幅3∶2","atl-14-f595550aeeda",{"space":"主体陪衬所在方向"}),
            ("动作匹配剪接","atl-19-c77a69885b49",{"cut_phase":"动作快要停稳的一刻"}),
        )
        for query,identity,params in cases:
            self.assertEqual(render_method(identity,params)["requirements"]["min_actors"],0)
            for profile in ("product","scene"):
                r=cli("discover",query,"--kind","method","--profile",profile)
                self.assertIn(identity,{row["id"] for row in r["results"]},r)
                found=next(row for row in r["results"] if row["id"]==identity)
                self.assertEqual(found["actorless_parameter_status"],"witness")
                self.assertTrue(r["candidate_only"])
                self.assertFalse(r["applied"])

    def test_unresolved_non_enum_constraints_are_conditional_not_impossible(self):
        # Catalog default is valid but requires an actor; the sole actor-free
        # enum value collides with a free text default. A different text might
        # work, so bounded enumeration cannot prove impossible.
        import ds.actor_applicability as applicability
        from ds.intent_search import discover_choices, _registered_id_kinds
        record={"id":"fixture.actorless","name":"测试选择","category":"fixture","target":"composition",
                "params":{"role":{"type":"enum","default":"人物","choices":["人物","物件"],"label":"角色"},
                          "other":{"type":"string","default":"物件","label":"次读"}},
                "template":"主读{role}，次读{other}",
                "requirements":{"min_actors_by_choice":{"role":{"人物":1}}},
                "constraints":[{"left":"role","right":"other","op":"ne","message":"不得相同"}]}
        before=deepcopy(record)
        _registered_id_kinds.cache_clear()
        try:
            with patch("ds.methods.load_methods",return_value={record["id"]:record}), patch("ds.methods._get",return_value=record):
                result=discover_choices("测试选择",kind="method",profile="scene")
                self.assertEqual(result["total"],1)
                item=result["results"][0]
                self.assertEqual(item["actorless_parameter_status"],"conditional")
                self.assertIn("context_note",item)
                self.assertEqual(applicability.method_actorless_parameter_status(record),"conditional")
        finally:
            _registered_id_kinds.cache_clear()
        self.assertEqual(record,before)

    def test_finite_search_budget_does_not_turn_unknown_into_disabled(self):
        from ds.actor_applicability import method_actorless_parameter_status
        record=deepcopy(load_methods()["atl-13-f4209da30ba7"])
        # Real finite impossible when exhausted; a limited probe cannot claim
        # the unsampled cases were rejected.
        self.assertEqual(method_actorless_parameter_status(record,max_examined=1),"conditional")
        self.assertEqual(method_actorless_parameter_status(record),"impossible")


if __name__=="__main__":
    unittest.main()
