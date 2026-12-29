"""Run selections, protection and layout control through the real CLI."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.methods import load_methods
from ds.series import audit_series
from test_method_cli import run

ROOT = Path(__file__).resolve().parents[1]


def portrait():
    return json.loads((ROOT / 'examples/01-portrait.json').read_text(encoding='utf-8'))


def first_rule(target):
    return next(i for i, v in load_methods().items() if v["target"] == "subjects.{subject}." + target)


class SelectionTests(unittest.TestCase):
    def compose(self, scene, choices):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'selection.json'
            path.write_text(json.dumps({"selections": choices}, ensure_ascii=False), encoding='utf-8')
            return run('method', 'compose', '-', '--selections', str(path),
                       '--json', data=json.dumps(scene, ensure_ascii=False))

    def test_pose_action_expression_smile_gaze_are_selectable_and_independent(self):
        code, levels = run('method', 'coverage', '--json')
        self.assertEqual(code, 0)
        covered = {e['dimension']: e for e in levels}
        targets = ('pose','action','expression','mouth_expression','gaze')
        for axis in targets:
            self.assertGreaterEqual(covered[axis]['primary_rules'], 4, axis)
        scene = portrait()
        # Establish the actual motion phase on an independent body axis;
        # selecting an action must not erase the pose recipe's evidence.
        scene["goal"]="两位虚构成年人在阅览室翻看笔记本，刚听见有人呼唤。"
        scene["fields"]["scene"]["value"]="阅览室桌上有一本平摊的笔记本，门旁有同伴"
        scene["fields"]["subjects.a.pose"]["value"]="回身末段，双手靠近笔记本"
        scene["fields"]["subjects.a.interaction"]["value"]="双手与笔记本接触"
        scene["fields"]["subjects.b.pose"]["value"]="面对同伴，手部自然垂下"
        scene["fields"]["subjects.b.interaction"]["value"]="看向同伴"
        scene["fields"]["subjects.a.body_orientation"]={"status":"specified","value":"躯干回身末段"}
        code, changed = self.compose(scene,[{"id":first_rule(k), "subject":"a"} for k in targets])
        self.assertEqual(code, 0, changed)
        paths = {k for k in changed["fields"] if changed["fields"][k] != scene["fields"].get(k)}
        self.assertEqual(paths, {"subjects.a."+k for k in targets})
        code, result = run('compile','-','--json',data=json.dumps(changed))
        self.assertEqual(code, 0, result)
        self.assertIn('嘴唇与嘴角状态', result['prompt'])
        self.assertIn('动作：', result['prompt'])
        code, options = run('method','list','--dimension','笑容','--json')
        self.assertEqual(code,0)
        self.assertTrue(options and all(x['dimension']=='mouth_expression' for x in options))

    def test_batch_does_not_hide_double_writes_or_partial_success(self):
        base = portrait()
        rule = first_rule('mouth_expression')
        # The authored closed-lip smile now correctly blocks an open-mouth
        # technique immediately. Use a neutral explicit expression to test
        # the independent double-write transaction guard.
        code, conflicting = self.compose(base,[{"id":rule,"subject":"a"}])
        self.assertEqual(code,2)
        self.assertTrue(any(i["code"]=="GOAL_LITERAL_CONFLICT" for i in conflicting["issues"]))
        base["fields"]["subjects.a.expression"]["value"]="面部自然放松"
        code, out = self.compose(base,[{"id":rule,"subject":"a"},{"id":rule,"subject":"a"}])
        self.assertEqual(code, 2)
        self.assertEqual(out['error']['code'], 'method_compose_overlap')
        self.assertNotIn('fields', out)
        code, out = self.compose(base,[{"id":rule,"subject":"a"},
                                       {"id":first_rule('hair'),"subject":"a"}])
        self.assertEqual(code, 2)
        self.assertEqual(out['error']['code'], 'locked_field')
        self.assertNotIn('fields', out)

    def test_shared_interaction_preserves_metadata_and_rejects_undeclared_role(self):
        base = portrait()
        base["fields"]["interaction"] = {"value":{"participants":["a","b"],
               "description":"互相看着递物","gaze_targets":{"a":"subject:b"}},"status":"specified"}
        method = next(v for v in load_methods().values() if v["target"] == "interaction"
                      and {"actor_a","actor_b"}.issubset(v["params"]) and "actor_c" not in v["params"])
        code, changed = self.compose(base,[{"id":method["id"]}])
        self.assertEqual(code, 0, changed)
        item = changed["fields"]["interaction"]["value"]
        self.assertEqual(item["gaze_targets"], {"a":"subject:b"})
        self.assertEqual(item["participants"], ["a","b"])
        self.assertNotEqual(item["description"], "互相看着递物")
        code, err = self.compose(base,[{"id":method["id"],"params":{"actor_b":"undeclared"}}])
        self.assertEqual(code, 2)
        self.assertEqual(err['error']['code'], 'method_unknown_actor')

    def test_layout_attention_and_relationships_export_and_catch_conflict(self):
        scene = json.loads((ROOT / 'examples/07-layout.json').read_text(encoding='utf-8'))
        layout = scene['fields']['layout']['value']
        first, second = layout['anchors'][:2]
        layout['attention'] = [second['id'],first['id']]
        layout['relations'] = [{'kind':'left_of','a':first['id'],'b':second['id']}]
        code, pack = run('layout-map','-','--json',data=json.dumps(scene))
        self.assertEqual(code, 0, pack)
        self.assertEqual(pack['attention'], layout['attention'])
        self.assertEqual(pack['relations'], layout['relations'])
        code, prompt = run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code, 0, prompt)
        self.assertIn('观画顺序：', prompt['prompt'])
        layout['relations'][0].update(a=second['id'],b=first['id'])
        code, out = run('compile','-','--json',data=json.dumps(scene))
        self.assertEqual(code, 2)
        self.assertTrue(out['issues'])

    def test_ten_explicit_beats_each_compile_from_same_locked_base(self):
        base = portrait()
        rules = [r for r in load_methods().values() if r["target"] == "composition"][:10]
        self.assertEqual(len(rules), 10)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "beats.json"
            path.write_text(json.dumps({"beats":[
                {"id":f"frame-{i}", "purpose":f"固定递伞时刻的第{i}幅构图。",
                 "selections":[{"id":rule["id"]}]} for i, rule in enumerate(rules, 1)
            ]},ensure_ascii=False),encoding="utf-8")
            code, plan = run("series-plan", "-", "--beats", str(path), "--json",
                             data=json.dumps(base,ensure_ascii=False))
        self.assertEqual(code, 0, plan)
        self.assertEqual(len(plan["shots"]), 10)
        self.assertEqual(len({frame["prompt"] for frame in plan["shots"]}), 10)
        self.assertEqual(plan["audit"]["summary"]["total_pairs"],45)
        for item in plan["scenes"]:
            for key, entry in base["fields"].items():
                if entry.get("locked"):
                    self.assertEqual(item["fields"][key], entry, key)

    def test_motion_difference_reported_even_when_static_pose_is_unchanged(self):
        a = portrait()
        a['fields']['subjects.a.action'] = {'value':'举起伞','status':'specified'}
        b = deepcopy(a)
        b['fields']['subjects.a.action']['value'] = '收拢伞骨'
        pair = audit_series([a,b])['pairs'][0]
        self.assertIn('action',pair['changed_dimensions'])
        self.assertNotEqual(pair['kind'],'exact')
