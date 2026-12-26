"""Bounded, scene-grounded design proposals, not observations or new scene facts."""
from __future__ import annotations

import re
from .core.literal_text import _unquoted_characters

# A primary spatial cue and two crop-compatible lighting variants per scene.
# No weather, new objects, technical lighting ratios or time are inferred.
_EFFECTS = {
    "night": (
        r"深夜|凌晨|半夜|午夜|雨夜|夜里|夜间|夜晚|夜景|夜色|入夜",
        "以近处人物与远处灯光的大小和亮暗差建立夜景纵深，远层亮点避开人物头部轮廓。",
        "利用夜间环境亮区形成侧前方光线，面颊受光侧可辨，背光面保留深色层次，远处灯光不与脸部重合。",
        "以夜间环境亮区映出人物轮廓，近远亮点有层次，远处灯光不淹没主体。",
        2 / 3, False),
    "night_shop": (
        r"便利店|小卖部|店铺|商店",
        "利用店门附近已有亮区与外部暗区建立空间；若有其他灯点，让它们与人物头部轮廓错开。",
        "选现场已有的店铺或夜间亮区作为受光来源，面颊和阴影侧保留层次；没有可用亮源时不补造灯具。",
        "利用已有店门附近亮区与外部暗区的明暗分隔人物轮廓；若无明确亮源，不假定远处灯点或日光。",
        2 / 3, False),
    "rainstreet": (
        r"雨后",
        "利用雨后街景中可见的地面反射与通道方向组织纵深，人物与反光亮区错位。",
        "雨后环境的开敞天光从侧面塑形，人物与暗处街景分开，地面反射作为低处光亮层次。",
        "开敞天光与地面环境反射形成上下层次，人物轮廓避开地面亮形。",
        1 / 3, False),
    "coast": (
        r"海边|海岸|沙滩|海滨",
        "以海岸线与海天层次展开空间，人物轮廓避开海天交界的切线，背景保留连续的水面与天空。",
        "侧向天光照亮人物受光侧，另一侧保留柔和暗部，海面与人物轮廓的明暗错开。",
        "侧向天光照亮人物轮廓，海面与天空保留不同明度层次，人物不被明亮水面吞没。",
        2 / 3, False),
    "roof": (
        r"天台|楼顶|屋顶|观景台",
        "以场地边缘和远处开阔环境建立近远层次，人物旁保留向外延展的空间，边缘线避开头部。",
        "斜向开阔天光在人物受光面与暗面之间形成清晰过渡，远处亮区不压住人物轮廓。",
        "斜向开阔天光分出近处场地和远处环境的明暗层次，人物与背景轮廓分离。",
        1 / 3, False),
    "garden": (
        r"公园|森林|竹林|林间|花园|园林|花径",
        "用近远植被的层次围出主读区域，人物与背景枝叶错位，保留可辨认的环境纵深。",
        "从植被间可利用的侧向环境光塑形，人物受光侧清楚，背景植被形成较暗的深浅色层。",
        "选择有方向的环境天光，近远植被的受光面与暗面交替，人物所在层次清楚。",
        1 / 3, False),
    "window": (
        r"窗边|窗畔|窗前|落地窗",
        "以窗面与室内空间的交界形成框景和深浅层次，人物轮廓避开窗框切线。",
        "窗光从人物侧前方进入，受光面到背光面的色阶自然变化，室内暗面仍有细节。",
        "窗光在窗面与室内之间形成方向明确的亮暗分区，人物轮廓和室内空间可辨。",
        2 / 3, False),
    "street": (
        r"街角|街道|街巷|车站|站台|巷口",
        "沿街道或通道的既有方向组织纵深，人物避开背景线条与轮廓的相切。",
        "选择来自开敞方向的侧光，受光面与街景暗面错开，背景亮部保留结构。",
        "沿街景既有的明暗分区形成纵深，人物轮廓在受光与阴影交界附近清楚可辨。",
        1 / 3, False),
    "architecture": (
        r"鸟居|柱廊|拱廊|长廊|建筑走廊|玻璃大厅|美术馆|寺庙",
        "让现有建筑结构的重复、框景或透视线成为主轴，前后结构连续，人物落在清楚的空间节点。",
        "以有方向的环境光塑造建筑与人物的受光面，保留明暗切面和柔和反射，脸部可辨。",
        "让建筑结构的受光面与阴影区沿透视方向形成明暗节奏，人物轮廓落在清晰的亮暗交界。",
        .5, True),
    "bridge": (
        r"石桥|古桥|拱桥|木桥|廊桥|桥上",
        "利用桥身的连续边缘组织纵深，人物与桥线错位，保留桥与周围真实环境的关系。",
        "利用桥边可解释的环境光塑造面颊，桥身的明暗与人物轮廓错开。",
        "有方向的环境光沿桥身形成连续明暗，人物落在轮廓可辨的空间节点。",
        2 / 3, True),
    "stairs": (
        r"楼梯|旋梯|台阶|坡道",
        "把已可见的连续阶面或通路从近处延伸到中景，人物与边缘错位，脚下留出可辨的支撑空间。",
        "选现有侧向环境光塑造人物与近处阶面，阴影不淹没轮廓。",
        "让连续阶面在已有环境光下形成有方向的明暗节奏，人物站位与阶面边线分离。",
        .5, True),
    "snow": (
        r"雪地",
        "保留雪地近处纹理与远处连续亮面，用明暗差显出距离和接地关系。",
        "使用现有环境光及雪面的自然反射，面部和衣物亮部有层次，暗侧仍可辨。",
        "雪地的亮面不吞没人物轮廓，脚下接触影与远处雪面明度有差别。",
        1 / 3, False),
    "mountain": (
        r"山野|雪山|山峰",
        "保留已命名地形的前后起伏与远近尺度，人物与地形边缘错开。",
        "选择开敞方向的侧光，人物受光侧与地形暗部错开。",
        "让地形受光面与背光面形成大块明暗，人物保留清楚的轮廓和脚下支撑空间。",
        2 / 3, True),
    "canyon": (
        r"峡谷|山谷|狭缝岩壁|砂岩峡谷",
        "利用已有地形的曲线与高低变化呈现纵深和尺度，人物落在开阔空间，不与地形边缘相切。",
        "选择从开敞方向来的侧向环境光，让岩壁和人物产生分明的受光与背光层次。",
        "选择有方向的环境天光，地形受光面与阴影面形成大块明暗，人物轮廓与岩壁错开。",
        2 / 3, True),
}

# The named-anchor target comes from the actual proposed layout, not focal
# length or an assumed photograph.  Light variants are qualitative and
# contain a direction, receiver, shadow region and visible separation goal.
_LANDMARK_LIGHTS = {
    "environment": "选现场已有的斜侧环境光，让地标受光面和阴面保有大块层次；人物所在位置与背后的明暗区域错开，地标轮廓不被亮面吞没。",
    "balanced": "选现场已有的侧向环境光，让人物肩线和衣料受光面清楚，暗侧保留层次；地标与人物各自衬在可辨的背景明暗区域。",
    "portrait": "选现场已有的侧后环境光勾出人物发梢和肩线，暗侧用环境反光保留细节；地标轮廓与人物亮边互不重叠。",
}
_STRUCTURAL_LIGHTS = {
    "框中框": "选择现场已有的斜侧环境光，让近框保持较暗层次、内部空间较亮；人物落在内框开口的明暗交界，脸和轮廓不被框边吞没。",
    "中心对称": "选择沿现有中轴方向进入的环境光，两侧结构的明暗分布相互呼应；中央人物受光面清晰且阴影有细节。",
    "引导线": "选择从开敞侧进入的环境光，连续结构的亮面与阴影沿既有线条形成节奏；终点的主读轮廓清楚，近处亮块不抢主读。",
    "窗框": "窗光从侧前方照入，让近窗框暗于室内受光区域；人物肤色与室内暗面保有自然过渡，边框不压住面部。",
}
_LANDMARK_DEPTH = "地标轮廓在后景完整可辨，与人物的可见轮廓错开，两者之间保留清楚的空间关系。"

# Weather is a constraint on a proposed source, not proof that a source is
# present, particularly indoors. Keep the conditional as natural instruction.
_WEATHER_LIGHTS = {
    "overcast:near": "若现场采用阴天的自然光，以柔和漫射光塑造可见受光面与暗面，避免无来源的锐利亮边；人物轮廓和邻接背景保留可辨的明暗层次。",
    "overcast:wide": "若现场采用阴天的自然光，以柔和漫射光保留环境与人物的明度差，阴影不要呈现无来源的硬光切面；主要轮廓与背景暗亮区域错开。",
}
_WEATHER_PATTERNS = {"overcast": r"阴天|阴沉天空", "clear": r"晴天|晴朗无云|晴空"}


def specific_light(scene):
    """Candidate-specific light plan keyed to persisted geometry or method."""
    fields = scene.get("fields", {})
    layout = _value(scene, "layout")
    if not isinstance(layout, dict):
        return None
    anchors = layout.get("anchors", [])
    figure = next((a for a in anchors if a.get("id") == "figure"), None)
    if figure is None:
        return None
    landmark_ids = {a["id"] for a in anchors if a.get("role") == "地标完整可辨"}
    if landmark_ids:
        if next(iter(layout.get("attention", [])),None) in landmark_ids:
            key = "environment"
        elif figure["box"][3] >= .64:
            key = "portrait"
        else:
            key = "balanced"
        return "landmark:"+key, _LANDMARK_LIGHTS[key]
    from .shot_language import method_for_frame
    method = method_for_frame(fields,goal=scene.get("goal"))
    if method and method.get("carrier"):
        name = {"atl-04-f67358ac8452":"框中框", "atl-04-82cdb3b49e65":"中心对称",
                "atl-04-05aa77ec19ba":"引导线"}.get(method["id"])
        if name == "框中框" and "窗" in method["carrier"]:
            name = "窗框"
        if name in _STRUCTURAL_LIGHTS:
            return "structure:"+name, _STRUCTURAL_LIGHTS[name]
    return None


def light_observations(scene):
    """Return separately reviewable effects; no image interpretation."""
    current = _value(scene, "light")
    if isinstance(current, str) and current in (*_LANDMARK_LIGHTS.values(), *_STRUCTURAL_LIGHTS.values(), *_WEATHER_LIGHTS.values()):
        direction, separation = current.rstrip("。").split("；",1)
        return [
            ("direction", ("若采用自然天光，核对阴天的漫射质量与可见受光、阴影；指出实际光源依据。" if current in _WEATHER_LIGHTS.values()
                           else "受光与阴影确实沿计划的光向形成；指出人物或结构的受光面、阴影区。"), direction),
            ("separation", "人物及地标/构图结构之间实际有明暗分离；指出轮廓边缘及其邻接背景，亮区不抢主体。", separation),
        ]
    from .shot_language import light_detail
    if detail := light_detail(scene.get("fields", {})):
        return [("rim", "实际能辨出受光侧轮廓窄亮边和较暗的邻接背景，暗面仍有相应细节。", detail)]
    return []

_SOURCE = "default:atlas-quality-v1"
_GENERIC_LIGHT = "沿用场景中可解释的自然光和环境反射，亮暗自然过渡"
_FACE_LIGHT = "沿用场景中可解释的自然光和环境反射，主要人物面部局部明暗自然可辨，背景亮形不抢主读"
_EXPLICIT_LIGHT = re.compile(r"逆光|背光|侧光|顶光|正面光|柔光|硬光|补光|自然光|窗光|光线|光影|光束|日光|夕阳|日落|灯光|霓虹|剪影|阴天|下雨|雨天|晴天|高调|低调")
_CLOSE = {"face", "waist", "threequarter"}
_ALLOWED = {"ordinary_portrait", "emotion_close", "environment_full_figure", "environment_establishing", "action", "full_figure"}


def _value(scene, path):
    row = scene.get("fields", {}).get(path, {})
    return row.get("value") if row.get("status") in ("specified", "inherited", "variable") else None


def _visible(text):
    if not isinstance(text, str):
        return ""
    visible = dict(_unquoted_characters(text))
    return "".join(visible.get(i, " ") for i in range(len(text)))


def weather_evidence(scene):
    """Finite, scoped physical weather cues and their actual source spans.

    Absence, alternatives and competing states are not evidence of sunshine.
    """
    from .author_facts import field_text, scoped_matches
    fields = scene.get("fields", {})
    pieces = [("goal", scene.get("goal", "")),
              *((path, field_text(fields, path)) for path in ("scene", "weather", "atmosphere"))]
    rows = [{"kind":kind, "source":path, "span":[hit.start,hit.end],
             "cue":hit.text, "state":hit.state}
            for path,text in pieces for kind,pattern in _WEATHER_PATTERNS.items()
            for hit in scoped_matches(text,pattern,physical_owner=True)]
    affirmative = {row["kind"] for row in rows if row["state"]=="affirmed"}
    uncertain = {row["kind"] for row in rows if row["state"]=="uncertain"}
    if len(affirmative) != 1 or uncertain - affirmative:
        return {"state":"conditional" if rows else "unknown", "kind":None, "evidence":rows}
    return {"state":"affirmed", "kind":next(iter(affirmative)), "evidence":rows}


_CONTEXT_ROLES = {
    "coast":"main_location", "garden":"main_location", "street":"main_location",
    "snow":"main_location", "mountain":"main_location", "canyon":"main_location",
    "roof":"spatial_carrier", "window":"spatial_carrier", "bridge":"spatial_carrier",
    "stairs":"spatial_carrier", "architecture":"spatial_carrier",
}
_EXCLUDED_CONTEXTS = {
    "rainstreet":{"地面反光"}, "garden":{"树木"}, "window":{"窗框"},
    "architecture":{"鸟居","拱门","柱廊"}, "bridge":{"桥","栏杆"},
    "stairs":{"楼梯"}, "mountain":{"雪山","山峰"},
}


def scene_visual_evidence(scene):
    """Derive bounded scene/crop evidence; never persist invented geometry.

    The active scene supplies actual location/structure nouns. Goal and
    typed weather/time supply only conditions. Other unresolved prose is
    never silently promoted to a carrier or a light fixture.
    """
    from .author_facts import (NIGHT, excluded_carriers, field_text, night_evidence,
                               scoped_clauses, scoped_matches)
    fields = scene.get("fields", {})
    text = field_text(fields, "scene")
    excluded = excluded_carriers(fields, scene.get("goal"))
    components = []
    # A complex negative in the *same* clause as a recognized structure may
    # exclude a required face/surface (e.g. 海边无海水). Withhold that recipe,
    # while retaining independent affirmative clauses and typed exclusions.
    clauses = scoped_clauses(text)
    complex_clause = re.compile(r"不是|并非|不要|不在|没有|无(?:海|窗|树|街|建筑)|避免|禁止")
    for key, row in _EFFECTS.items():
        if key in ("night","rainstreet"):
            continue
        hits = scoped_matches(text,row[0],physical_owner=True)
        match = next((h for h in hits if h.state=="affirmed"),None)
        if match:
            containing = next((part for origin,part,_ in clauses if origin<=match.start<origin+len(part)), "")
            state = ("excluded" if excluded & _EXCLUDED_CONTEXTS.get(key,set()) else
                     "conditional" if complex_clause.search(containing) else "affirmed")
            components.append({"kind":key,"cue":match.text, "role":_CONTEXT_ROLES.get(key,"main_location"),
                               "source":"fields.scene.value","span":[match.start,match.end],"state":state})
    night_rows = [{"cue":hit.text,"source":source,"state":hit.state,"span":[hit.start,hit.end]}
                  for source,value in (("goal",scene.get("goal","")),("fields.scene.value",text),
                                       ("fields.time_of_day.value",field_text(fields,"time_of_day")))
                  for hit in scoped_matches(value,NIGHT,physical_owner=True)]
    return {"components":components, "night":night_evidence(scene),"night_evidence":night_rows,
            "weather":weather_evidence(scene), "scene_text":text}


def context_for(scene):
    """Choose a compatible primary context while retaining other evidence."""
    evidence = scene_visual_evidence(scene)
    text = evidence["scene_text"]
    night = evidence["night"]
    night_cue = next((row["cue"] for row in evidence["night_evidence"] if row["state"]==night), "夜间")
    components = [part for part in evidence["components"] if part["state"]=="affirmed"]
    by_kind = {part["kind"]:part for part in components}
    if not text:
        if night:
            return {"kind":"night_unspecified","cue":night_cue,"position":.5,"environment_preferred":False}
        return None
    # Preserve the daylight safety boundary. The shop-specific case avoids
    # asserting distant lamps, windows or reflections not declared by author.
    if night:
        if night=="uncertain":
            return {"kind":"night_unspecified","cue":night_cue,"position":.5,"environment_preferred":False}
        if "night_shop" in by_kind:
            key = "night_shop"
            part = by_kind[key]
            return {"kind":key,"cue":part["cue"],"position":_EFFECTS[key][4],
                    "environment_preferred":False,"components":[part]}
        clean = _visible(text)
        if re.search(r"城市|山城|江边|街|天台|观景台|楼宇",clean):
            row=_EFFECTS["night"]
            return {"kind":"night","cue":night_cue,"position":row[4],"environment_preferred":row[5]}
        return {"kind":"night_unspecified","cue":night_cue,"position":.5,"environment_preferred":False}
    # Shop evidence by itself does not establish an illuminated night store.
    available = [part for part in components if part["kind"] != "night_shop"]
    from .author_facts import scoped_matches, excluded_carriers
    rain = any(hit.state=="affirmed" for hit in scoped_matches(text,r"雨后",physical_owner=True))
    if rain and "street" in by_kind and not excluded_carriers(scene.get("fields",{}),scene.get("goal")) & _EXCLUDED_CONTEXTS["rainstreet"]:
        key="rainstreet"; row=_EFFECTS[key]
        return {"kind":key,"cue":"雨后","position":row[4],"environment_preferred":row[5]}
    if not available:
        from .atlas_scene_plan import landmark_for
        if landmark := landmark_for(scene.get("fields", {}),goal=scene.get("goal")):
            return {"kind":"named_landmark","cue":landmark,"position":2/3,"environment_preferred":True}
        return None
    # Main site first (e.g. coastal view), then structural carriers. Keep
    # multiple compatible nodes rather than erasing the context wholesale.
    available.sort(key=lambda part:(part["role"]!="main_location",part["span"][0],part["kind"]))
    primary=available[0]; key=primary["kind"]; row=_EFFECTS[key]
    result={"kind":key,"cue":primary["cue"],"position":row[4],"environment_preferred":row[5]}
    if len(available)>1:
        result["components"]=available
        result["environment_preferred"] = any(_EFFECTS[part["kind"]][5] for part in available)
    return result


def effect_value(path, value):
    """Narrow domain for source-owned lifecycle retirement."""
    if path not in ("light", "depth"):
        return False
    if not isinstance(value, str):
        return False
    if path == "light" and value in (*_LANDMARK_LIGHTS.values(), *_STRUCTURAL_LIGHTS.values(), *_WEATHER_LIGHTS.values()):
        return True
    if path == "depth":
        # A combined depth plan is only owned if *every* exact sentence was
        # one of our known proposals; arbitrary user prose can't be retired.
        known = {_LANDMARK_DEPTH, *(row[1] for row in _EFFECTS.values())}
        sentences = [part+"。" for part in value.split("。")[:-1]] if value.endswith("。") else []
        return bool(sentences and len(sentences)==len(set(sentences)) and set(sentences)<=known)
    return (value == "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。" or any(
        value == candidate for row in _EFFECTS.values() for candidate in (row[2:4] if path == "light" else (row[1],))
    ))


def _excluded_effect_context(scene, context):
    if not context:
        return False
    from .author_facts import excluded_carriers
    forbidden = excluded_carriers(scene.get("fields",{}),scene.get("goal"))
    return bool(forbidden & _EXCLUDED_CONTEXTS.get(context["kind"],set()))


def _excluded_owned_effect(scene, path, value):
    """Detect raw edits that exclude a carrier previously used by a plan.

    Context selection ignores the now forbidden node. Check exact old recipes
    rather than losing the stale-author conflict along with that node.
    """
    from .author_facts import excluded_carriers
    forbidden=excluded_carriers(scene.get("fields",{}),scene.get("goal"))
    for kind, targets in _EXCLUDED_CONTEXTS.items():
        if not forbidden & targets:
            continue
        row=_EFFECTS[kind]
        if path=="depth" and row[1] in value or path=="light" and value in row[2:4]:
            return True
    if path=="light":
        if "窗框" in forbidden and value==_STRUCTURAL_LIGHTS["窗框"]:
            return True
        kinds={row["kind"] for row in scene_visual_evidence(scene)["components"] if row["state"]=="excluded"}
        relevant = {"框中框":{"window","architecture"}, "中心对称":{"architecture"},
                    "引导线":{"architecture","bridge","stairs","street"}}
        if any(value==_STRUCTURAL_LIGHTS[name] and kinds & contexts for name,contexts in relevant.items()):
            return True
    return False


def stale_author_fact_effects(scene):
    """Admission catches exact persisted auto effects after raw author edits.

    Normal revise retires owned defaults transactionally; direct edits may not.
    Never rewrite an authored light/geometry or infer its physical source.
    """
    owned=[]
    for path in ("light","depth"):
        row=scene.get("fields",{}).get(path,{})
        value=row.get("value")
        if row.get("source")==_SOURCE and effect_value(path,value):
            owned.append((path,value))
    if not owned:
        return []
    from .author_facts import night_evidence
    context = context_for(scene)
    excluded = _excluded_effect_context(scene,context)
    dark = night_evidence(scene)
    issues=[]
    for path,value in owned:
        wrong_day = (path=="light" and dark and value not in (
            *_EFFECTS["night"][2:4], *_EFFECTS["night_shop"][2:4],
            "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。"))
        if excluded or wrong_day or _excluded_owned_effect(scene,path,value):
            issues.append({"severity":"error","code":"SHOT_AUTO_EFFECT_FACT_CONFLICT","path":"fields."+path,
                           "message":"已有自动光影/空间建议与最新明确排除或夜间事实不相容；使用 revise 或重新规划，不直接投送。"})
    return issues


def expected_effects(scene, family, policy):
    context = context_for(scene)
    if (not context or policy["role"] not in _ALLOWED or policy["blocked"] or scene.get("refs")
            or scene.get("production", {}).get("reference_edits") or scene.get("production", {}).get("cast")):
        return context, {}
    if context["kind"] == "night_unspecified":
        return context, {"light": "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。"} if not _EXPLICIT_LIGHT.search(_visible(scene.get("goal", ""))) else {}
    if _excluded_effect_context(scene,context):
        return context, {}
    row = _EFFECTS.get(context["kind"])
    values = {}
    from .shot_language import METHODS
    composition = _value(scene, "composition")
    auto_method = str(scene.get("fields",{}).get("composition",{}).get("source","")).startswith("shot:")
    if family != "face" and (auto_method or not (isinstance(composition, str) and composition in METHODS)):
        if row:
            if context.get("components"):
                # Only distinct, actual named scene roles. Don't sum multiple
                # competing light directions or create new scene objects.
                parts=[_EFFECTS[part["kind"]][1] for part in context["components"]]
                values["depth"] = "".join(dict.fromkeys(parts))
            else:
                values["depth"] = row[1]
        elif context["kind"] == "named_landmark" and isinstance(_value(scene,"layout"),dict) and any(
                a.get("role")=="地标完整可辨" for a in _value(scene,"layout").get("anchors",[])):
            values["depth"] = _LANDMARK_DEPTH
    authored_goal = _visible(scene.get("goal", ""))
    scene_text = _visible(_value(scene, "scene"))
    # Explicit light or weather is an authored direction, not permission to add
    # another source. In those cases preserve the existing light.
    if not policy["facts"]["eyes"] and not policy["facts"]["mask"] and not policy["facts"]["back"]:
        weather=weather_evidence(scene)
        # The weather changes the quality of a proposed existing source,
        # never proves a new hard lamp. Typed/author light always wins in
        # propose_scene_effects, including incompatible or locked light.
        if (weather["kind"]=="overcast" and context["kind"] not in ("night","night_shop","night_unspecified")
                and not _EXPLICIT_LIGHT.search(re.sub(r"阴天|阴沉天空", "", authored_goal+scene_text))):
            values["light"] = _WEATHER_LIGHTS["overcast:"+("near" if family in _CLOSE else "wide")]
            context = {**context,"weather":weather,"lighting_variant":"weather:overcast"}
        elif not _EXPLICIT_LIGHT.search(authored_goal + scene_text):
            variant = specific_light(scene)
            if variant and context["kind"] not in ("night","night_shop"):
                values["light"] = variant[1]
            elif row:
                values["light"] = row[2] if family in _CLOSE else row[3]
    return context, values


def propose_scene_effects(scene, family, policy):
    context, values = expected_effects(scene, family, policy)
    if not context:
        return {}, None
    from .visual_locks import field_lock_owner
    fields = scene["fields"]
    updates = {}
    skipped = []
    for path, value in values.items():
        old = fields.get(path, {})
        owner = field_lock_owner(scene, path)
        if owner is not None or path in scene.get("prepare", []):
            skipped.append(path)
            continue
        if path == "light":
            # Only replace the exact natural direction's own baseline, not an
            # explicit or user-edited row, even if the author chose same prose.
            from .shot_language import LIGHTS
            if old.get("source") not in (_SOURCE, "direction:natural-snapshot") or old.get("value") not in (_GENERIC_LIGHT, _FACE_LIGHT, *LIGHTS.values()):
                skipped.append(path)
                continue
        elif path in fields:
            skipped.append(path)
            continue
        updates[path] = {"status": "specified", "value": value, "source": _SOURCE}
    if variant := specific_light(scene):
        if updates.get("light", {}).get("value") == variant[1]:
            context = {**context, "lighting_variant": variant[0]}
    evidence=scene_visual_evidence(scene)
    receipt = {"context": context, "applied": list(updates), "skipped": skipped,
               "evidence":{key:evidence[key] for key in ("components","night","night_evidence","weather")},
               "actual_image": "not_inspected", "scope": "creative_design_not_scene_fact_or_measurement"}
    return updates, receipt
