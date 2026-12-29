"""A recommendation emitted to stdout must have the same replay contract."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_adaptive_parameters import cli, fixture
from test_style_presets import window_case


class RecommendationOutputParity(unittest.TestCase):
    def file(self, root, name, data):
        path=root/name
        path.write_text(json.dumps(data,ensure_ascii=False))
        return path

    def test_plain_scheme_stdout_and_saved_reports_are_equivalent_and_selectable(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=self.file(root,"scene.json",fixture("03-product.json"))
            selection=self.file(root,"selection.json",{"selections":[{"id":"atl-01-39129af7e1ef"},{"id":"atl-04-82cdb3b49e65"}]})
            args=("recommend",source,"--selections",selection)
            rc, report=cli(*args)
            self.assertEqual(rc,0,report)
            self.assertEqual(report.get("recommendation_report_version"),1)
            self.assertEqual(report["report_kind"],"scheme")
            saved=root/"saved.json"
            rc, summary=cli(*args,"--out",saved)
            self.assertEqual(rc,0,summary)
            self.assertEqual(report,json.loads(saved.read_text()))
            direct=self.file(root,"stdout.json",report)
            rc, selected=cli("choose",direct,"--number","1","--scene",source)
            self.assertEqual(rc,0,selected)
            rc, result=cli("compile","-","--delivery","--require-coordination",data=selected)
            self.assertEqual(rc,0,result.get("issues"))

    def test_both_preset_cli_forms_share_the_same_stdout_report(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            s, request=window_case()
            source=self.file(root,"scene.json",s)
            binding=self.file(root,"binding.json",request)
            suffix=(source,"--preset","window-intimate","--bindings",binding)
            rc, a=cli("recommend",*suffix)
            self.assertEqual(rc,0,a)
            rc, b=cli("style-preset","recommend",*suffix)
            self.assertEqual(rc,0,b)
            self.assertEqual(a,b)
            self.assertEqual(a.get("recommendation_report_version"),1)
            self.assertEqual(a["report_kind"],"preset")
            saved=self.file(root,"stdout.json",a)
            rc, selected=cli("choose",saved,"--number","1","--scene",source)
            self.assertEqual(rc,0,selected)
            rc, result=cli("compile","-","--delivery","--require-coordination",data=selected)
            self.assertEqual(rc,0,result.get("issues"))

    def test_bad_preset_output_is_rejected_before_reading_input(self):
        for bad in ("","  ","-"):
            with self.subTest(bad=bad):
                rc, result=cli("style-preset","recommend","unavailable-scene.json","--preset","window-intimate","--out",bad)
                self.assertEqual(rc,2,result)
                self.assertEqual(result["error"]["code"],"output_path")
