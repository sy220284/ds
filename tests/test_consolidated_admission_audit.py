"""Reproducible user-facing cross-domain admission regression witnesses."""
from copy import deepcopy
import unittest

from ds.compiler import compile_scene
from ds.create import create_portraits
from ds.intent_planner import plan_intent
from test_adaptive_parameters import cli


class ConsolidatedAdmissionAudit(unittest.TestCase):
    NO_ACTORS = (
        "海边灯塔，远景，人物不出现",
        "山谷河流风景，画面不要人物",
        "女孩曾经走过的海边，只有空荡荡的栈桥",
        "空房间，墙上挂着女性摄影作品",
        "女士腕表，表盘特写，黑色背景",
        "女性香水，产品特写，玻璃反射",
        "画面只有一张女性肖像照片和一本书",
        "玩具女孩人偶，微缩场景，无真人",
        "墙上挂着女性肖像，桌上有杯咖啡",
        "雨夜便利店，霓虹反光，街边有女生的广告牌",
        "没有女性，没有男性，空街",
        "红砖建筑，海报上印着一位女生",
        "画面没有人，只有男士帽子和女士手套",
        "海边灯塔，整个画面没有一个人",
        "山谷，画面里一个人也没有",
        "车站，人物全部出画",
        "街角，一个真人都不要出现",
        "夜晚街道，整个场景没有任何人物",
        "车站，所有人物均不入镜",
        "女士大衣，电商商品图",
        "男性皮带，黑色背景",
        "女士鞋子，静物产品摄影",
        "女士手机壳，产品图",
        "男士公文包，白色背景",
        "女性角色手办，商品摄影",
        "女孩玩偶，微缩场景",
        "女生模型，静物展示",
    )
    HARD = (
        "全身，人物头顶不入画",
        "面部特写，必须看见完整双脚",
        "面部特写，鞋尖不能裁掉",
        "双腿交叉站立，双脚离地",
        "坐在椅子上，同时站直",
        "一只手握杯子，另一只手握伞，双手空着",
        "双眼紧闭，眼睛睁大",
        "剪影，均匀照亮整张脸",
        "主光只照墙面，同一主光照亮面颊",
        "镜头右倾15度，镜头左倾15度",
        "对焦面部，面部完全失焦",
        "整体纯黑白，无彩色，同时保留红色",
        "真实摄影，扁平矢量插画",
        "完全无颗粒，粗重胶片颗粒",
        "皮肤无磨皮，重度磨皮",
        "不佩戴任何饰品，耳朵戴金色耳环",
        "无文字，墙面有清晰可读的文字",
        "禁止裁切，自动裁掉脚尖",
        "人像占满画面高度，同时人物非常小",
        "红色主光，蓝色主光",
        "正面平光，无可见阴影，脸上一道硬光阴影",
        "低饱和黑白，强烈高饱和色彩",
        "空手，手里拿着一束花",
        "纯色背景，背景有密集建筑",
    )

    def test_primary_subject_requires_physical_evidence(self):
        for brief in self.NO_ACTORS:
            with self.subTest(brief=brief):
                p = plan_intent(brief, _include_choices=False)
                self.assertEqual(p["constraints"]["subject_count"], 0, p["constraints"])
                self.assertNotEqual(p["constraints"]["profile"], "portrait", p["constraints"])
                for c in p["candidates"]:
                    self.assertFalse(any(k.startswith("subjects.") for k in c["scene"]["fields"]))
                rc, result = cli("create", brief, "--count", 1, "--accept-prose")
                self.assertEqual(rc, 0, result)
                self.assertEqual(result["delivery_status"], "ready")
                row = result["options"][0]
                self.assertFalse(any(k.startswith("subjects.") for k in row["scene"]["fields"]))
                self.assertEqual(row["scene"]["goal"], brief)
                self.assertIn(brief, row["prompt"])

    def test_explicit_absence_rejects_stored_portrait_even_without_review(self):
        original = create_portraits("女生在街角，全身", count=1)["options"][0]["scene"]
        for goal in (*self.NO_ACTORS[:2],self.NO_ACTORS[4],self.NO_ACTORS[9]):
            with self.subTest(goal=goal):
                scene = deepcopy(original)
                scene["goal"] = goal
                scene.pop("provenance", None)
                self.assertFalse(compile_scene(scene, delivery=True)["ok"])

    def test_mature_parser_cannot_reintroduce_a_nonlive_subject(self):
        for brief in self.NO_ACTORS:
            with self.subTest(brief=brief):
                p=plan_intent({"text":brief,"mode":"mature"},_include_choices=False)
                self.assertEqual(p["constraints"]["subject_count"],0)

    def test_declared_offscreen_cast_is_not_a_visible_person(self):
        from test_shared_holds import shared_scene
        from ds.flow_contract import _intent_assessment
        scene=shared_scene()
        scene["goal"]="空镜"
        for key in ("scene","interaction","composition"):
            scene["fields"][key]={"status":"specified","value":"现有环境"}
        scene["fields"]["framing"]={"status":"specified","value":{"description":"环境空镜",
            "subject_visibility":{"a":{"mode":"offscreen"},"b":{"mode":"offscreen"}}}}
        p=plan_intent({"text":"空镜"},scene=scene,_include_choices=False)
        self.assertFalse(p["conflicts"],p["conflicts"])
        self.assertFalse(_intent_assessment(scene,scene["goal"])[3])
        self.assertTrue(compile_scene(scene,delivery=True)["ok"])

    def test_hard_conflicts_block_plan_and_acceptance(self):
        for clause in self.HARD:
            with self.subTest(clause=clause):
                goal = "女生在街角，" + clause
                p = plan_intent(goal, _include_choices=False)
                self.assertTrue(p["conflicts"], p["questions"])
                rc, result = cli("create", goal, "--count", 1, "--accept-prose")
                self.assertEqual(rc, 2, result)

    def test_hard_conflicts_replayed_on_direct_scene(self):
        original = create_portraits("女生在街角，全身", count=1)["options"][0]["scene"]
        for clause in self.HARD:
            with self.subTest(clause=clause):
                scene = deepcopy(original)
                scene["goal"] = "女生在街角，" + clause
                scene.pop("provenance", None)
                self.assertFalse(compile_scene(scene, delivery=True)["ok"], clause)

    def test_bundled_assets_only_read_once_and_return_an_isolated_copy(self):
        from unittest.mock import patch
        from ds import assets
        with patch.object(assets, "_read", wraps=assets._read) as reader:
            first=assets.load_asset_catalog()
            after_first=reader.call_count
            first["assets"][0]["value"]="mutated"
            second=assets.load_asset_catalog()
            self.assertEqual(reader.call_count,after_first)
            self.assertNotEqual(second["assets"][0]["value"],"mutated")

    def test_common_locatives_and_household_actions_are_admitted(self):
        cases=(
            ("一位女生正在厨房准备早餐","厨房","准备早餐"),
            ("女生厨房做饭","厨房","做饭"),
            ("女生在厨房切菜","厨房","切菜"),
            ("短发女生在厨房一边做饭一边回头","厨房","做饭"),
            ("厨房里女生踮脚拿杯子","厨房","拿杯子"),
            ("女生在书架前踮脚抽书","书架前","抽书"),
            ("一位女生在图书馆踮脚从上层书架抽书","图书馆","从上层书架抽书"),
        )
        for brief,place,action in cases:
            with self.subTest(brief=brief):
                p=plan_intent(brief,_include_choices=False)
                scene=p["candidates"][0]["scene"]
                fields=scene["fields"]
                self.assertIn(place,str(fields.get("scene",{}).get("value")))
                self.assertIn(action,str(fields.get("subjects.a.action",{}).get("value")))
                self.assertFalse(p["conflicts"],p["conflicts"])
                if "回头" in brief:
                    self.assertIn("回头",str(fields.get("subjects.a.head_pose",{}).get("value")))
                if "踮脚" in brief:
                    self.assertIn("踮脚",str(fields.get("subjects.a.footwork",{}).get("value")))
                rc,result=cli("create",brief,"--count",1)
                self.assertEqual(rc,0,result)
                self.assertEqual(result["delivery_status"],"ready",result.get("questions"))

    def test_daily_actions_and_reach_support_replay_on_strict_delivery(self):
        for brief,path,replacement in (
                ("女生在厨房切菜","subjects.a.action","阅读书籍"),
                ("女生在厨房切菜","scene","花园"),
                ("女生在图书馆踮脚抽书","subjects.a.footwork","双脚平稳站立"),
                ("女生在图书馆踮脚抽书","subjects.a.action","看手机")):
            with self.subTest(brief=brief,path=path):
                scene=create_portraits(brief,count=1)["options"][0]["scene"]
                self.assertTrue(compile_scene(scene,delivery=True)["ok"])
                scene["fields"][path]={"status":"specified","value":replacement}
                self.assertFalse(compile_scene(scene,delivery=True)["ok"])

    def test_release_uses_one_version_source(self):
        import tomllib
        from pathlib import Path
        import ds
        config=tomllib.loads((Path(__file__).resolve().parents[1]/"pyproject.toml").read_text())
        self.assertNotIn("version",config["project"])
        self.assertIn("version",config["project"]["dynamic"])
        self.assertEqual(config["tool"]["setuptools"]["dynamic"]["version"]["attr"],"ds.__version__")
        changelog=(Path(__file__).resolve().parents[1]/"CHANGELOG.md").read_text()
        import re
        self.assertEqual(re.search(r"^## (\d+\.\d+\.\d+) - ",changelog,re.M)[1],ds.__version__)

    def test_positive_and_qualified_cases_remain_valid(self):
        cases = (
            ("女生在车站，广告牌上的男士看向右侧", 1),
            ("女生在街角，女士腕表戴在手上", 1),
            ("一位女生正在拍摄女士腕表", 1),
            ("女士穿着大衣，街角", 1),
            ("女生在花园，背景没有一个人", 1),
            ("一个人在车站，其他人物不入镜", 1),
            ("女生在街角，后景无人", 1),
            ("女生在街角，旁边没有男性", 1),
            ("一位摄影师在车站", 1),
            ("女生肖像，窗边", 1),
            ("请拍摄一张女生的照片，窗边", 1),
            ("一位游客从桥头回望", 1),
            ("一只手握杯子，另一只手空着，女生在街角", 1),
            ("女生在街角，黑白摄影，穿红色长裙", 1),
            ("女生在街角，左侧主光，右侧反光板补光", 1),
            ("女生在街角，牌子写着『双眼紧闭，眼睛睁大』", 1),
            ("女生在街角，面部特写，眼睛清晰可见", 1),
            ("女生在街角，闭眼；不，还是睁开眼睛", 1),
        )
        for brief, count in cases:
            with self.subTest(brief=brief):
                p = plan_intent(brief, _include_choices=False)
                self.assertEqual(p["constraints"]["subject_count"], count, p["constraints"])
                self.assertFalse(p["conflicts"], p["conflicts"])
