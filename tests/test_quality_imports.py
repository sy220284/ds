"""Guard explicit internal dependencies without outlawing deliberate lazy imports."""
import tempfile
import unittest
from pathlib import Path

from tools.quality_imports import dependency_graph, cyclic_components, policy_report


class DependencyPolicyTests(unittest.TestCase):
    def graph(self, files):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "ds"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            for name, contents in files.items():
                path = package / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents, encoding="utf-8")
            return dependency_graph(package)

    def test_delayed_cycle_is_not_eager_cycle(self):
        graph = self.graph({
            "a.py": "from . import b\n",
            "b.py": "def work():\n    from . import a\n",
        })
        self.assertEqual(cyclic_components(graph["eager"]), [])
        self.assertEqual(cyclic_components(graph["runtime"]), [["ds.a", "ds.b"]])
        self.assertIn(("ds.b", "ds.a"), graph["delayed"])

    def test_class_body_executes_but_type_checking_edge_does_not(self):
        graph = self.graph({
            "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from . import b\n",
            "b.py": "class C:\n    from . import a\n",
        })
        self.assertIn(("ds.b", "ds.a"), graph["eager"])
        self.assertNotIn(("ds.a", "ds.b"), graph["runtime"])
        self.assertEqual(cyclic_components(graph["runtime"]), [])
        self.assertIn(("ds.a", "ds.b"), graph["type_only"])

    def test_explicit_eager_self_import_is_a_cycle(self):
        graph = self.graph({"a.py": "from ds.a import pending"})
        self.assertEqual(cyclic_components(graph["eager"]), [["ds.a"]])

    def test_nested_relative_imports_resolve_real_module(self):
        graph = self.graph({
            "core.py": "",
            "domain/__init__.py": "",
            "domain/task.py": "from .. import core\nfrom ds.core import name\n",
        })
        self.assertIn(("ds.domain.task", "ds.core"), graph["eager"])

    def test_new_domain_to_cli_edge_and_new_eager_cycle_are_blocking(self):
        graph = self.graph({
            "__main__.py": "from .cli import main",
            "cli.py": "from . import core",
            "core.py": "from . import cli",
            "adapter.py": "def run():\n    from .cli import main",
        })
        report = policy_report(graph, {"allowed_cli_edges": [["ds.__main__", "ds.cli"]],
                                       "known_runtime_components": []})
        self.assertFalse(report["ok"])
        self.assertIn(["ds.cli", "ds.core"], report["eager_cycles"])
        self.assertIn(["ds.adapter", "ds.cli"], report["unexpected_cli_edges"])

    def test_cli_package_workflow_backedge_is_blocked_but_legacy_cli_shim_is_not(self):
        graph = self.graph({
            "__main__.py": "from .cli import main",
            "cli/__init__.py": "from .workflows import dispatch",
            "cli/workflows.py": "",
            "cli_workflows.py": "from .cli.workflows import dispatch",
            "domain.py": "def work():\n    from .cli.workflows import dispatch\n",
        })
        report = policy_report(graph, {"allowed_cli_edges": [["ds.__main__", "ds.cli"]],
                                       "known_runtime_components": []})
        self.assertFalse(report["ok"])
        self.assertIn(["ds.domain", "ds.cli.workflows"], report["unexpected_cli_edges"])
        self.assertNotIn(["ds.cli_workflows", "ds.cli.workflows"], report["unexpected_cli_edges"])

    def test_known_delayed_scc_is_diagnostic_and_can_shrink(self):
        graph = self.graph({
            "a.py": "from . import b",
            "b.py": "def run():\n    from . import a",
        })
        baseline = {"allowed_cli_edges": [], "known_runtime_components": [["ds.a", "ds.b", "ds.c"]]}
        report = policy_report(graph, baseline)
        self.assertTrue(report["ok"])
        self.assertEqual(report["new_runtime_components"], [])
        report = policy_report(graph, {"allowed_cli_edges": [], "known_runtime_components": []})
        self.assertTrue(report["ok"])
        self.assertEqual(report["new_runtime_components"], [["ds.a", "ds.b"]])
