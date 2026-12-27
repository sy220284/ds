"""Frozen R21 author-fidelity baseline; text only, never invokes an image backend."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import time

import ds

from ds.create import create_portraits
from ds.workflow import WorkflowError
from ds.shot_semantics import frame_axes

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evaluation/semantic-briefs/r21-corpus.json"


def run():
    rows = []
    for case in json.loads(CASES.read_text()):
        start = time.monotonic()
        row = {"id": case["id"], "split": case["split"], "brief": case["brief"]}
        try:
            result = create_portraits(case["brief"], count=1)
            option = result["options"][0]
            fields = option["scene"]["fields"]
            scene = str(fields.get("scene", {}).get("value", ""))
            actors = "；".join(str(v["value"]) for k, v in fields.items()
                             if k.startswith("subjects.") and k.split(".")[-1] in
                             ("pose", "action", "expression", "head_pose", "gaze", "hand_gesture")
                             and v.get("value") is not None)
            expect = case["expect"]
            def value(path):
                return fields.get(path, {}).get("value")
            layout = value("layout") or {}
            figure = next((a for a in layout.get("anchors", []) if a.get("subject") == "a"), {})
            axes = frame_axes(value("framing"))
            checks = {
                "scene": expect["scene_contains"] in scene,
                "actor": expect.get("actor_contains", "") in actors,
                "ratio": value("aspect_ratio") == ("4:5" if case["id"] == "C002" else "9:16"),
                "body": bool(axes and axes.body == ("half" if case["id"] in ("C002","C010") else "full")),
                "figure_kept": figure.get("keep") is True,
            }
            # Strengthen checks on the frozen control rows, rather than
            # counting a quiet loss of an explicit requirement as ready.
            match case["id"]:
                case "C001":
                    checks["primary"] = layout.get("attention", [None])[0] == figure.get("id")
                case "C003":
                    checks["camera"] = all(t in str(value("camera.angle")) for t in ("低机位","镜头水平"))
                case "C004":
                    checks["camera"] = all(t in str(value("camera.angle")) for t in ("腰高","仰拍"))
                case "C005":
                    checks["light"] = "侧光" in str(value("light"))
                case "C006":
                    checks["composition"] = "对角线" in str(value("composition"))
                case "C007" | "C008":
                    checks["height"] = abs(figure.get("box", [0,0,0,0])[3] - .85) < 1e-9
                case "C009":
                    checks["negation"] = "不要回头" in str(value("negative"))
                case "C010":
                    checks["light"] = "伦勃朗光" in str(value("light"))
            if expect.get("actor_contains","").endswith("坐着"):
                checks["seated"] = figure.get("label") == "坐姿全身"
            row.update(status=result["delivery_status"], checks=checks,
                       scene=scene, actor=actors, questions=[q.get("text") for q in result["questions"]],
                       prompt=option["prompt"])
            row["ready_faithful"] = row["status"] == "ready" and all(row["checks"].values())
        except WorkflowError as exc:
            row.update(status="blocked", code=exc.code, ready_faithful=False)
        except Exception as exc:  # expose unexpected failure; never count it as ready
            row.update(status="exception", code=type(exc).__name__, message=str(exc), ready_faithful=False)
        row["elapsed_ms"] = round((time.monotonic() - start) * 1000)
        rows.append(row)
    by_split={split: {"count": len(group), "status": dict(Counter(r["status"] for r in group)),
                      "ready_faithful": sum(r["ready_faithful"] for r in group)}
              for split in ("development", "holdout", "all")
              if (group := [r for r in rows if split == "all" or r["split"] == split])}
    module_root = Path(ds.__file__).resolve().parents[1]
    return {"scope": "text_only_not_image_quality", "commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=module_root, text=True).strip(),
        "source_patch_sha256": __import__("hashlib").sha256(subprocess.check_output(
            ["git", "diff", "--", "ds"], cwd=module_root)).hexdigest(),
        "summary": by_split, "rows": rows}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
