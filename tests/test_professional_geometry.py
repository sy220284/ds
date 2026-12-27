"""Canonical human geometry keeps exact source and strict replay boundaries."""
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from ds.semantic_geometry import project_geometry
from test_cli import run_cli
from test_semantic_geometry import scene, anchor, prose

ROOT = Path(__file__).resolve().parents[1]


class ProfessionalGeometryTests(unittest.TestCase):
    def test_exact_unknown_and_locked_sources_preserve_all_digits(self):
        raw = [.12345678901234566,.1,.23456789012345678,.3]
        s = scene([anchor(raw)], safe={"left": .05432123456789012},
                  reserved=[dict(id="space", label="远处留白", box=[.5,.02,.1,.03])])
        row = s["fields"]["layout"]
        for source, locked in (("author:unknown",False),("shot:portrait-center:auto",True)):
            row.update(source=source,locked=locked)
            r = project_geometry(s)
            text = prose(r)
            self.assertIn("12.345678901234566%", text)
            self.assertIn("23.456789012345677%", text)
            self.assertIn("5.432123456789012%", text)
            self.assertIn("远处留白",text)
            self.assertNotIn(str(raw),text)
            self.assertEqual([t["value"] for t in r["trace"] if t["precision"]=="literal_required"][
                0],raw)
            controlled = project_geometry(s,exact_layout_control=True)
            self.assertFalse(controlled["required_literals"])
            self.assertTrue(any(t["value"]==raw and t["precision"]=="exact_internal" for t in controlled["trace"]))
        row.update(source="shot:portrait-center:auto",locked=False)
        self.assertFalse(project_geometry(s)["required_literals"])

    def test_actual_cli_layout_and_composition(self):
        for filename in ("07-layout.json","16-layered-composition-scene.json"):
            source = ROOT / "examples" / filename
            result = run_cli("compile",str(source),"--delivery","--handoff","--json")
            self.assertEqual(result.returncode,0,result.stdout)
            data = json.loads(result.stdout)
            prompt = data["prompt"]
            self.assertNotIn("归一化框位",prompt)
            self.assertNotIn("精确框位",prompt)
            self.assertNotIn("{'bottom'",prompt)
            self.assertNotIn("横向极小尺度、纵向小尺度",prompt)
            if filename=="07-layout.json":
                self.assertIn("36.6%",prompt)
                self.assertIn("19.4%",prompt)
                self.assertIn("接伞者的脸（女性）",prompt)
                self.assertIn("递伞者的脸（男性）",prompt)
                self.assertNotIn("女性的接伞者的脸",prompt)
            else:
                self.assertIn("14.85%",prompt)
                self.assertIn("12%",prompt)
            trace=data["prompt_projection"]["semantic_trace"]
            authored=json.loads(source.read_text())["fields"]["layout"]["value"]
            literal_boxes = [t for t in trace if t["precision"]=="literal_required" and ".anchors." in t["path"]]
            self.assertEqual([t["value"] for t in literal_boxes],
                             [a["box"] for a in authored["anchors"]])
            for t, a in zip(literal_boxes, authored["anchors"], strict=True):
                self.assertIn(a["label"], t["cue"])
                self.assertIn(t["cue"], prompt)


    def test_actual_cli_preflight_keeps_exact_requirements_until_backend_execution(self):
        from test_render_layout_preflight import scene as example, backend
        data = example(geometry=False)
        row = data["fields"]["layout"]
        row["source"] = "unknown:author"
        row["locked"] = True
        source = json.dumps(data)
        plain = run_cli("compile","-","--delivery","--handoff","--json",data=source)
        self.assertEqual(plain.returncode,0,plain.stdout)
        with TemporaryDirectory() as folder:
            p = Path(folder) / "backend.json"
            p.write_text(json.dumps(backend(features={"regions":"conditioned"})))
            result = run_cli("compile","-","--delivery","--handoff","--json",
                             "--backend",str(p),"--layout-control","regions=required",data=source)
        self.assertEqual(result.returncode,0,result.stdout)
        plain, controlled = json.loads(plain.stdout), json.loads(result.stdout)
        self.assertEqual(controlled["prompt"], plain["prompt"])
        self.assertIn("36.6%", controlled["prompt"])
        self.assertEqual(controlled["author_constraints"]["locked_fields"]["layout"]["value"],row["value"])
        self.assertFalse(controlled["backend_called"])
        self.assertEqual(controlled["actual_image"],"not_inspected")
        self.assertTrue(controlled["render_preflight"]["ok"])
