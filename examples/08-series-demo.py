"""Emit three synthetic specifications for the series-audit example."""

from copy import deepcopy
import json
from pathlib import Path


def main() -> None:
    source = Path(__file__).with_name("07-layout.json")
    base = json.loads(source.read_text(encoding="utf-8"))
    wide = deepcopy(base)
    wide["goal"] = "从站台入口远看两人递伞，候车棚的纵向结构比表情更醒目。"
    wide["fields"]["composition"]["value"] = "用近处立柱框住轨道远端，两人小幅落在右下方，露出入口阴影"
    wide["fields"]["framing"]["value"] = "站台入口的远景，右下两人完整可见，顶部看见棚梁"
    wide["fields"]["camera.angle"]["value"] = "站棚入口高机位斜俯，沿轨道看向远端"
    wide["fields"]["camera.lens_mm"]["value"] = 28
    wide["fields"]["subjects.a.pose"]["value"] = "两人并肩；接伞者从前方回身伸手"
    wide["fields"]["subjects.b.pose"]["value"] = "落后半步，左手向前递出伞柄"
    wide["fields"]["depth"]["value"] = {
        "foreground": "入口立柱和斜投影",
        "midground": "右下方两人及相接的手",
        "background": "轨道向远处伸去",
    }
    anchors = wide["fields"]["layout"]["value"]["anchors"]
    for anchor, box in zip(anchors[:3], (
        [0.615, 0.450, 0.063, 0.115],
        [0.736, 0.438, 0.063, 0.118],
        [0.670, 0.578, 0.080, 0.116],
    )):
        anchor["box"] = box
    print(json.dumps({"scenes": [base, deepcopy(base), wide]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
