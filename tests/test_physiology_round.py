"""Frame-local physiological observations are never defaulted into another round."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from ds.rounds import start_round
from ds.workflow import WorkflowError, revise_scene

from test_compiler import add_subject, field, make_scene
from test_method_cli import run


PATH = "subjects.a.physiology"
ALIAS = "character.physiology"
OLD_CUE = "颊侧肤下浅红"
NEW_CUE = "两颊带一点稀薄潮红"
PRIOR = {"channels":{"flushing":{"region":"颊侧","cue":OLD_CUE,"strength":"subtle"}}}
FRESH = {"channels":{"flushing":{"region":"两颊","cue":NEW_CUE,"strength":"subtle"}}}


def fixture():
    scene = make_scene("portrait")
    add_subject(scene,"a")
    return scene


def cli(scene,*args):
    return run(*args,data=json.dumps(scene,ensure_ascii=False))


class PhysiologyRoundTests(unittest.TestCase):
    def test_round_clears_values_states_provenance_and_locks_but_no_other_leaf(self):
        old = fixture()
        add_subject(old,"b")
        add_subject(old,"c")
        old["fields"].update({
            PATH:field(PRIOR,"inherited",source="old-round-only",locked=True),
            "subjects.b.physiology":field(None,"not_applicable",source="old-round-only"),
            "subjects.c.physiology":field(None,"unknown",source="old-round-only"),
            "subjects.a.eyelids":field({"state":"half_open"}),
            "subjects.a.mouth_expression":field({"state":"closed","teeth_visible":False}),
        })
        snapshot = deepcopy(old)
        out = start_round(old,"另做一张")
        self.assertEqual(old,snapshot)
        self.assertEqual(set(old["fields"])-set(out["fields"]),
                         {PATH,"subjects.b.physiology","subjects.c.physiology"})
        for path in out["fields"]:
            self.assertEqual(out["fields"][path],old["fields"][path],path)

    def test_fresh_explicit_value_discards_old_lock_and_source_even_if_equal(self):
        old = fixture()
        old["fields"][PATH] = field(PRIOR,"inherited",source="locked-earlier",locked=True)
        out = start_round(old,"新场景",changes={PATH:PRIOR})
        self.assertEqual(out["fields"][PATH],field(PRIOR))
        out = start_round(old,"新场景",changes={PATH:FRESH},lock=[PATH])
        self.assertEqual(out["fields"][PATH],field(FRESH,locked=True))
        self.assertEqual(old["fields"][PATH],field(PRIOR,"inherited",source="locked-earlier",locked=True))

    def test_new_known_subject_leaf_and_explicit_prior_na_can_be_redeclared(self):
        old = fixture()
        self.assertNotIn(PATH,old["fields"])
        out = start_round(old,"新画面",changes={PATH:PRIOR})
        self.assertEqual(out["fields"][PATH],field(PRIOR))
        old["fields"][PATH] = field(None,"not_applicable")
        out = start_round(old,"新画面",changes={PATH:FRESH})
        self.assertEqual(out["fields"][PATH],field(FRESH))

    def test_character_alias_clears_and_can_be_explicitly_redeclared_without_mixing_conventions(self):
        old = make_scene("portrait")
        old["fields"]["character.appearance"] = field("虚构成年人")
        old["fields"][ALIAS] = field(PRIOR)
        self.assertNotIn(ALIAS,start_round(old,"新画面")["fields"])
        out = start_round(old,"新画面",changes={ALIAS:FRESH},lock=(ALIAS,))
        self.assertEqual(out["fields"][ALIAS],field(FRESH,locked=True))
        for path, base in ((ALIAS,fixture()),("subjects.main.physiology",old)):
            with self.subTest(path=path):
                with self.assertRaises(WorkflowError) as exc:
                    start_round(base,"新画面",changes={path:PRIOR})
                self.assertEqual(exc.exception.code,"unknown_field")

    def test_fresh_only_locks_require_actual_new_value_and_complete_paths(self):
        base = fixture()
        base["fields"][PATH] = field(PRIOR,locked=True)
        for old in (base,fixture()):
            with self.assertRaises(WorkflowError) as exc:
                start_round(old,"新画面",lock=[PATH])
            self.assertEqual(exc.exception.code,"round_lock_requires_value")
        with self.assertRaises(WorkflowError) as exc:
            start_round(base,"新画面",changes={PATH:None},lock=[PATH])
        self.assertEqual(exc.exception.code,"invalid_value")

    def test_recognizes_only_already_declared_subject_and_never_enables_other_new_fields(self):
        base = fixture()
        for key in ("subjects.never-defined.physiology","subjects.a.physiology.breath","subjects.a.mouth_expression"):
            with self.subTest(key=key):
                with self.assertRaises(WorkflowError) as exc:
                    start_round(base,"新画面",changes={key:PRIOR})
                self.assertEqual(exc.exception.code,"unknown_field")
        base["fields"]["subjects.fake.nonenabled"] = field("不能声明主体的未知字段")
        with self.assertRaises(WorkflowError) as exc:
            start_round(base,"新画面",changes={"subjects.fake.physiology":PRIOR})
        self.assertEqual(exc.exception.code,"unknown_field")

    def test_same_round_revise_preserves_or_changes_only_when_explicit(self):
        base = fixture()
        base["fields"][PATH] = field(PRIOR,source="same-round")
        before = deepcopy(base)
        unchanged = revise_scene(base,{"composition":"窗边留白"})
        changed = revise_scene(base,{PATH:FRESH})
        self.assertEqual(unchanged["fields"][PATH],before["fields"][PATH])
        self.assertEqual(changed["fields"][PATH],field(FRESH))
        self.assertEqual(base,before)
        with self.assertRaises(WorkflowError) as exc:
            revise_scene(fixture(),{PATH:FRESH})
        self.assertEqual(exc.exception.code,"unknown_field")

    def test_real_cli_round_then_compiles_no_previous_physiology_series_keeps_its_own_values(self):
        base = fixture()
        base["fields"][PATH] = field(PRIOR)
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            changes = directory/"changes.json"
            changes.write_text(json.dumps({PATH:FRESH},ensure_ascii=False),encoding="utf-8")
            code,new = cli(base,"round","-","--goal","独立镜头","--json")
            self.assertEqual(code,0,new)
            self.assertNotIn(PATH,new["fields"])
            code,empty = cli(new,"compile","-","--json")
            self.assertEqual(code,0,empty)
            self.assertNotIn(OLD_CUE,empty["prompt"])
            code,new = cli(base,"round","-","--goal","独立镜头","--changes",str(changes),"--lock",PATH,"--json")
            self.assertEqual(code,0,new)
            self.assertEqual(new["fields"][PATH],field(FRESH,locked=True))
            code,compiled = cli(new,"compile","-","--json")
            self.assertEqual(code,0,compiled)
            self.assertIn(NEW_CUE,compiled["prompt"])
            self.assertNotIn(OLD_CUE,compiled["prompt"])
            beats = directory/"beats.json"
            beats.write_text(json.dumps({"beats":[{"id":"one","purpose":"同系列延续","changes":{"composition":"窗边留白"}},
                                    {"id":"two","purpose":"同系列显式选项","changes":{PATH:FRESH}}]},ensure_ascii=False),
                             encoding="utf-8")
            code,series = cli(base,"series-plan","-","--beats",str(beats),"--json")
            self.assertEqual(code,0,series)
            self.assertEqual(series["scenes"][0]["fields"][PATH],field(PRIOR))
            self.assertEqual(series["scenes"][1]["fields"][PATH],field(FRESH))


if __name__ == "__main__":
    unittest.main()
