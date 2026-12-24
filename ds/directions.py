"""Opt-in sets of compatible visual language, independent of identity and shot choices."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .workflow import WorkflowError

_DIRECTIONS = {
    "natural-snapshot": {
        "label": "真实生活抓拍",
        "fields": {
            "style": "真实生活摄影，保留日常抓拍的自然纹理，后期克制",
            "aesthetics": "真实动作与生活痕迹优先，装饰和特效不抢主体",
            "light": "沿用场景中可解释的自然光和环境反射，亮暗自然过渡",
            "palette": "物体本色为主，主色低到中饱和，少量局部色作强调",
        },
    },
    "natural-raw": {
        "label": "自然单反 RAW 感",
        "fields": {
            "style": "自然摄影，单反 RAW 直出般的层次，保留皮肤与真实表面细纹",
            "aesthetics": "自然细节优先，主体与环境明暗分离，不靠过度美颜和锐化",
            "light": "以场景可解释的主光塑形，暗部用柔和反射保留细节，亮部过渡平滑",
            "palette": "白平衡自然，基础物色稳定，冷暖对比只服务于构图焦点",
        },
    },
    "controlled-editorial": {
        "label": "精细商业摄影",
        "fields": {
            "style": "精细商业摄影，边缘与材质过渡受控，主体清楚，画面完整",
            "aesthetics": "视觉主次明确，用不同材质的反光差和细节密度表达质感",
            "light": "单一主光方向形成稳定明暗，使用克制的补光与分离光，高光保留细节",
            "palette": "主色和次色有明确面积分工，强调色集中在主体关键位置",
        },
    },
    "hard-light-low-key": {
        "label": "硬光低调摄影",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "硬光低调摄影，以清晰的明暗切面与真实表面反射建立体积",
            "aesthetics": "暗部大形保持完整，关键动作落在有限亮区，硬边与柔过渡各有层次",
            "light": "小面积主光形成边界清楚的投影，暗侧保留少量环境反射；主光位置随行动调度",
            "palette": "炭黑与深冷灰占大面，暖铜只占局部受光物件；有限亮区保持自然物色与可辨层次",
        },
    },
    "graphic-high-chroma": {
        "label": "高饱和图形插画",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "高饱和图形插画，用完整色块、明确轮廓与少量形内线条组织画面",
            "aesthetics": "先用大形和负形讲清动作，细节聚集在叙事焦点，边缘节奏有疏有密",
            "light": "明暗概括为统一方向的两至三级色面，投影跟随对象结构，不叠加摄影镜头炫光",
            "palette": "钴蓝为主色，朱红为次色，明黄作为小面积焦点；用少量纸白隔开高纯度色块",
            "material": "用哑光不透明色块区分布面与硬质表面：布边柔弯，硬物保留利落切角",
            "texture": "大色面保持平整；关键接触处只用少量轮廓转折、折线与短投影交代形体",
        },
    },
    "documentary-monochrome": {
        "label": "黑白纪实摄影",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "黑白纪实摄影，以可读的行动瞬间、灰阶与真实环境细节构成叙事",
            "aesthetics": "保留现场关系与使用痕迹，通过明度分离主体，颗粒只作细微表面而非装饰",
            "light": "沿用现场可解释的光向，关键动作处亮暗清楚，高光和阴影都保留层次",
            "palette": "纯黑白灰阶，无局部彩色或色调染色；相邻对象用明度和纹理区分",
        },
    },
    "eastern-ink-space": {
        "label": "东方留白水墨",
        "fixed_paths": ("style", "aesthetics", "palette"),
        "fields": {
            "style": "东方留白水墨，以笔锋转折、墨色浓淡、干湿渗化和纸面留白表现形体",
            "aesthetics": "实处交代行动，虚处连接空间；疏密、断续与负形形成节奏，留白不自动绑定人物位置",
            "light": "以墨阶和纸面亮部概括统一明暗关系，受光侧疏淡、背光侧凝聚，不套用摄影轮廓灯",
            "palette": "纸白与五阶墨色为主体，淡赭仅用于少量环境笔触；不自动添加印章、题字或彩色边框",
            "material": "吸墨纸面与水墨：墨色浓处积墨，浅处透出纸地，边缘保留自然渗化",
            "texture": "粗糙边缘点到即止地留干笔飞白，远面用一层淡洗，纸白不铺满颗粒",
        },
    },
}
_EXPANDED_DIRECTIONS = {
    "film-35mm": ("35mm 胶片现场", "胶片式自然摄影，保留细颗粒、柔和高光与真实镜头边缘", "让日常行动带有时间感和现场温度，成像痕迹服务材质而不掩盖表情", "保留自然物色，高光略暖、阴影轻微偏青，黑位不完全封死", "怀旧、亲近", "细颗粒、轻高光晕染与连续中间调；保护肤色和关键物件本色", "现场可解释光源，亮暗过渡连续，允许真实眩光但不遮挡主体"),
    "polaroid-memento": ("宝丽来纪念照", "即时成像纪念照，略低反差、柔边与不完美显影", "像被保存下来的生活片段，主体动作和关系比技术洁净更重要", "偏暖奶白、低饱和物色与轻微不均显影，不添加日期文字和相框", "怀旧、亲近", "轻微柔化、低黑位与局部显影色差；颗粒不覆盖关键表情", "柔和现场光，少量过曝只落在非关键亮部"),
    "summer-faded-film": ("褪色夏日胶片", "夏日胶片摄影，暖白高光、柔和暗部与轻褪色物色", "明亮但不艳俗，保留空气、汗水、布料和地面温度等夏日证据", "褪绿、浅青与奶黄为主，少量旧红作焦点，肤色自然", "怀旧、轻盈", "低反差中长调、细颗粒与轻暖高光，暗部仍有颜色", "高角度日光经环境反射柔化，高光保留层次"),
    "cinematic-teal-orange": ("青橙电影叙事", "现代电影摄影，以空间分区和光比组织青橙色彩，而非全幅双色滤镜", "冷环境与暖主体形成清楚关系，动作和物证先于调色被读到", "冷青蓝环境、暖橙肤色或实景光，保留混合区与中性物色", "戏剧性、紧张", "中低长调、受控黑位与柔和高光滚降，色彩倾向中等强度", "暖光有明确来源，冷区保留出入口和前后层次"),
    "noir-neon": ("霓虹黑色电影", "黑色电影与夜间霓虹摄影，硬边阴影、湿地反光和有限色光", "悬念来自被照亮的线索和看不清的关系，不用无信息纯黑堆气氛", "大面积深靛与炭黑，品红或青绿霓虹只占局部，物色在受光处仍可辨", "神秘、不安", "低长调、深黑位与受控高光，少量光晕只围绕真实高亮光源", "方向明确的实景光与招牌光，暗部保留通道和地面反射"),
    "symmetrical-pastel": ("柔色对称喜剧", "精细对称构图与柔色美术指导，人物动作略有舞台感但物理关系可信", "以秩序、重复和小幅破格制造轻快幽默，避免所有细节平均抢眼", "低饱和粉彩分区，奶白作间隔，单一小面积强调色落在叙事物件", "轻快、幽默", "高中调、柔和高光与均匀细腻表面，边缘清楚而不过锐", "柔和大面积主光与克制补光，阴影仍有方向"),
    "saturated-green-red": ("浓郁绿红电影", "浓郁电影色彩与浅层空间，绿色环境和红色物证互相衬托", "情绪强烈但主体关系保持可读，颜色承担记忆、欲望或不安而非装饰", "深绿、酒红与暖肤为主，保留少量中性暗部和真实反光", "怀旧、不安", "中低长调、饱和色集中在有光区域，黑位有色彩而非纯黑", "柔和定向光与局部实景灯，色温差异来自明确光源"),
    "flat-memphis": ("孟菲斯扁平图形", "扁平矢量插画，完整几何色块、清晰轮廓与有节制的装饰节奏", "大形先读、趣味来自少量破格，装饰不生成第二个故事", "明亮蓝黄粉与深色轮廓，纸白留白分隔色块，禁止无意义渐变", "轻快、幽默", "不使用摄影影调；以均匀色面、少量明度层级和清晰边缘组织", "明暗概括为少量统一色面，不模拟摄影高光"),
    "retro-screenprint-poster": ("复古丝网海报", "复古丝网印刷插画，有限色版、套色微差与可见纸面", "用有限色和强轮廓传达行动与时代感，保留纸张和不完美印刷证据", "旧红、靛蓝、土黄与纸本色，色版有限且不额外生成文字或商标", "怀旧、力量", "不使用摄影渐变；色版明度分开，颗粒只来自纸面与油墨", "以平涂色面和少量套印阴影概括光向"),
    "pixel-narrative": ("叙事像素画", "高可读像素插画，以有限色阶、像素簇和清楚轮廓表达场景", "在有限精度里保留动作、视线和叙事物证，避免把像素画等同于模糊", "有限色板，暗蓝、暖橙和少量亮黄按明度分层，不自动添加界面文字", "怀旧、轻快", "不使用连续摄影影调；像素簇形成明确明暗阶，不用抗锯齿糊掉结构", "光向以有限像素色阶和接触投影表达"),
    "low-poly-cinematic": ("低多边形电影场景", "低多边形三维插画，平面切面、简化几何和清楚空间尺度", "形体简化但空间和受力可信，用切面方向建立恢宏或孤独感", "低到中的饱和色，冷环境与暖焦点分区，切面保留细微明度差", "恢宏、孤独", "以切面明度和环境光遮蔽代替摄影颗粒，边缘保持几何清楚", "统一方向主光与柔和环境填充，接触阴影简洁明确"),
    "isometric-diorama": ("等距微缩剧场", "等距轴测三维微缩场景，清楚展示空间结构、路径与物件关系", "像可阅读的微型世界，主次由功能与尺度决定，不靠随机摆满小物", "柔和自然物色与有限强调色，背景简洁，物件颜色按功能分组", "轻快、亲近", "均匀柔和的环境光遮蔽、稳定中间调与干净边缘，无摄影色偏", "大面积柔光与轻微接触阴影，材质反光受控"),
    "dream-overexposed": ("柔亮过曝梦境", "高调梦幻摄影，轻透过曝、柔亮高光与少量清晰主体边缘", "轻盈来自亮场与连通留白，主体身份、接触和主要物证仍可读", "奶白、浅粉、淡青与少量自然肤色，避免全幅同亮度", "梦幻、空灵", "高短调、柔和高光晕染与轻颗粒，保留关键边缘和黑位锚点", "大面积方向光与反射补光，过曝只在非关键高光区"),
    "dream-mist-layers": ("薄雾层次梦境", "薄雾中的梦幻写实摄影，前后空气浓度不同，主体附近有清晰锚点", "梦幻来自逐渐隐去的空间和单一异常线索，不是整幅柔焦", "低饱和灰青、雾白与少量暖色锚点，暗部保留远近层次", "梦幻、神秘", "中长调、轻晕光与受控反差，近层纹理清晰、远层逐渐简化", "侧逆光穿过局部薄雾，有明确落点，光外空气较清"),
    "vaporwave-dream": ("蒸汽波超现实", "蒸汽波数字插画，几何网格、渐变天空与单一不合日常的物件关系", "怀旧数字感与孤独并存，视觉元素受控，不自动添加外语文字和品牌雕塑", "紫蓝、青绿与品红渐变，少量浅色网格和深色剪影保持层级", "超现实、怀旧", "平滑渐变与有限辉光，主体边缘清晰，颗粒只作少量数字纹理", "非写实的定向色光与清楚投影，避免全幅泛光"),
    "epic-widescreen": ("史诗宽银幕", "宽银幕史诗摄影，以前中远尺度、群体方向和巨大空间建立气势", "先读尺度与共同方向，再读核心人物行动，不用堆砌人群代替主次", "大地色、深冷灰与有限暖金高光，保留自然物色和空气色温变化", "恢宏、庄严", "中长调、完整黑白场和柔和高光滚降，远层反差逐渐降低", "有明确方向的低位日光或天光，体积光只在有介质处出现"),
}
for _identity, (_label, _style, _aesthetics, _palette, _mood, _grading, _light) in _EXPANDED_DIRECTIONS.items():
    _DIRECTIONS[_identity] = {
        "label": _label,
        "fixed_paths": ("style", "aesthetics", "palette", "mood", "grading"),
        "fields": {
            "style": _style, "aesthetics": _aesthetics, "palette": _palette,
            "mood": _mood, "grading": _grading, "light": _light,
        },
    }

# Only directions with explicit medium semantics are upgraded; photo presets
# and ambiguous mixed styles retain their original author-facing values.
for _identity in ("graphic-high-chroma", "eastern-ink-space", "flat-memphis",
                  "retro-screenprint-poster", "pixel-narrative", "vaporwave-dream",
                  "low-poly-cinematic", "isometric-diorama"):
    _style = _DIRECTIONS[_identity]["fields"]["style"]
    _DIRECTIONS[_identity]["fields"]["style"] = {
        "scope": "whole_frame",
        "render_medium": "3d" if _identity in ("low-poly-cinematic", "isometric-diorama") else "illustration",
        "description": _style,
    }
_DIRECTIONS["isometric-diorama"]["projection"] = "orthographic"

_FIXED = ("style", "aesthetics")


def list_directions() -> list[dict[str, Any]]:
    return [{"id": key, **deepcopy(item), "fixed_paths": list(item.get("fixed_paths", _FIXED))}
            for key, item in _DIRECTIONS.items()]


def apply_direction(brief: dict[str, Any]) -> dict[str, Any]:
    """Seed an explicitly selected direction without replacing authored surface choices."""
    if "direction" not in brief:
        return brief
    result = deepcopy(brief)
    identity = result.pop("direction")
    if not isinstance(identity, str) or identity not in _DIRECTIONS:
        raise WorkflowError("unknown_direction", "请选择 directions 中的预设 ID，或不填写 direction。", "direction")
    fields = result.setdefault("fields", {})
    policy = result.setdefault("coherence", {})
    if not isinstance(fields, dict) or not isinstance(policy, dict):
        raise WorkflowError("invalid_direction_input", "预设需要对象形式的 fields 和 coherence。", "direction")
    fixed = policy.setdefault("fixed", {})
    if not isinstance(fixed, dict):
        raise WorkflowError("invalid_direction_input", "风格基准 fixed 应为字段映射。", "coherence.fixed")
    fixed_paths = _DIRECTIONS[identity].get("fixed_paths", _FIXED)
    for path, value in _DIRECTIONS[identity]["fields"].items():
        existing = fields.get(path)
        if path in fixed_paths:
            if path in fields and (not isinstance(existing, dict) or existing.get("value") != value):
                raise WorkflowError("direction_field_conflict",
                                    "已指定的表现方向与预设不同；选择匹配预设或保留自定义方向，不自动混合。", path)
            if path in fixed and fixed[path] != value:
                raise WorkflowError("direction_field_conflict",
                                    "已有风格基准与所选预设不同；请保留一种明确方向。", path)
            fixed[path] = deepcopy(value)
        if path not in fields:
            fields[path] = {"value": deepcopy(value), "status": "specified", "source": f"direction:{identity}"}
    if model := _DIRECTIONS[identity].get("projection"):
        # Orthographic projection is a property of the chosen direction, not
        # a camera angle, framing, focal length or subject preset.
        entry = fields.get("focus")
        if entry is None:
            fields["focus"] = {"value": {"controls": {"projection": {"model": model}}},
                               "status": "specified", "source": f"direction:{identity}"}
        else:
            current = entry.get("value") if isinstance(entry, dict) else None
            value = deepcopy(current) if isinstance(current, dict) else {"description": current}
            controls = value.get("controls", {})
            previous = controls.get("projection") if isinstance(controls, dict) else None
            if (not isinstance(entry, dict) or entry.get("status") not in ("specified", "inherited", "variable")
                    or not isinstance(controls, dict)
                    or (previous is not None and (not isinstance(previous, dict) or previous.get("model") != model))
                    or ((entry.get("locked") or "focus" in fixed) and previous is None)):
                raise WorkflowError("direction_field_conflict", "等距方向需要一致的正交投影；请明确调整已有焦点/投影声明。", "focus")
            controls["projection"] = {**(previous or {}), "model": model}
            value["controls"] = controls
            fields["focus"] = {**entry, "value": value}
    return result
