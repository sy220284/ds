"""Shared full-figure targets for visible layout prose and manual review."""
import re

# Never infer body size from a face, a prop or a partial crop.
def full_figure(anchor):
    return bool(anchor.get("subject") and anchor.get("keep", True) and (
        anchor["role"] in ("全身", "人物全身", "人物尺度标尺", "全身人物", "完整人物", "全身人像")
        or anchor["label"] in ("前部完整单人", "梯面上完整的单人轮廓", "完整单人", "人物全身")
    ))


def _scale(height):
    percent = f"{height * 100:.4g}%"
    if 0 < height <= .2:
        return f"人物仅占画高{percent}，画高约为身高的{1/height:.2g}倍。保持远景，勿拉近人物"
    return f"人物占画高{percent}，不放大裁切"


def figure_placement(box):
    x, y, width, height = box
    return (f"{_scale(height)}；身体中线距左边{(x+width/2)*100:.4g}%，"
            f"头顶和脚底分别距上边{y*100:.4g}%、{(y+height)*100:.4g}%，不计随身道具")


# A narrow literal fallback for existing single-person briefs without boxes.
_HEIGHT = re.compile(r"(?:^|[，。；])人物(?:从头到脚|全身)(?:只|约)?占画高\s*(\d{1,2}(?:\.\d+)?)\s*%(?=[，。；]|$)")


def literal_scale(framing):
    if isinstance(framing, str) and len(matches := _HEIGHT.findall(framing)) == 1:
        height = float(matches[0]) / 100
        if .01 <= height <= .2:
            return _scale(height)
    return None
