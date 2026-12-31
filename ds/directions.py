"""Opt-in sets of compatible visual language, independent of identity and shot choices."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
import re

from .workflow import WorkflowError
from .palette_relations import DEFAULT_NATURAL_PALETTE

_DIRECTIONS = {
    "natural-snapshot": {
        "label": "真实生活抓拍",
        "fields": {
            "style": "真实生活摄影，保留日常抓拍的自然纹理，后期克制",
            "aesthetics": "真实动作与生活痕迹优先，装饰和特效不抢主体",
            "light": "沿用场景中可解释的自然光和环境反射，亮暗自然过渡",
            "palette": DEFAULT_NATURAL_PALETTE,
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
    "polaroid-memento": ("即时成像质感（无相纸边框）", "即时成像纪念照，略低反差、柔边与不完美显影", "像被保存下来的生活片段，主体动作和关系比技术洁净更重要", "偏暖奶白、低饱和物色与轻微不均显影，不添加日期文字和相框", "怀旧、亲近", "轻微柔化、低黑位与局部显影色差；颗粒不覆盖关键表情", "柔和现场光，少量过曝只落在非关键亮部"),
    "polaroid-framed": ("宝丽来相纸成品（带白边）", "即时成像相纸成品，画面四周保留白色相纸边，下方白边较宽；影像内自然显影", "保留私人纪念照片的亲近感，白色外边与影像明确分开", "偏暖奶白、低饱和物色与轻微不均显影，白色相纸边清楚，不添加日期或文字", "怀旧、亲近", "柔和高光与轻微显影色差，不遮挡人物神情", "柔和现场光，保留关键神情和自然亮暗"),
    "summer-faded-film": ("褪色夏日胶片", "夏日胶片摄影，暖白高光、柔和暗部与轻褪色物色", "明亮但不艳俗，保留空气、已有布料和地面温度等夏日证据", "褪绿、浅青与奶黄为主，少量旧红作焦点，保留已有自然物色", "怀旧、轻盈", "低反差中长调、细颗粒与轻暖高光，暗部仍有颜色", "高角度日光经环境反射柔化，高光保留层次"),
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


# A direction owns expressive decisions, not a time, weather, physical
# emitter, visible crowd or first-read target. Keep the original exact rows
# for migration/switch ownership only. Never silently rewrite authored or
# protected rows when opening an older scene.
_SCENE_SAFE_FIELDS = {
    "noir-neon": {
        "style": "黑色电影摄影，深色大形、清晰轮廓和有限高亮色块建立鲜明对比；保留既有光源的阴影软硬",
        "palette": "深靛与炭黑的明暗基调，品红或青绿作为小面积色调强调，保留既有物色；不把色调解释为新增光源",
        "light": "依据已声明的光源与时段安排明暗和有限亮区；只有既有光源能形成且作者未排除硬边阴影时才保留硬边；已有明确色光才在实际受光面表现其光色，已有反射面才保留可解释反光",
    },
    "epic-widescreen": {
        "style": "宽银幕史诗摄影，用画内既有形体的轮廓、明暗节奏和可见尺度对照建立气势",
        "aesthetics": "尊重已指定的首读对象、人物尺度与裁切，以可见形体的大小、方向和明暗对比强化主次；不为气势改变景别或新增群体",
        "grading": "中长调、完整黑白场和柔和高光滚降；在已有可见远层时逐渐降低其反差",
        "light": "沿用已声明时段与可解释主光，以清楚的受光切面和暗部层次建立厚重体积感；有明确介质和光源才表现体积光",
    },
}
_LEGACY_SCENE_FIELDS = {
    identity: {path: deepcopy(_DIRECTIONS[identity]["fields"][path]) for path in replacements}
    for identity, replacements in _SCENE_SAFE_FIELDS.items()
}
for _identity, _replacements in _SCENE_SAFE_FIELDS.items():
    _DIRECTIONS[_identity]["fields"].update(_replacements)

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
_DIRECTIONS["epic-widescreen"]["format"] = {"default_ratio":"16:9","minimum_width_height":1.5}
_DIRECTIONS["symmetrical-pastel"]["format"] = {"solo_axis":"center"}
_DIRECTIONS["polaroid-framed"]["format"] = {"presentation":"white_print_border"}
_DIRECTIONS["polaroid-memento"]["format"] = {"presentation":"image_only"}


# A stylized but physically plausible CG portrait is an explicit medium,
# not an assertion that a particular rendering engine or camera produced it.
# Do not fix palette, grading or light: these are independent author choices.
_DIRECTIONS["cinematic-realistic-cg"] = {
    "label": "轻写实三维电影肖像",
    "fixed_paths": ("style",),
    "fields": {
        "style": {"scope": "whole_frame", "render_medium": "3d",
                  "description": "轻写实三维电影人像，摄影式空间和清楚五官，保留真实比例、微表面粗糙度及局部透光；不等同于实拍摄影"},
        "aesthetics": "用原有主光和形体起伏建立真实体积，可见眼睛与已声明手势保持清楚，现有材质各有物理可解释的反光与纹理；不统一磨皮或泛光、不新增装饰物",
    },
}


# Visual-only presets deliberately own no venue, pose, prop or decoration.
_DIRECTIONS.update({
    "soft-side-light": {
        "label":"柔和侧光肖像",
        "fields":{
            "style":"自然摄影，柔和侧向光塑造清晰轮廓和细腻表面质感",
            "aesthetics":"保留自然神情及真实结构，侧光渐变引导视觉焦点",
            "light":"方向明确的大面积柔光从侧面照亮可见受光面，另一侧保持柔和阴影；使用现场可解释的反射补光",
            "palette":"自然物色和柔和冷暖过渡，避免统一色偏",
        },
    },
    "direct-flash":{
        "label":"近轴直闪摄影",
        "fields":{
            "style":"直闪数码摄影，清晰的边缘、短促的高光和真实材质反射",
            "aesthetics":"画内主体成为明确视觉焦点，保留现场层次",
            "light":"靠近镜头轴线的短促直接闪光照亮朝向镜头的可见表面，后方形成方向一致的阴影；环境光保留空间",
            "palette":"中性闪光保持物色，环境色与主体明度分离",
        },
    },
    "high-key":{
        "label":"通透高调摄影",
        "fields":{
            "style":"高调摄影，柔亮但保留关键轮廓与材质，亮部过渡细腻",
            "aesthetics":"明亮的大形建立统一秩序，控制不必要细节",
            "light":"大面积柔光与可解释的环境反射，保留浅阴影的层次",
            "palette":"明亮低到中等饱和色，保留原物色和局部明暗结构",
        },
    },
})
DIRECTION_ALIASES = {
    "context-candid":"natural-snapshot","window-intimate":"soft-side-light",
    "sculptural-editorial":"hard-light-low-key","high-key-copyspace":"high-key",
    "reflective-packshot":"controlled-editorial","direct-flash-snapshot":"direct-flash",
    "blue-hour-reflection":"noir-neon","monochrome-graphic":"documentary-monochrome",
    "limited-ink-poster":"retro-screenprint-poster",
}


# Composition priors are soft editorial preferences, not source facts.
# Each is grounded in the direction's existing visual-language contract.
_SHOT_PRIORS = {
    "natural-snapshot": ("waist", "side", "日常神情与环境留白"),
    "natural-raw": ("waist", "side", "真实表面与主体背景分离"),
    "controlled-editorial": ("portrait", "center", "完整人物与稳定视觉轴"),
    "hard-light-low-key": ("face", "side", "有限亮区与面部明暗切面"),
    "graphic-high-chroma": ("portrait", "side", "轮廓、负形和完整色块"),
    "documentary-monochrome": ("envfull", "side", "人物与现场关系"),
    "eastern-ink-space": ("environment", "side", "实虚空间和大片纸白"),
    "film-35mm": ("envfull", "side", "现场感与可读行动"),
    "polaroid-memento": ("waist", "center", "亲近的纪念肖像"),
    "polaroid-framed": ("waist", "center", "相纸框内的亲近纪念肖像"),
    "summer-faded-film": ("envfull", "side", "夏日环境与自然行动"),
    "cinematic-teal-orange": ("envfull", "side", "多层空间与色温分离"),
    "noir-neon": ("portrait", "side", "有限亮区与暗部留白"),
    "symmetrical-pastel": ("waist", "center", "中轴秩序与柔色重复"),
    "saturated-green-red": ("waist", "side", "色块对照与单一强调"),
    "flat-memphis": ("portrait", "center", "明确轮廓和几何色块"),
    "retro-screenprint-poster": ("portrait", "center", "版画大形与稳定图形主体"),
    "pixel-narrative": ("environment", "side", "空间叙事与清楚像素形状"),
    "low-poly-cinematic": ("environment", "side", "低面数空间与体积层次"),
    "isometric-diorama": ("high", "side", "等距展开地面和空间"),
    "dream-overexposed": ("face", "side", "柔亮高光和局部情绪"),
    "dream-mist-layers": ("environment", "side", "层叠空间和空气透视"),
    "vaporwave-dream": ("environment", "center", "几何网格与纵深"),
    "epic-widescreen": ("environment", "side", "宏大环境和人物尺度"),
}


def direction_shot_prior(identity: str | None) -> dict[str, str] | None:
    if identity is None or identity not in _SHOT_PRIORS:
        return None
    family, placement, reason = _SHOT_PRIORS[identity]
    return {"family": family, "placement": placement, "reason": reason}

_FIXED = ("style", "aesthetics")


def _direction_writes(identity: str) -> dict[str, dict]:
    """One registry for the possible writes, their conditions and retirement.

    Values are potential defaults for an applicable brief, not a promise to
    edit an already authored field. Whole-row defaults can be retired only
    when their exact generated records remain. A frame ratio, once selected,
    is geometry and must survive a style-only switch.
    """
    preset = _DIRECTIONS[identity]
    fixed_paths = preset.get("fixed_paths", _FIXED)
    writes = {
        path: {"value": value, "mode": "default_if_missing", "fixed": path in fixed_paths,
               "retire_on_switch": True}
        for path, value in preset["fields"].items()
    }
    if ratio := direction_default_ratio(identity):
        writes["aspect_ratio"] = {"value": ratio, "mode": "wide_ratio_default",
                                  "fixed": False, "retire_on_switch": False}
    if model := preset.get("projection"):
        writes["focus"] = {"value": {"controls": {"projection": {"model": model}}},
                           "mode": "merge_projection", "fixed": False, "retire_on_switch": True}
    return writes


def list_directions(*, include_writes: bool = False) -> list[dict[str, Any]]:
    """Keep the original directory stable; expose conditional writes on demand."""
    return [{"id": key, **deepcopy(item), "fixed_paths": list(item.get("fixed_paths", _FIXED)),
             # Ordinary default values already appear in fields. Keep the
             # write index concise; only special defaults need another value.
             **({"writes": {path: deepcopy({k: v for k, v in write.items()
                                            if k != "value" or write["mode"] != "default_if_missing"})
                            for path, write in _direction_writes(key).items()}} if include_writes else {})}
            for key, item in _DIRECTIONS.items()]


def direction_default_ratio(identity: str | None) -> str | None:
    return _DIRECTIONS.get(identity, {}).get("format", {}).get("default_ratio") if isinstance(identity,str) else None


def _wide_ratio(value):
    match = re.fullmatch(r"([1-9]\d{0,5}):([1-9]\d{0,5})", value) if isinstance(value,str) else None
    return bool(match and int(match[1]) / int(match[2]) >= 1.5)

def _direction_value_matches(identity, path, value):
    if value == _DIRECTIONS[identity]["fields"].get(path):
        return True
    legacy = _LEGACY_SCENE_FIELDS.get(identity, {})
    return path in legacy and value == legacy[path]


def _legacy_scene_claims(fields):
    """Exact source and old value identify outdated generated scene claims.

    A free label or a user-modified value is not permission to retire it.
    Other authored facts belong to their own scene validation contracts.
    """
    for identity, legacy in _LEGACY_SCENE_FIELDS.items():
        for path, value in legacy.items():
            row = fields.get(path, {})
            if (isinstance(row, dict) and row.get("source") == f"direction:{identity}"
                    and row.get("status") in ("specified", "inherited", "variable")
                    and row.get("value") == value):
                yield path


def _selected_direction(fields: dict) -> str | None:
    """A free source label or a stale value is not direction ownership."""
    style = fields.get("style", {})
    source = style.get("source")
    if not isinstance(source, str) or not source.startswith("direction:"):
        return None
    identity = source.removeprefix("direction:")
    if (identity in _DIRECTIONS and style.get("status") in ("specified", "inherited", "variable")
            and _direction_value_matches(identity, "style", style.get("value"))):
        return identity
    return None


def _portrait_direction_unavailable(brief, identity):
    """An explicit actorless brief cannot create a character just to fit a portrait direction."""
    if identity != "cinematic-realistic-cg" or brief.get("profile") not in ("product", "scene"):
        return False
    from .actor_applicability import scene_actor_ids
    fields = brief.get("fields", {})
    if not isinstance(fields, dict):
        return False  # existing input validator reports malformed fields
    return not (brief.get("subjects") or scene_actor_ids({"fields": fields}))


def direction_format_issues(scene):
    """Strict format requirements only for a direction with explicit provenance."""
    fields = scene.get("fields", {})
    identity = _selected_direction(fields)
    form = _DIRECTIONS.get(identity, {}).get("format", {})
    issues = []
    def add(code, path, message):
        issues.append({"severity":"error","code":code,"path":path,"message":message})
    for path in _legacy_scene_claims(fields):
        add("DIRECTION_LEGACY_SCENE_CLAIM", path,
            "旧方向默认值包含未经场景绑定的时段、光源或首读尺度。请明确 switch-direction 重新选择方向，或 revise 保留真实作者事实；不自动重写。")
    if _portrait_direction_unavailable(scene, identity):
        add("DIRECTION_PORTRAIT_REQUIRED","style","轻写实三维电影肖像须有既有人物；不会为无人场景新增人物。")
    ratio = fields.get("aspect_ratio",{}).get("value")
    if form.get("minimum_width_height") and ratio is not None and not _wide_ratio(ratio):
        add("DIRECTION_FORMAT_CONFLICT","aspect_ratio","史诗宽银幕版式须横向宽画幅（如16:9、2.39:1的整数比例表示）；如需竖幅，可选电影色调方向，不会覆盖明确画幅。")
    if form.get("solo_axis") == "center":
        layout = fields.get("layout",{}).get("value")
        anchors = [a for a in layout.get("anchors",[]) if a.get("subject")] if isinstance(layout,dict) else []
        if len(anchors) == 1:
            x, _, w, _ = anchors[0]["box"]
            if abs(x+w/2-.5) > .03:
                add("DIRECTION_SYMMETRY_CONFLICT","layout","柔色对称方向要求单人落在中轴；若需要偏轴，可改用其它柔色方向。")
        if fields.get("composition",{}).get("value") in ("三分构图","三分法"):
            add("DIRECTION_SYMMETRY_CONFLICT","composition","明确三分偏轴与单人中轴对称版式冲突。")
    if form.get("presentation") == "white_print_border":
        neg = fields.get("negative",{}).get("value")
        if isinstance(neg,str) and re.search(r"无边框|不要边框|不要白边|不添加(?:相框|边框|白边)",neg):
            add("DIRECTION_BORDER_CONFLICT","negative","带白边相纸版式与明确禁止边框冲突；请选择无边框即时成像质感。")
    return issues


def apply_direction(brief: dict[str, Any]) -> dict[str, Any]:
    """Seed an explicitly selected direction without replacing authored surface choices."""
    if "direction" not in brief:
        return brief
    result = deepcopy(brief)
    identity = result.pop("direction")
    if not isinstance(identity, str) or identity not in _DIRECTIONS:
        raise WorkflowError("unknown_direction", "请选择 directions 中的预设 ID，或不填写 direction。", "direction")
    if _portrait_direction_unavailable(result, identity):
        raise WorkflowError("direction_portrait_required","轻写实三维电影肖像须有既有人物；无人场景请选择适合物件或空间的三维方向。","direction")
    fields = result.setdefault("fields", {})
    policy = result.setdefault("coherence", {})
    if not isinstance(fields, dict) or not isinstance(policy, dict):
        raise WorkflowError("invalid_direction_input", "预设需要对象形式的 fields 和 coherence。", "direction")
    fixed = policy.setdefault("fixed", {})
    if not isinstance(fixed, dict):
        raise WorkflowError("invalid_direction_input", "风格基准 fixed 应为字段映射。", "coherence.fixed")
    writes = _direction_writes(identity)
    ratio_write = writes.get("aspect_ratio")
    if ratio_write and ratio_write["mode"] == "wide_ratio_default":
        default_ratio = ratio_write["value"]
        ratio = fields.get("aspect_ratio")
        if ratio is None and "aspect_ratio" not in result.get("prepare", []):
            fields["aspect_ratio"] = {"status":"specified","value":default_ratio,"source":f"direction:{identity}"}
        elif not isinstance(ratio,dict) or not _wide_ratio(ratio.get("value")):
            raise WorkflowError("direction_format_conflict","史诗宽银幕需要横向宽画幅；保留明确竖幅请改选电影色调方向。","aspect_ratio")
    for path, write in writes.items():
        if write["mode"] != "default_if_missing":
            continue
        value = write["value"]
        existing = fields.get(path)
        if write["fixed"]:
            if path in fields and (not isinstance(existing, dict) or existing.get("value") != value):
                raise WorkflowError("direction_field_conflict",
                                    "已指定的表现方向与预设不同；选择匹配预设或保留自定义方向，不自动混合。", path)
            if path in fixed and fixed[path] != value:
                raise WorkflowError("direction_field_conflict",
                                    "已有风格基准与所选预设不同；请保留一种明确方向。", path)
            fixed[path] = deepcopy(value)
        if path not in fields:
            fields[path] = {"value": deepcopy(value), "status": "specified", "source": f"direction:{identity}"}
    projection_write = writes.get("focus")
    if projection_write and projection_write["mode"] == "merge_projection":
        model = projection_write["value"]["controls"]["projection"]["model"]
        # Orthographic projection is a property of the chosen direction, not
        # a camera angle, framing, focal length or subject preset.
        entry = fields.get("focus")
        if entry is None:
            fields["focus"] = {"value": deepcopy(projection_write["value"]),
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

def switch_direction(scene: dict[str, Any], identity: str) -> dict:
    """Explicitly retire only a previous direction's unchanged, unlocked rows."""
    from .validation.scene_validation import validate_scene
    from .compiler import compile_scene
    from .frame_coordination import require_coordination
    report = validate_scene(scene)
    if any(i["severity"] == "error" and not i["code"].startswith("DIRECTION_") for i in report["issues"]):
        raise WorkflowError("direction_switch_source", "先修正来源规格。", "scene")
    previous = _selected_direction(scene["fields"])
    if previous is None:
        raise WorkflowError("direction_switch_source","仅能显式切换有来源且样式仍匹配的已选方向；自定义风格请明确修订。","style")
    if previous == identity and not list(_legacy_scene_claims(scene["fields"])):
        return {"status":"unchanged","scene":deepcopy(scene),"from":previous,"to":identity,
                "retired":[],"review_required":[]}
    source = f"direction:{previous}"
    candidate = deepcopy(scene)
    fields = candidate["fields"]
    fixed = candidate.get("coherence",{}).get("fixed",{})
    from .visual_locks import direct_lock_owner
    retired = []
    review_required = []
    for path, write in _direction_writes(previous).items():
        if not write["retire_on_switch"]:
            continue  # A style change is not permission to undo current geometry.
        row = fields.get(path,{})
        old = write["value"]
        if write["mode"] == "default_if_missing":
            # The previous exact generated version is equally owned, but
            # compare against that version's own fixed value when retiring.
            exact_value = _direction_value_matches(previous, path, row.get("value"))
            if exact_value:
                old = row["value"]
        else:
            exact_value = row.get("value") == old
        exact = (row.get("source") == source and row.get("status") == "specified"
                 and exact_value)
        if write["mode"] == "merge_projection":
            # A projection may have been added into an author-owned focus.
            # Legacy records lack leaf-level ownership: only retire an exact,
            # standalone generated row, never an authored/mixed/locked one.
            if exact and direct_lock_owner(scene, path) is None:
                del fields[path]
                retired.append(path)
                continue
            value = row.get("value")
            controls = value.get("controls", {}) if isinstance(value, dict) else {}
            projection = controls.get("projection", {}) if isinstance(controls, dict) else {}
            if (isinstance(projection, dict)
                    and projection.get("model") == old["controls"]["projection"]["model"]):
                review_required.append({
                    "code": "DIRECTION_PROJECTION_REVIEW_REQUIRED", "path": path,
                    "message": "保留作者已有、改写或受保护的投影。旧方向的投影仍在焦点中；"
                               "请明确核对是否继续使用，需修改时通过 revise 修订焦点，不自动解除锁定。",
                })
            continue
        if not exact:
            continue
        if row.get("locked"):
            raise WorkflowError("direction_switch_locked","所选风格字段另有作者锁，请通过明确的编辑解锁。",path)
        if path in fixed:
            # Only fields that the preset itself fixes carry the intrinsic
            # direction lock; any other fixed value is an author constraint,
            # even when it happens to equal the previous preset default.
            if not write["fixed"]:
                continue
            if fixed[path] != old:
                raise WorkflowError("direction_switch_locked","保留作者的不同固定值。",path)
            del fixed[path]
        del fields[path]
        retired.append(path)
    # Explicit projection, geometry, authored light and explicit delivery
    # remain untouched. Incompatible new directions fail instead of reframe.
    candidate = apply_direction({**candidate,"direction":identity})
    checked = require_coordination(compile_scene(candidate, delivery=True))
    if not checked["ok"]:
        raise WorkflowError("direction_switch_conflict","新方向与当前完整规格不相容；请先明确修订相关字段。","style",
                            details={"issues":checked["issues"]})
    return {"status":"applied_spec","scene":candidate,"from":previous,"to":identity,
            "retired":retired,"review_required":review_required,"actual_image":"not_inspected"}
