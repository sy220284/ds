"""Observe explicit package import edges; gate eager cycles and CLI back-edges.

A function-local import is a real dependency, but not an initialization edge.
The graph intentionally does not infer arbitrary importlib calls or call cycles.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
from importlib.util import resolve_name
import json
from pathlib import Path
import random
import subprocess
import sys


def _module_name(package: Path, path: Path) -> str:
    parts = [package.name, *path.relative_to(package).with_suffix("").parts]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _type_guard(test: ast.expr) -> bool | None:
    """Recognize conventional direct typing.TYPE_CHECKING guards only."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        value = _type_guard(test.operand)
        return not value if value is not None else None
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and isinstance(test.value, ast.Name):
        if test.value.id == "typing" and test.attr == "TYPE_CHECKING":
            return True
    return None


def dependency_graph(package: Path) -> dict:
    package = Path(package)
    paths = sorted(package.rglob("*.py"))
    modules = {_module_name(package, path): path for path in paths}
    eager, delayed, type_only = set(), set(), set()

    for owner, path in modules.items():
        parent = owner if path.name == "__init__.py" else owner.rpartition(".")[0]

        def imports(node):
            if isinstance(node, ast.Import):
                return {alias.name for alias in node.names if alias.name in modules}
            if not isinstance(node, ast.ImportFrom):
                return set()
            try:
                origin = (resolve_name("." * node.level + (node.module or ""), parent)
                          if node.level else node.module)
            except (ImportError, ValueError):
                return set()  # normal import smoke diagnoses invalid relative imports
            if not origin:
                return set()
            targets = ({origin} if origin in modules and (origin != owner or node.module is not None)
                       else set())
            targets.update(f"{origin}.{alias.name}" for alias in node.names
                           if f"{origin}.{alias.name}" in modules)
            return targets

        def visit(node, *, local=False, checking=False):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                edges = type_only if checking else delayed if local else eager
                edges.update((owner, target) for target in imports(node))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                local = True
            if isinstance(node, ast.If) and (guard := _type_guard(node.test)) is not None:
                for statement in node.body:
                    visit(statement, local=local, checking=checking or guard)
                for statement in node.orelse:
                    visit(statement, local=local, checking=checking or not guard)
                return
            for child in ast.iter_child_nodes(node):
                visit(child, local=local, checking=checking)

        visit(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))

    return {"modules": sorted(modules), "eager": eager, "delayed": delayed,
            "runtime": eager | delayed, "type_only": type_only}


def cyclic_components(edges) -> list[list[str]]:
    """Tarjan strongly connected components, restricted to actual cycles."""
    adjacency = {}
    for source, target in edges:
        adjacency.setdefault(source, set()).add(target)
        adjacency.setdefault(target, set())
    indices, low, stack, active, components = {}, {}, [], set(), []

    def visit(node):
        indices[node] = low[node] = len(indices)
        stack.append(node)
        active.add(node)
        for target in sorted(adjacency[node]):
            if target not in indices:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in active:
                low[node] = min(low[node], indices[target])
        if low[node] == indices[node]:
            component = []
            while True:
                member = stack.pop()
                active.remove(member)
                component.append(member)
                if member == node:
                    break
            if len(component) > 1 or node in adjacency[node]:
                components.append(sorted(component))

    for node in sorted(adjacency):
        if node not in indices:
            visit(node)
    return sorted(components, key=lambda component: (-len(component), component))


def _cli_module(module: str) -> bool:
    # The package and all command-family adapters are still one CLI layer.
    # The compatibility module is part of that layer, not a domain exception.
    return module in {"ds.cli", "ds.cli_workflows"} or module.startswith("ds.cli.")


def policy_report(graph: dict, baseline: dict) -> dict:
    eager_cycles = cyclic_components(graph["eager"])
    runtime_components = cyclic_components(graph["runtime"])
    allowed = {tuple(edge) for edge in baseline["allowed_cli_edges"]}
    cli_edges = {(source, target) for source, target in graph["runtime"]
                 if _cli_module(target) and not _cli_module(source)}
    unexpected = sorted(cli_edges - allowed)
    known = [set(component) for component in baseline["known_runtime_components"]]
    new_runtime = [c for c in runtime_components if not any(set(c) <= allowed for allowed in known)]
    # Lazy SCC changes are reported, not treated as proven import-time failures.
    return {"ok": not eager_cycles and not unexpected,
            "modules": len(graph["modules"]),
            "eager_edges": len(graph["eager"]), "delayed_edges": len(graph["delayed"]),
            "runtime_edges": len(graph["runtime"]), "type_only_edges": len(graph["type_only"]),
            "eager_cycles": eager_cycles, "runtime_components": runtime_components,
            "new_runtime_components": new_runtime,
            "cli_edges": [list(edge) for edge in sorted(cli_edges)],
            "unexpected_cli_edges": [list(edge) for edge in unexpected]}


def import_smoke(root: Path, modules: list[str]) -> dict:
    """Import each module in an isolated interpreter and try fixed mixed orders."""
    def check(job):
        name, order = job
        snippet = "import importlib\nfor module in " + repr(order) + ":\n    importlib.import_module(module)"
        try:
            result = subprocess.run([sys.executable, "-B", "-c", snippet], cwd=root,
                                    capture_output=True, text=True, check=False, timeout=30)
            return None if result.returncode == 0 else {
                "case": name, "returncode": result.returncode, "error": result.stderr[-2000:]}
        except subprocess.TimeoutExpired:
            return {"case": name, "error": "import timed out"}
    jobs = [(module, [module]) for module in modules]
    for seed in (0, 13, 29, 97):
        order = list(modules)
        random.Random(seed).shuffle(order)
        jobs.append((f"order:{seed}", order))
    with ThreadPoolExecutor(max_workers=4) as pool:
        failures = [failure for failure in pool.map(check, jobs) if failure]
    return {"ok": not failures, "cases": len(jobs), "failures": failures}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    graph = dependency_graph(root / "ds")
    baseline = json.loads((root / "docs" / "import-baseline.json").read_text(encoding="utf-8"))
    report = policy_report(graph, baseline)
    if args.smoke:
        report["import_smoke"] = import_smoke(root, graph["modules"])
        report["ok"] = report["ok"] and report["import_smoke"]["ok"]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
