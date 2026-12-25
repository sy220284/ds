"""Offline intent decision benchmark. Writes JSON to stdout, never calls a backend."""
import json
import re
from collections import Counter

from ds.create import create_portraits
from ds.directions import list_directions

BRIEFS = (
    ("ordinary", "一位女生，场景：雨后街角", None, 4),
    ("emotion", "雨后的街角，一个女生回头微笑", None, 4),
    ("hair_gaze", "一位20岁女生，纯黑超长发空气刘海，场景：雨后街角，笑意刚起，看向路边店铺，竖幅4:5", None, 1),
    ("full_action", "一位女生，场景：公园，倒退着走，全身", None, 1),
    ("head_ratio", "一位女生，场景：公园，7.5头身，全身", None, 1),
    ("yawn", "一位女生，场景：窗边，哈欠打到一半", None, 1),
    ("environment", "一位女生，场景：海边，人物占画高5%", None, 1),
    ("explicit_crop", "在海边，一位女生，半身竖幅4:5", None, 1),
    ("landmark", "一位女生，场景：古镇石桥，回眸，夕阳逆光", None, 3),
)

def run():
    rows = []
    cases = [(f"direction:{d['id']}", BRIEFS[0][1], d["id"], 1) for d in list_directions()] + list(BRIEFS)
    for key, brief, direction, count in cases:
        try:
            result = create_portraits(brief, count=count, direction=direction)
            options = []
            for option in result["options"]:
                scene = option["scene"]
                fields = scene["fields"]
                anchors = fields.get("layout", {}).get("value", {}).get("anchors", [])
                box = next((a["box"] for a in anchors if a.get("subject")), None)
                options.append({"id": option["id"], "framing": fields.get("framing", {}).get("value"),
                                "ratio": fields.get("aspect_ratio", {}).get("value"), "box": box,
                                "prompt": option["prompt"], "fields": fields,
                                "ranking": option["ranking"]})
            rows.append({"id": key, "brief": brief, "status": result["status"],
                         "questions": result["questions"], "options": options,
                         "fact_receipt": result.get("fact_receipt")})
        except ValueError as exc:
            rows.append({"id": key, "brief": brief, "status": "blocked",
                         "error": {"code": getattr(exc, "code", type(exc).__name__), "message": str(exc)}})
    starts = [r["options"][0] for r in rows if r["id"].startswith("direction:") and r.get("options")]
    return {"scope": "offline_specs_not_images", "direction_first": {
        "count": len(starts), "center": sum(abs(o["box"][0] + o["box"][2]/2 - .5) < .05 for o in starts if o["box"]),
        "framing": dict(Counter(str(o["framing"]) for o in starts)),
        "percentage_rows": sum(bool(re.search(r"\d[%％]", o["prompt"])) for o in starts)
    }, "rows": rows}

if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2, allow_nan=False))
