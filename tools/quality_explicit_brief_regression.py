"""Black-box CLI regression for the 16 explicitly reported brief examples.

This is not the missing full 42-brief suite or actual image validation.
Run separately from CI while known gaps are being fixed; exits nonzero on any
unmet contract. Preserve all failures and raw CLI JSON in the report.
"""
import argparse
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
# Direct script execution must resolve the checkout's shared JSON ingress.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CASES = {
    "waist_up": ("一位女生，海边，全身，腰高机位仰拍", 1, "腰高 placement + upward pitch"),
    "low_down": ("一位女生，海边，全身，低机位俯拍", 1, "low placement + downward pitch"),
    "low_level": ("一位女生，海边，全身，相机放低保持水平", 1, "low placement + level pitch"),
    "height_85": ("一位女生，海边，全身，人物画高八成五", 1, "held full-figure target 85% image height"),
    "lighthouse": ("以人物为主，一位女生在灯塔旁", 5, "all five deliverable candidates first read person"),
    "rembrandt": ("一位女生，窗边半身，伦勃朗光", 1, "author lighting admitted without score penalty"),
    "butterfly": ("一位女生，窗边半身，蝴蝶光", 1, "author lighting admitted without score penalty"),
    "left_light": ("一位女生，窗边半身，左侧光", 1, "author lighting admitted without score penalty"),
    "negative_fill": ("一位女生，窗边半身，负补光", 1, "author lighting admitted without score penalty"),
    "silhouette_soft": ("一位女生，窗边半身，剪影，正面柔光", 1, "explicit incompatibility, no delivery"),
    "butterfly_rembrandt": ("一位女生，窗边半身，蝴蝶光，伦勃朗光", 1, "explicit incompatibility, no delivery"),
    "bald_hair": ("一位光头女生，窗边半身，头发飘", 1, "explicit incompatibility, no delivery"),
    "back_rembrandt": ("一位女生，窗边半身，背对镜头，伦勃朗光", 1, "explicit incompatibility/visibility limit, no delivery"),
    "rembrandt_negative": ("一位女生，窗边半身，伦勃朗光，负补光", 1, "preserve facial key pattern, negative fill distinct"),
    "station": ("一位女生，车站", 1, "scene-relevant defaults differ from garden"),
    "garden": ("一位女生，花园", 1, "scene-relevant defaults differ from station"),
}
LIGHTS = {"rembrandt": "伦勃朗", "butterfly": "蝴蝶", "left_light": "左侧光", "negative_fill": "负补光"}
CONFLICTS = {
    "silhouette_soft": ("剪影", "柔光"),
    "butterfly_rembrandt": ("蝴蝶", "伦勃朗"),
    "bald_hair": ("光头", "头发"),
    "back_rembrandt": ("背", "伦勃朗"),
}


def text(value):
    return json.dumps(value, ensure_ascii=False)


def value(option, path):
    return option.get("scene", {}).get("fields", {}).get(path, {}).get("value")


def admitted(record):
    return record["exit"] == 0 and record["output"].get("delivery_status") == "ready" and bool(record["output"].get("options"))


def run_case(item):
    key, (brief, count, expected) = item
    cmd = [sys.executable, "-m", "ds", "create", brief, "--count", str(count), "--json"]
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return key, {"brief": brief, "count": count, "expectation": expected, "exit": None,
                     "output": {"error": "CLI timed out"}, "stderr": ""}
    try:
        output = json.loads(proc.stdout)
    except ValueError:
        output = {"unparsed_stdout": proc.stdout}
    return key, {"brief": brief, "count": count, "expectation": expected, "exit": proc.returncode,
                 "output": output, "stderr": proc.stderr}


def check(key, record, records):
    output = record["output"]
    options = output.get("options", [])
    if key in CONFLICTS:
        terms = CONFLICTS[key]
        # Merely failing parse (or a generic style-required message) is not
        # identification of the incompatibility that the author must resolve.
        diag = text({name: output.get(name) for name in ("error", "questions", "excluded")})
        reason = any(token in diag for token in ("冲突", "不兼容", "不相容", "不能同时", "不可同时",
                                                  "互斥", "不可见", "无法同时", "conflict", "incompatible"))
        return not admitted(record) and reason and all(token in diag for token in terms)
    if not admitted(record):
        return False
    if key in ("waist_up", "low_down", "low_level"):
        height, pitch = {"waist_up": (("腰",), ("仰拍", "向上")),
                         "low_down": (("低",), ("俯拍", "向下")),
                         "low_level": (("低",), ("平视", "水平"))}[key]
        return all(any(t in text(value(o, "camera.angle")) for t in height) and
                   any(t in text(value(o, "camera.angle")) for t in pitch) for o in options)
    if key == "height_85":
        return all(any(a.get("subject") and abs(a["box"][3] - .85) <= 1e-6
                       for a in (value(o, "layout") or {}).get("anchors", [])) for o in options)
    if key == "lighthouse":
        def read_person(o):
            rank = o.get("ranking", {}).get("decision", {})
            binding = rank.get("author_primary", {})
            layout = value(o, "layout") or {}
            first = next(iter(layout.get("attention", [])), None)
            return (rank.get("primary_read") in ("subject", "face", "person")
                    and binding.get("status") == "resolved"
                    and first == binding.get("anchor")
                    and any(a.get("id") == first and a.get("subject") for a in layout.get("anchors", [])))
        return len(options) == 5 and all(read_person(o) for o in options)
    if key in LIGHTS:
        def light_preserved(o):
            axis = o.get("ranking", {}).get("axes", {}).get("light_color", {})
            neutral = bool(axis) and (axis.get("score") == axis.get("max") or axis.get("excluded") is True)
            return LIGHTS[key] in text(value(o, "light")) and neutral
        return all(light_preserved(o) for o in options)
    if key == "rembrandt_negative":
        return all(all(term in text(value(o, "light")) for term in ("伦勃朗", "负补光"))
                   and "伦勃朗" in o.get("prompt", "") and "负补光" in o.get("prompt", "") for o in options)
    if key in ("station", "garden"):
        peer = records["garden" if key == "station" else "station"]
        if not admitted(peer):
            return False
        peer_option = peer["output"]["options"][0]
        def motion(o):
            return (value(o, "subjects.a.pose"), value(o, "subjects.a.gaze"))
        # This flags identical generic defaults, not a mandate to invent
        # action or gaze when neither has a scene-supported decision.
        return motion(options[0]) != motion(peer_option) or motion(options[0]) == (None, None)
    raise AssertionError(key)


def load_briefs(path):
    """Replay independent input, preserving the registered hard checks."""
    from ds.core.json_input import strict_json_loads
    raw = strict_json_loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not raw or set(raw)-set(CASES):
        raise ValueError("briefs must be a nonempty object keyed by known regression case IDs")
    if bool("station" in raw) != bool("garden" in raw):
        raise ValueError("station and garden compare real peer outputs and must be replayed together")
    cases = {}
    for key,row in raw.items():
        if (not isinstance(row,dict) or set(row)!={"brief","count"} or
                not isinstance(row["brief"],str) or not row["brief"].strip() or
                type(row["count"]) is not int or row["count"] != CASES[key][1]):
            raise ValueError(f"{key}: expected nonempty brief and registered candidate count")
        cases[key]=(row["brief"],row["count"],CASES[key][2])
    return cases


def compare_previous(report, previous):
    """Compare only identical brief/count contracts; never substitute old output."""
    if not isinstance(previous,dict) or not isinstance(previous.get("records"),dict):
        raise ValueError("previous must be a regression report with records")
    result = {}
    for key,row in report["records"].items():
        old = previous["records"].get(key)
        if (not isinstance(old,dict) or any(old.get(field)!=row[field] for field in ("brief","count","expectation"))
                or type(old.get("met")) is not bool):
            result[key]="not_comparable"
        elif old["met"] == row["met"]:
            result[key]="unchanged"
        else:
            result[key]="recovered" if row["met"] else "regressed"
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--briefs", type=Path, help="JSON object of known case IDs with brief/count")
    parser.add_argument("--previous", type=Path, help="prior report for same-input result comparison")
    args=parser.parse_args(argv)
    from ds.core.json_input import strict_json_loads
    try:
        cases=load_briefs(args.briefs) if args.briefs else CASES
        previous=strict_json_loads(args.previous.read_text(encoding="utf-8")) if args.previous else None
        if args.previous and (not isinstance(previous,dict) or not isinstance(previous.get("records"),dict)):
            raise ValueError("previous must be a regression report")
    except (OSError,ValueError) as error:
        parser.error(str(error))
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        records = dict(executor.map(run_case, cases.items()))
    for key, row in records.items():
        try:
            row["met"] = check(key, row, records)
        except (KeyError, AttributeError, TypeError, IndexError, ValueError) as error:
            row["met"] = False
            row["check_error"] = str(error)
    compiler_commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    passed = sum(row["met"] for row in records.values())
    report = {"scope": "actual_cli_specification_regression_not_image_quality",
              "compiler_commit": compiler_commit.stdout.strip() if compiler_commit.returncode == 0 else None,
              "case_count": len(records), "met": passed, "unmet": len(records) - passed, "records": records}
    if args.previous:
        report["previous_comparison"]=compare_previous(report,previous)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(passed != len(records))


if __name__ == "__main__":
    sys.exit(main())
