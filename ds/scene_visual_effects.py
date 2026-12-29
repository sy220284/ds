"""Bounded, scene-grounded design proposals, not observations or new scene facts."""
from __future__ import annotations

import re
from copy import deepcopy
from .core.literal_text import _unquoted_characters
from .palette_relations import DEFAULT_NATURAL_PALETTE
from .stair_carrier import STAIR_PATTERN, CURVED_STAIR_PATTERN, affirmative_stair

# The nearby oblique staircase portrait, unlike a top-down architecture
# survey, preserves readable person and supporting curve in the same frame.
_NEAR_CURVE_DEPTH = ("沿已有旋梯弧线展开近远空间，让斜向弧边引向右下侧人物，对侧上方已有色块或远层环境作对角配重。"
                     "完整人物略过半幅高度，头顶落在上三分线与画面中线之间，鞋底接近画面下缘并留出余量。"
                     "若内外扶手均可见，使其投影错开，台阶边线避开眼睛，鞋尖完整留在画内。")


_NEAR_COAST_DEPTH = "近中景以连续阶面为主，远处海面从弧形外缘开口方向显露；若有海天交界，使它避开人物面部。"
_NEAR_COAST_LIGHT = "利用已有开敞方向的侧光塑造人物与阶面，保留踏面和栏边的明暗节奏，远处亮海不盖过人物。"
_COAST_NO_SKY_DEPTH = "以已有海岸线和远处水面形成空间纵深，人物与岸边轮廓错开，背景保留可辨的连续水面。"
_COAST_NO_SKY_LIGHT = "侧向自然光塑造人物受光面与暗面，远处水面保持亮暗纹理，人物轮廓清楚。"
_NEAR_COAST_NO_SKY_DEPTH = "近中景以连续阶面为主，远处海面从弧形外缘开口方向显露，人物轮廓避开水面边界。"
_NEAR_CURVE_NO_RAIL_DEPTH = "沿已有旋梯弧线展开近远空间，让斜向弧边引向右下侧人物，对侧上方已有色块或远层环境作对角配重。完整人物略过半幅高度，头顶落在上三分线与画面中线之间，鞋底接近画面下缘并留出余量。台阶边线避开眼睛，鞋尖完整留在画内。"


# A curved flight need not be a spiral. Preserve the original exact
# wording for the legacy spiral nouns, but use shape-only language otherwise.
_CURVE_DEPTH = _NEAR_CURVE_DEPTH.replace("旋梯弧线", "阶道弧线")
_CURVE_NO_RAIL_DEPTH = _NEAR_CURVE_NO_RAIL_DEPTH.replace("旋梯弧线", "阶道弧线")


def _curve_depth(scene, *, no_rail=False):
    if affirmative_stair(_value(scene,"scene"), r"旋梯|螺旋楼梯"):
        return _NEAR_CURVE_NO_RAIL_DEPTH if no_rail else _NEAR_CURVE_DEPTH
    return _CURVE_NO_RAIL_DEPTH if no_rail else _CURVE_DEPTH


_RAIL_PAIR = r"内外(?:两道|两条|两侧|双道)?(?:弧形|曲线|雕花|镂空|实心|石质|石|金属|木质|木|铁艺|有立柱的){0,6}(?:扶手|栏杆)"


def paired_rail_evidence(scene):
    """Only name a paired carrier when positive scene evidence establishes both."""
    from .author_facts import field_text, scoped_matches, scoped_clauses, excluded_carriers
    fields=scene.get("fields",{})
    if excluded_carriers(fields,scene.get("goal")) & {"楼梯","栏杆","扶手"}:
        return False
    for source in (scene.get("goal"), field_text(fields,"negative")):
        for _,clause,uncertain in scoped_clauses(source):
            if not uncertain and re.fullmatch(r"(?:不要|禁止|避免|排除|无)(?:任何|内外两道|内外)?(?:扶手|栏杆)",clause.strip()):
                return False
    hits=scoped_matches(field_text(fields,"scene"),_RAIL_PAIR,physical_owner=True)
    return bool(hits and all(hit.state=="affirmed" for hit in hits))


def rail_aperture_evidence(scene):
    from .author_facts import field_text,scoped_matches
    text=field_text(scene.get("fields",{}),"scene")
    # Decoration or a railing name alone is not proof of gaps. Conflicting
    # descriptions conservatively withhold the aperture-based effect.
    if any(hit.state=="affirmed" for hit in scoped_matches(text,r"实心(?:石质|石|木质|金属)?(?:栏杆|扶手|护墙)|连续实体护墙",physical_owner=True)):
        return False
    hits=scoped_matches(text,r"镂空(?:雕花|石质|石|木质|金属){0,3}(?:栏杆|扶手)|柱间镂空|栏杆(?:有|存在)(?:可见)?间隙",physical_owner=True)
    return bool(hits and all(hit.state=="affirmed" for hit in hits))


def _near_curve_view(scene):
    fields = scene.get("fields", {})
    layout = fields.get("layout", {})
    if layout.get("source") != "shot:high-right:auto":
        return False
    if not affirmative_stair(_value(scene,"scene"), CURVED_STAIR_PATTERN):
        return False
    from .stair_carrier import near_stair_camera_compatible
    if not near_stair_camera_compatible(fields):
        return False
    value = layout.get("value")
    if not isinstance(value,dict) or not isinstance(anchors := value.get("anchors"),list):
        return False
    box = next((a.get("box", []) for a in anchors if isinstance(a,dict) and a.get("id") == "figure"), [])
    return (isinstance(box,list) and len(box)==4 and all(type(v) in (int,float) for v in box) and .52 <= box[3] <= .60 and box[0]+box[2]/2 >= .60
            and 1/3 <= box[1] <= .5 and .88 <= box[1]+box[3] <= .96)


# A primary spatial cue and two crop-compatible lighting variants per scene.
# No weather, new objects, technical lighting ratios or time are inferred.
_EFFECTS = {
    "night": (
        r"深夜|凌晨|半夜|午夜|雨夜|夜里|夜间|夜晚|夜景|夜色|入夜",
        "以人物与夜间场地的近远轮廓建立夜景纵深；若有远处灯光，让远层亮点避开人物头部轮廓。",
        "若现场有可用夜间环境亮区，选择侧前方向照出面颊明暗；若有远处灯光，使其不与脸部重合。",
        "若有夜间环境亮区，利用其映出人物轮廓；远处灯光仅在实际存在时形成层次，不淹没主体。",
        2 / 3, False),
    "night_shop": (
        r"便利店|小卖部|店铺|商店",
        "利用店门与外部街景建立空间；若门内有亮区，用它与外部暗区形成层次，其他灯点避开人物轮廓。",
        "选现场已有的店铺或夜间亮区作为受光来源，面颊和阴影侧保留层次；没有可用亮源时不补造灯具。",
        "若店门附近有亮区，利用它与外部暗区的分隔勾勒人物轮廓；若无明确亮源，不假定远处灯点或日光。",
        2 / 3, False),
    "rainstreet": (
        r"雨后",
        "沿雨后街景已有的通道方向组织纵深；若仍有地面反射，使人物与反光亮区错位。",
        "雨后环境的开敞天光从侧面塑形，人物与暗处街景分开；若地面仍有反射，将它保留在低处。",
        "以开敞环境光分出街景层次；若地面仍有环境反射，让人物轮廓避开地面亮形。",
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
        r"公园|森林|林间|园林|花径|(?:茶园|茶田|果园|葡萄园)(?!主题|风格|壁画|模型)",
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
        r"街角|街道|街头|街巷|车站|站台|巷口",
        "沿场地既有通行方向展开纵深，背景结构线与人物轮廓错开。",
        "若现场有可用侧向亮区，让人物面颊受光面与场地暗面错开，背景亮部保留结构。",
        "沿场地已有的明暗分区形成纵深，人物轮廓与相邻背景分开。",
        1 / 3, False),
    "architecture": (
        r"鸟居|柱廊|拱廊|长廊|建筑走廊|寺庙",
        "让现有建筑结构的重复、框景或透视线成为主轴，前后结构连续，人物落在清楚的空间节点。",
        "以有方向的环境光塑造建筑与人物的受光面，保留明暗切面和柔和反射，脸部可辨。",
        "让建筑结构的受光面与阴影区沿透视方向形成明暗节奏，人物轮廓落在清晰的亮暗交界。",
        .5, True),
    "gate": (
        r"城门(?!主题|风格|壁画|模型)",
        "保留城门具有辨识度的轮廓和邻接建筑平面，人物与城门边界错位，不把城门轮廓挡在身后。",
        "选已有斜侧环境光，使人物与城门受光面形成明暗分离；保留城门本身材质层次。",
        "让城门现有的受光与暗面保持大块层次，人物轮廓落在与邻接城门表面明度不同的位置。",
        2 / 3, False),
    "aperture": (
        r"(?:拱形窗(?:框)?|拱窗|门洞|拱门)(?!主题|风格|壁画|模型)",
        "保留已声明开口的可辨轮廓及其与人物的空间关系，开口边缘避开脸部和肩颈。",
        "选已有斜侧环境光，以开口边缘与人物受光面的不同明度分出近远层次。",
        "让可见开口的边缘和人物轮廓在相邻明暗区中分别可读，不假定另一个光源。",
        2 / 3, False),
    "bridge": (
        r"石桥|古桥|拱桥|木桥|廊桥|桥上",
        "利用桥身的连续边缘组织纵深，人物与桥线错位，保留桥与周围真实环境的关系。",
        "利用桥边可解释的环境光塑造面颊，桥身的明暗与人物轮廓错开。",
        "有方向的环境光沿桥身形成连续明暗，人物落在轮廓可辨的空间节点。",
        2 / 3, True),
    "stairs": (
        STAIR_PATTERN + "|坡道",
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
    "bamboo": (
        r"竹林",
        "利用竹林中近远竹竿的纵向疏密建立空间节奏，人物落在竹竿较疏的空隙，不让竖线切割轮廓。",
        "选择已有侧向环境光塑造人物与近竹竿的受光面，较暗的竹林纵深衬出人物轮廓。",
        "让竹竿受光与暗面层层交错，利用纵向明暗节奏表现竹林深度，人物所在空隙保持清晰。",
        1 / 3, False),
    "flower_garden": (
        r"花园",
        "用花园近远植被层次围成连贯的空间，人物与植被边界错开；若有花朵入画，仅作为次级色块。",
        "选已有侧前环境光使人物与花园植被暗面分离；若有花朵，保留其原有色彩，不压过人物受光区域。",
        "让花园植被受光层和阴影层相间，人物所在层次清楚；若有花朵，让其局部亮色保持次级。",
        1 / 3, False),
    "glass_hall": (
        r"玻璃大厅",
        "以玻璃大厅可见的玻璃面边界与室内空间层次组织构图，人物轮廓避开接缝，不增加立柱或反光物。",
        "若现场玻璃面透入环境光，选择侧前方向塑形，使人物暗侧与玻璃亮区错开；不另造窗或灯。",
        "若玻璃面有透光或反射，利用玻璃与室内的亮暗分隔拉开空间，人物不被大块玻璃亮区吞没。",
        1 / 3, True),
    "museum": (
        r"美术馆|博物馆|展厅",
        "以美术馆室内连续空间及墙面边界划分近远区域，人物与墙面转折错位；不添加未声明的展品。",
        "选现场已有侧向环境光照出人物受光面，与墙面暗区错开，墙面层次保持连续，不另造射灯。",
        "利用墙面与室内纵深的既有明暗分区表现空间体量，人物轮廓在相邻背景明度差中清楚可辨。",
        2 / 3, True),

    "facade": (
        r"(?:图书馆|藏书室|书房|咖啡馆|咖啡厅|美术馆|博物馆|展厅|玻璃大厅)(?:的)?外墙(?:前|旁|边)",
        "以已命名的建筑外墙平面和人物之间的距离建立层次，外墙边缘若可见则避开人物轮廓。",
        "选外部已有的侧向环境光塑造人物，保持人物受光面与外墙的明度差，不增加灯具。",
        "利用建筑外墙与人物邻接区域的既有明暗差表现空间距离，人物轮廓与墙面边缘错开。",
        2 / 3, False),
    "library": (
        r"图书馆|藏书室|书房",
        "以图书馆的室内纵深为主轴；若有成列书架，利用书架前后轮廓围出人物所在的通道，不让书架边线切断人物。",
        "选现场已有的侧前环境光塑造人物；若书架入画，让书架暗面衬托人物轮廓，不增加阅读灯或窗光。",
        "从现场已有亮区建立图书馆的近远明暗；若有成列书架，让书架亮面与阴影沿通道逐层减弱，人物不被暗面吞没。",
        1 / 3, False),
    "cafe": (
        r"咖啡馆|咖啡厅",
        "保留咖啡馆的室内空间关系；若桌面入画，利用其近边与后方空间建立层次，桌面边缘避开人物关键部位。",
        "选现场已有的侧向环境光照出人物的受光面与暗侧；若桌面入画，桌面反光不压住人物主要受光面。",
        "用现场已有的亮区和阴影分开咖啡馆近远空间；若桌面入画，让桌面与人物轮廓保有明暗差。",
        2 / 3, False),
    "record_shop": (
        r"唱片店|唱片行",
        "保留唱片店既有室内空间，让背景陈列关系与人物轮廓清楚分离，不添加指定陈列物。",
        "使用室内已有可用亮区塑造人物受光面，暗侧细节与环境保持连续，不另设光源。",
        "利用室内已有亮暗区分近远层次，人物轮廓与相邻背景保持明暗差。",
        .5, False),
    "greenhouse": (
        r"花房|温室|植物园",
        "以可见植被的疏密和花房自身空间建立近远层次，人物轮廓落在植被较疏的区域。",
        "选现场已有侧向环境光，人物受光面与植被暗面错开；不假定玻璃顶或新增光源。",
        "按现有环境光分出植被受光层和阴影层，人物处于清楚的明暗分界，远层植被留有层次。",
        1 / 3, False),
    "lake": (
        r"湖边|湖畔|湖岸",
        "沿湖岸轮廓组织近岸与开阔湖面的层次，让人物与湖岸线错开，湖面留有连续空间。",
        "选开敞侧的环境光塑造人物受光面，人物暗侧与湖面亮区错位，不假定水面倒影。",
        "用湖面与近岸的明度差划分空间，人物轮廓避开湖面的高亮区，岸线保持连续。",
        2 / 3, False),
    "grassland": (
        r"草原|草甸",
        "让近处草地纹理与远处连续草地形成尺度差，人物所在位置避开地平线切线，保留开放空间。",
        "以斜侧环境光塑造人物轮廓，让近处草地的明暗方向与人物受光一致，远处草地不抢主体。",
        "让草地的近远纹理和明暗尺度逐层变化，人物与草地邻接区域保持清楚的明度差。",
        1 / 3, False),
    "desert": (
        r"沙漠|戈壁|荒漠",
        "利用近处地形纹理、远处地形连续轮廓建立尺度，人物避开地形边缘的切线；不增加沙丘或岩石。",
        "选择开敞方向来的斜侧环境光，人物受光面与地形暗部错开，清楚表现真实地面纹理。",
        "使现有地形亮暗面形成清楚的大块层次，人物轮廓与地形分界错位，地面不失去细节。",
        2 / 3, True),

}

def _effect_row(context):
    """One shared passage/light mechanism; name only the witnessed site."""
    row = _EFFECTS.get(context["kind"])
    if row and context["kind"] == "street" and re.fullmatch(row[0], context.get("cue", "")):
        # Street and station share directional circulation, but the latter
        # is not permission to invent an exterior street or an open sky.
        return (row[0], *(text.replace("场地", context["cue"]) for text in row[1:4]), *row[4:])
    return row


# All variants come from the existing closed street carrier grammar, never
# arbitrary source strings. Exact historical ownership remains replayable.
_STREET_EFFECT_VARIANTS = tuple(_effect_row({"kind":"street", "cue":cue})
                                for cue in _EFFECTS["street"][0].split("|"))


# Exact R12 source-owned proposals remain recognizable for lifecycle retirement.
_LEGACY_EFFECTS = {'night': ('以近处人物与远处灯光的大小和亮暗差建立夜景纵深，远层亮点避开人物头部轮廓。', '利用夜间环境亮区形成侧前方光线，面颊受光侧可辨，背光面保留深色层次，远处灯光不与脸部重合。', '以夜间环境亮区映出人物轮廓，近远亮点有层次，远处灯光不淹没主体。'), 'night_shop': ('利用店门附近已有亮区与外部暗区建立空间；若有其他灯点，让它们与人物头部轮廓错开。', '选现场已有的店铺或夜间亮区作为受光来源，面颊和阴影侧保留层次；没有可用亮源时不补造灯具。', '利用已有店门附近亮区与外部暗区的明暗分隔人物轮廓；若无明确亮源，不假定远处灯点或日光。'), 'rainstreet': ('利用雨后街景中可见的地面反射与通道方向组织纵深，人物与反光亮区错位。', '雨后环境的开敞天光从侧面塑形，人物与暗处街景分开，地面反射作为低处光亮层次。', '开敞天光与地面环境反射形成上下层次，人物轮廓避开地面亮形。')}
_LEGACY_EFFECTS["street"] = ("沿街道或通道的既有方向组织纵深，人物避开背景线条与轮廓的相切。",
                             "选择来自开敞方向的侧光，受光面与街景暗面错开，背景亮部保留结构。",
                             "沿街景既有的明暗分区形成纵深，人物轮廓在受光与阴影交界附近清楚可辨。")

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


def specific_light(scene, *, _context=None):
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
        if name == "框中框" and method["carrier"] in ("窗边","窗框","窗前","窗畔","落地窗"):
            name = "窗框"
        if name in _STRUCTURAL_LIGHTS:
            return "structure:"+name, _STRUCTURAL_LIGHTS[name]
    # The near coastal stair has a real joint light relationship, not merely
    # a generic light after projection. Expose the same witness to proposal,
    # recommendation review and later field comparison.
    if _near_curve_view(scene):
        context = _context if _context is not None else scene_context_for(scene)[0]
        from .author_facts import excluded_carriers
        forbidden = excluded_carriers(fields,scene.get("goal"))
        if (context and context["kind"] == "coast" and not _excluded_effect_context(scene,context)
                and not forbidden & {"栏杆","扶手"}):
            return "structure:coastal-near-stair", _NEAR_COAST_LIGHT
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
_EXPLICIT_LIGHT = re.compile(r"伦勃朗式?光|蝴蝶光|逆光|背光|侧光|顶光|正面光|柔光|硬光|补光|自然光|窗光|光线|光影|光束|日光|夕阳|日落|灯光|霓虹|剪影|阴天|下雨|雨天|晴天|高调|低调")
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
    "lake":"main_location", "grassland":"main_location", "desert":"main_location",
    "library":"main_location", "cafe":"main_location", "greenhouse":"main_location", "record_shop":"main_location",
    "bamboo":"main_location", "flower_garden":"main_location", "glass_hall":"spatial_carrier", "museum":"spatial_carrier",
    "roof":"spatial_carrier", "window":"spatial_carrier", "bridge":"spatial_carrier",
    "stairs":"spatial_carrier", "architecture":"spatial_carrier", "gate":"spatial_carrier", "aperture":"spatial_carrier",
}
_EXCLUDED_CONTEXTS = {
    "gate":{"城门"}, "aperture":{"窗框","拱门"},
    "rainstreet":{"地面反光"}, "coast":{"海面","水面"}, "garden":{"树木","植被"}, "window":{"窗框"},
    "architecture":{"鸟居","拱门","柱廊"}, "bridge":{"桥","栏杆"},
    "stairs":{"楼梯"}, "mountain":{"雪山","山峰"},
    "library":{"书架"}, "cafe":{"桌面"}, "greenhouse":{"植被"}, "record_shop":{"陈列"},
    "lake":{"湖面","水面"}, "grassland":{"草地"},
    "bamboo":{"树木","植被","竹竿"}, "flower_garden":{"树木","植被"},
    "glass_hall":{"玻璃面"}, "museum":{"墙面"}, "facade":{"墙面"},
}


def _context_exclusion_targets(kind, cue):
    if kind == "aperture":
        return {"窗框"} if "窗" in cue else {"拱门"}
    return _EXCLUDED_CONTEXTS.get(kind,set())


def _physical_evidence_key(scene):
    from .author_facts import field_text
    fields=scene.get("fields",{})
    return (scene.get("goal"),*(field_text(fields,path) for path in
            ("scene","negative","time_of_day","weather","atmosphere")))

def scene_visual_evidence(scene):
    """Pure physical source analysis, shared for unchanged request inputs."""
    from .author_facts import memoized_source_analysis
    return memoized_source_analysis(("physical-scene",*_physical_evidence_key(scene)),
                                    lambda: _derive_scene_visual_evidence(scene))

def _derive_scene_visual_evidence(scene):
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
    complex_clause = re.compile(r"不是|并非|不要|不在|没有|无(?:海|窗|树|街|建筑)|避免|禁止|如果|假如|假设|可能|或许|考虑|待定")
    interior_kinds={"library","cafe","museum","glass_hall","record_shop"}
    exterior_suffix=re.compile(r"^(?:的)?(?:外(?:面|侧|墙|部|边)?|门外)")
    # A place used as the motif of a different location is not a real
    # physical carrier; e.g. a station-themed cafe is not a station.
    thematic_suffix=re.compile(r"^(?:的)?(?:主题|风格|壁画|模型|海报)")
    entrance_suffix=re.compile(r"^(?:的)?(?:门口|入口)")
    for key, row in _EFFECTS.items():
        if key in ("night","rainstreet"):
            continue
        hits = scoped_matches(text,row[0],physical_owner=True)
        affirmative=[h for h in hits if h.state=="affirmed" and not thematic_suffix.match(text[h.end:])]
        def outside(hit):
            suffix=text[hit.end:]
            return exterior_suffix.match(suffix) or key=="record_shop" and entrance_suffix.match(suffix)
        if key in interior_kinds:
            interior=[h for h in affirmative if not outside(h)]
            match=next(iter(interior or affirmative),None)
        else:
            match=next(iter(affirmative),None)
        if match:
            containing = next((part for origin,part,_ in clauses if origin<=match.start<origin+len(part)), "")
            state = ("excluded" if excluded & _context_exclusion_targets(key,match.text) else
                     "conditional" if complex_clause.search(containing) else
                     "exterior" if key in interior_kinds and outside(match) else "affirmed")
            components.append({"kind":key,"cue":match.text, "role":_CONTEXT_ROLES.get(key,"main_location"),
                               "source":"fields.scene.value","span":[match.start,match.end],"state":state})
    night_rows = [{"cue":hit.text,"source":source,"state":hit.state,"span":[hit.start,hit.end]}
                  for source,value in (("goal",scene.get("goal","")),("fields.scene.value",text),
                                       ("fields.time_of_day.value",field_text(fields,"time_of_day")))
                  for hit in scoped_matches(value,NIGHT,physical_owner=True)]
    return {"components":components, "night":night_evidence(scene),"night_evidence":night_rows,
            "weather":weather_evidence(scene), "scene_text":text}


def context_for(scene, *, _evidence=None):
    """Choose a compatible primary context for the current evidence and roles."""
    from .author_facts import memoized_source_analysis
    import json
    evidence=_evidence if _evidence is not None else scene_visual_evidence(scene)
    key=_scene_context_key(scene)
    # The private supplied-evidence entry can be used independently, including
    # deliberately edited evidence. Bind its exact contents, not its identity.
    try:
        fingerprint=json.dumps(evidence,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    except (TypeError,ValueError):
        return _derive_context(scene,evidence,key[-1])
    return memoized_source_analysis(("physical-context",*key,fingerprint),
                                    lambda: _derive_context(scene,evidence,key[-1]))

def _derive_context(scene,evidence,flowers_excluded):
    from .author_facts import scoped_matches, excluded_carriers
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
        if any(hit.state=="affirmed" for hit in scoped_matches(text,r"城市|山城|江边|街|天台|观景台|楼宇",physical_owner=True)):
            row=_EFFECTS["night"]
            return {"kind":"night","cue":night_cue,"position":row[4],"environment_preferred":row[5]}
        return {"kind":"night_unspecified","cue":night_cue,"position":.5,"environment_preferred":False}
    # Shop evidence by itself does not establish an illuminated night store.
    available = [part for part in components if part["kind"] != "night_shop"]
    if flowers_excluded:
        available = [{**part,"kind":"garden"} if part["kind"]=="flower_garden" else part for part in available]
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


def _scene_context_key(scene):
    """Only inputs actually read by scene_visual_evidence / context_for.

    The explicit flower veto is frame-dependent; depth and focus can
    downgrade an otherwise independent landmark to distant context.
    Layout, pose, light and actual frame validation still run independently.
    """
    from .author_facts import field_text, visual_exclusion
    fields = scene.get("fields", {})
    return (*_physical_evidence_key(scene),field_text(fields,"depth"),field_text(fields,"focus"),
            visual_exclusion(scene,"flowers"))


def prepare_scene_context(scene):
    """Request-local physical evidence; no mutable scene or validation cache."""
    evidence = scene_visual_evidence(scene)
    return {"key": _scene_context_key(scene), "evidence": evidence,
            "context": context_for(scene, _evidence=evidence)}


def scene_context_for(scene, prepared=None):
    # A changed goal, scene, time/weather or negative must use fresh evidence.
    # Return private data so a receipt/candidate cannot mutate another one.
    if prepared is None or prepared["key"] != _scene_context_key(scene):
        prepared = prepare_scene_context(scene)
    return deepcopy(prepared["context"]), deepcopy(prepared["evidence"])


# Contextual palette is a source-owned design proposal, not a new color fact.
_PALETTE_CARRIERS = {
    "coast": "水面与海岸", "lake": "水面与湖岸",
    "garden": "近远植被", "flower_garden": "近远植被", "greenhouse": "近远植被", "bamboo": "近远植被",
    "architecture": "建筑结构", "museum": "建筑结构", "facade": "建筑外墙",
    "gate": "城门轮廓", "aperture": "开口边缘",
    "glass_hall": "玻璃与室内结构", "window": "窗面与室内空间",
    "roof": "近处场地与远景", "stairs": "阶面", "bridge": "桥体",
    "snow": "雪面", "mountain": "近远山体", "canyon": "近远地形",
    "grassland": "近远草地", "desert": "近远地形", "library": "室内结构", "cafe": "室内结构",
    "named_landmark": "地标轮廓", "rainstreet": "场地表面",
}
_NIGHT_PALETTE = "保留实际灯光的局部颜色与连续环境暗色，人物保留本色；以人物轮廓的明度差区分主次，不新增彩色光源。"


def _palette_proposal(carrier):
    if carrier in ("水面与海岸", "水面与湖岸"):
        return (f"{carrier}的本色形成开阔、连续的低细节色面，以自然明度差分开水面与岸线；"
                "人物保留已有衣装或肤色，在邻近水面色块前独立可辨，不额外添加抢眼色点。")
    if carrier == "近远植被":
        return ("近远植被沿其本色形成深浅色层，人物落在与邻近植被明度错开的区域；"
                "保留已有衣装或肤色，已有高彩度小色块集中于实物，不额外增加点色。")
    if carrier in ("建筑结构", "建筑外墙", "桥体", "阶面"):
        return (f"{carrier}以原有色彩组成连贯的大色块，明暗交替保持结构节奏；"
                "人物与背景交界处用已有色差或明度差分离，保留实际衣料本色。")
    return (f"以{carrier}的本色组织连续背景色面；人物原有色彩与邻接背景以明度差分离，"
            "未指定的背景色控制为低到中饱和；已有强调色集中于实际可见载体，不另添色点。")


def _context_palette(context):
    if not context:
        return None
    kind = context["kind"]
    if kind in ("night", "night_shop", "night_unspecified"):
        return _NIGHT_PALETTE
    if kind == "street" and re.fullmatch(_EFFECTS["street"][0], context.get("cue", "")):
        return _palette_proposal(context["cue"] + "结构")
    carrier = _PALETTE_CARRIERS.get(kind)
    return _palette_proposal(carrier) if carrier else None


def _palette_allowed(policy):
    facts = policy["facts"]
    return not (facts["palette"] or facts["strong_color"] or facts["monochrome"])


_OWNED_CONTEXT_PALETTES = frozenset(
    (_NIGHT_PALETTE, *(_palette_proposal(carrier) for carrier in _PALETTE_CARRIERS.values()),
     *(_palette_proposal(cue+"结构") for cue in _EFFECTS["street"][0].split("|")))
)


# A broad free side is valuable only when a second existing spatial element
# carries the reading beyond the actor. These are proposals, not detections.
_SPACE_CARRIERS = {"street":"场地已有的通行方向", "coast":"连续的水面", "window":"窗面与室内空间的交界",
                   "greenhouse":"近远植被层次", "museum":"室内连续空间及墙面边界",
                   "garden":"近远植被层次","flower_garden":"近远植被层次",
                   "gate":"城门轮廓","aperture":"开口边缘","mountain":"远近地形","bridge":"桥体连续边缘"}
def _space_depth_text(side, carrier, step):
    suffix = "，为可见迈步动作留出下一步的空间，不指定行进方向" if step else ""
    return f"从人物第一阅读点过渡到{side}较大的空间，用{carrier}建立第二层阅读关系{suffix}。"

def _vertical_reader_depth(side,carrier):
    return f"画面{side}较大的空间保留可辨的{carrier}，其主要边界与人物轮廓错开。"


_SPACE_DEPTH_VARIANTS = frozenset(
    (*(_space_depth_text(side, carrier, step)
       for side in ("左侧","右侧") for carrier in _SPACE_CARRIERS.values() for step in (False, True)),
     *(_vertical_reader_depth(side,carrier)
       for side in ("左侧","右侧") for carrier in _SPACE_CARRIERS.values())))



def site_exclusion_unbound(scene):
    """A scene-object exclusion needs a real binding before adding attention.

    Body exclusions keep the existing part visibility checks. A free or
    unbound environment/object token is not permission to guess which
    physical feature remains visible.
    """
    from .frame_visibility import _lists, _token, _owners
    framing=_value(scene,"framing")
    return isinstance(framing,dict) and any(
        _token(token,_owners(scene)) is None for token in _lists(framing,"excluded"))


def reader_side(scene):
    """Actual spacious side of an admitted readable single-figure layout.

    Existing horizontal relation keeps its original thresholds. A vertical
    frame can also have a meaningful wider side when the complete upright
    person remains readable; never manufacture room by shrinking the box.
    """
    fields = scene.get("fields", {})
    layout = _value(scene, "layout")
    if not isinstance(layout, dict) or not str(fields.get("layout", {}).get("source", "")).startswith("shot:"):
        return None
    anchors = layout.get("anchors", [])
    if len(anchors) != 1 or not anchors[0].get("subject") or layout.get("attention", [])[:1] != [anchors[0]["id"]]:
        return None
    box = anchors[0].get("box", [])
    if len(box) != 4 or not all(type(v) in (int, float) for v in box):
        return None
    from .layout import _ratio
    try:
        ratio = float(_ratio(_value(scene, "aspect_ratio"), "aspect_ratio"))
    except (ValueError, TypeError):
        return None
    from .figure_scale import full_figure
    if ratio <= 1 and (not full_figure(anchors[0]) or box[3] < .5 or site_exclusion_unbound(scene)):
        return None
    left, right = box[0], 1-box[0]-box[2]
    threshold=max(.25,box[2]*(.5 if ratio>1 else .45))
    if abs(left-right)<.15 or max(left,right)<threshold:
        return None
    return ("左侧" if left>right else "右侧", ratio>1)


def _wide_reader_depth(scene, context):
    if not context or context.get("kind") not in _SPACE_CARRIERS or not (reading := reader_side(scene)):
        return None
    side,horizontal = reading
    # Only new, affirmatively named physical site carriers justify the new
    # persisted vertical relation. Ordinary established coastal/bridge/
    # mountain depth remains frame-independent across safe reframes; their
    # optional read-time acting relation can still use the actual side.
    parts=context.get("components",[context])
    site_carrier=any(part["kind"] in ("gate","aperture") or
                     part["kind"]=="garden" and part.get("cue") in ("茶园","茶田","果园","葡萄园")
                     for part in parts)
    if not horizontal:
        return _vertical_reader_depth(side,_SPACE_CARRIERS[context["kind"]]) if site_carrier else None
    if not site_carrier and context["kind"] not in ("street","coast","window","greenhouse","museum"):
        return None
    fields = scene.get("fields", {})
    anchor = _value(scene,"layout")["anchors"][0]
    actor = anchor["subject"]
    from .author_facts import scoped_matches, field_text
    from .figure_scale import full_figure
    prefix = "character." if actor == "main" and any(p.startswith("character.") for p in fields) else f"subjects.{actor}."
    step = full_figure(anchor) and any(hit.state=="affirmed" for hit in
        scoped_matches(field_text(fields, prefix+"action"), r"^(?:迈步|走路|行走)$"))
    return _space_depth_text(side, _SPACE_CARRIERS[context["kind"]], step)


_ARCHITECTURE_HEAD_SPACE = "头肩后保留连续背景，已有结构边线与交接点避开头肩；若上方已有构件入画，发顶与其轮廓之间留出可辨空隙。"


def _architecture_head_space(scene, vetoes=None):
    """Near portraits in a witnessed architectural space; no invented fixtures."""
    fields = scene.get("fields", {})
    layout = fields.get("layout", {})
    from .planned_visual_geometry import is_auto_photo
    if not is_auto_photo(scene) or not str(fields.get("composition", {}).get("source", "")).startswith("shot:"):
        return False
    from .default_visual_vetoes import frame_clearance_vetoes
    vetoes = frame_clearance_vetoes(scene) if vetoes is None else vetoes
    if {"frame_head_background","frame_top_space"} & vetoes.keys():
        return False
    value = layout.get("value")
    if not isinstance(value, dict) or not isinstance(value.get("anchors"), list):
        return False
    figures = [a for a in value["anchors"] if isinstance(a, dict) and a.get("subject") and a.get("keep", True)]
    if len(figures) != 1:
        return False
    figure = figures[0]
    box = figure.get("box")
    from .core.numeric import finite_number
    if (figure.get("role") not in ("人物上半身", "人物头肩", "人物大腿以上", "人物全身")
            or not isinstance(box, list) or len(box) != 4 or not all(finite_number(v) for v in box)
            or box[3] < .6):
        return False
    from .frame_visibility import motion_part_visible
    owner = figure["subject"]
    return motion_part_visible(scene, owner, "head") and motion_part_visible(scene, owner, "shoulders")


def effect_value(path, value):
    """Narrow domain for source-owned lifecycle retirement."""
    if path == "palette":
        return isinstance(value, str) and value in _OWNED_CONTEXT_PALETTES
    if path not in ("light", "depth"):
        return False
    if not isinstance(value, str):
        return False
    if path == "light" and value in (*_LANDMARK_LIGHTS.values(), *_STRUCTURAL_LIGHTS.values(), *_WEATHER_LIGHTS.values()):
        return True
    if path == "depth":
        # A combined depth plan is only owned if *every* exact sentence was
        # one of our known proposals; arbitrary user prose can't be retired.
        known = {_LANDMARK_DEPTH, _ARCHITECTURE_HEAD_SPACE, *_SPACE_DEPTH_VARIANTS, *(row[1] for row in _EFFECTS.values()),
                 *(row[1] for row in _STREET_EFFECT_VARIANTS), *(row[0] for row in _LEGACY_EFFECTS.values())}
        known.update(part+"。" for part in (_NEAR_CURVE_DEPTH+_NEAR_COAST_DEPTH+_COAST_NO_SKY_DEPTH+_NEAR_COAST_NO_SKY_DEPTH+_NEAR_CURVE_NO_RAIL_DEPTH).split("。")[:-1])
        sentences = [part+"。" for part in value.split("。")[:-1]] if value.endswith("。") else []
        return bool(sentences and len(sentences)==len(set(sentences)) and set(sentences)<=known)
    return (value in (_NEAR_COAST_LIGHT,_COAST_NO_SKY_LIGHT) or value == "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。" or any(value in row[1:] for row in _LEGACY_EFFECTS.values()) or any(
        value == candidate for row in (*_EFFECTS.values(), *_STREET_EFFECT_VARIANTS)
        for candidate in (row[2:4] if path == "light" else (row[1],))
    ))


def _excluded_effect_context(scene, context):
    if not context:
        return False
    from .author_facts import excluded_carriers
    forbidden = excluded_carriers(scene.get("fields",{}),scene.get("goal"))
    return bool(forbidden & _context_exclusion_targets(context["kind"], context.get("cue","")))



def _street_effect_family(cue):
    return "station" if cue in {"车站", "站台"} else "street"


def _site_recipe_owners(path):
    """Static recipe ownership, not a cache of any scene decision."""
    owners = {}

    def register(phrases, kind, cue=None):
        for phrase in phrases:
            owners.setdefault(phrase, set()).add((kind, cue))

    # Night and rain are condition overlays, not independent physical sites.
    # Their separate lighting/negative guards still apply.
    for kind, row in _EFFECTS.items():
        if kind not in {"night", "rainstreet"}:
            register(row[2:4] if path == "light" else (row[1],), kind)
    for cue, row in zip(_EFFECTS["street"][0].split("|"), _STREET_EFFECT_VARIANTS):
        register(row[2:4] if path == "light" else (row[1],), "street", _street_effect_family(cue))
    for kind, row in _LEGACY_EFFECTS.items():
        if kind not in {"night", "rainstreet"}:
            register(row[1:] if path == "light" else (row[0],), kind)
    return {phrase: frozenset(sources) for phrase, sources in owners.items()}


_SITE_RECIPE_OWNERS = {path: _site_recipe_owners(path) for path in ("light", "depth")}


def _stale_registered_site_effect(path, value, context, evidence):
    """Compare exact generated recipe ownership to affirmed current carriers.

    Only an explicitly different physical site proves a stale proposal. A
    compatible secondary carrier in a mixed scene is enough; changing primary
    reading priority or retaining a generic scene effect is not a conflict.
    """
    if path not in _SITE_RECIPE_OWNERS:
        return False
    current = [part for part in evidence["components"] if part["state"] == "affirmed"]
    if not current:
        return False
    kinds = {part["kind"] for part in current}
    if context:
        kinds.add(context["kind"])
        kinds.update(part["kind"] for part in context.get("components", []))

    street_families = {_street_effect_family(part["cue"]) for part in current if part["kind"] == "street"}
    # A generic garden plan remains usable when a flower garden is confirmed;
    # it does not assume extra flowers or require a particular plant species.
    if "flower_garden" in kinds:
        kinds.add("garden")

    def supported(owner):
        kind, cue = owner
        return kind in kinds and (cue is None or cue in street_families)

    # A depth value may combine several automatic recipes. Every exact
    # site-specific clause must still have its carrier.
    return any((phrase == value if path == "light" else phrase in value)
               and not any(supported(owner) for owner in sources)
               for phrase, sources in _SITE_RECIPE_OWNERS[path].items())


def _excluded_owned_effect(scene, path, value, *, context, evidence):
    """Detect raw edits that exclude a carrier previously used by a plan.

    Context selection ignores the now forbidden node. Check exact old recipes
    rather than losing the stale-author conflict along with that node.
    """
    from .author_facts import excluded_carriers, visual_exclusion
    from .default_visual_vetoes import frame_clearance_vetoes
    # This caller has already proved exact source ownership; a newly
    # contrary author instruction cannot reuse an old automatic background
    # relation. An ordinary revise may retire it, while raw edits must not
    # deliver an unreviewed opposite plan. Explicit depth is never removed.
    vetoes = frame_clearance_vetoes(scene) if path=="depth" else {}
    if "frame_head_background" in vetoes:
        return True
    if _stale_registered_site_effect(path, value, context, evidence):
        return True
    if path=="depth" and _ARCHITECTURE_HEAD_SPACE in value and not (
            _architecture_head_space(scene,vetoes) and any(part["kind"]=="architecture" and part["state"]=="affirmed"
                    for part in evidence["components"])):
        return True
    if path=="depth" and any(t in value and t != _wide_reader_depth(scene, context) for t in _SPACE_DEPTH_VARIANTS):
        return True
    if ((path == "depth" and any(t in value for t in (_NEAR_CURVE_DEPTH,_CURVE_DEPTH,_NEAR_COAST_DEPTH,_NEAR_COAST_NO_SKY_DEPTH,_NEAR_CURVE_NO_RAIL_DEPTH,_CURVE_NO_RAIL_DEPTH))) or (path == "light" and value==_NEAR_COAST_LIGHT)) and not _near_curve_view(scene):
        return True
    if path == "depth" and any(t in value for t in (_NEAR_CURVE_DEPTH,_CURVE_DEPTH,_NEAR_CURVE_NO_RAIL_DEPTH,_CURVE_NO_RAIL_DEPTH)):
        if _curve_depth(scene, no_rail=any(t in value for t in (_NEAR_CURVE_NO_RAIL_DEPTH,_CURVE_NO_RAIL_DEPTH))) not in value:
            return True
    if visual_exclusion(scene,"flowers"):
        flower=_EFFECTS["flower_garden"]
        if (path=="depth" and flower[1] in value) or (path=="light" and value in flower[2:4]):
            return True
    components=evidence["components"]
    exterior={part["kind"] for part in components if part["state"]=="exterior"}
    current={part["kind"] for part in components if part["state"]=="affirmed"}
    for kind in {"gate","aperture"} - current:
        row=_EFFECTS[kind]
        if path=="depth" and row[1] in value or path=="light" and value in row[2:4]:
            return True
    # A different concrete authored site also retires an exact interior
    # proposal, rather than trusting its prior automatic source forever.
    stale_interiors=exterior | ({"library","cafe","museum","glass_hall"}-current if current else set())
    for kind in stale_interiors:
        row=_EFFECTS[kind]
        if (path=="depth" and row[1] in value) or (path=="light" and value in row[2:4]):
            return True
    forbidden=excluded_carriers(scene.get("fields",{}),scene.get("goal"))
    if "天空" in forbidden and (path=="depth" and any(t in value for t in (_EFFECTS["coast"][1],_NEAR_COAST_DEPTH)) or path=="light" and value==_EFFECTS["coast"][3]):
        return True
    if forbidden & {"栏杆","扶手"} and (path=="depth" and any(t in value for t in (_NEAR_CURVE_DEPTH,_CURVE_DEPTH)) or path=="light" and value==_NEAR_COAST_LIGHT):
        return True
    for kind, targets in _EXCLUDED_CONTEXTS.items():
        if kind=="aperture":
            continue  # exact component loss is checked above
        if not forbidden & targets:
            continue
        row=_EFFECTS[kind]
        legacy = _LEGACY_EFFECTS.get(kind, ())
        if path=="depth" and (row[1] in value or (legacy and legacy[0] in value)) or path=="light" and (value in row[2:4] or value in legacy[1:]):
            return True
    if path=="light":
        if "窗框" in forbidden and value==_STRUCTURAL_LIGHTS["窗框"]:
            return True
        kinds={row["kind"] for row in evidence["components"] if row["state"]=="excluded"}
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
    for path in ("light","depth","palette"):
        row=scene.get("fields",{}).get(path,{})
        value=row.get("value")
        if row.get("source")==_SOURCE and effect_value(path,value):
            owned.append((path,value))
    if not owned:
        return []
    evidence = scene_visual_evidence(scene)
    context = context_for(scene, _evidence=evidence)
    excluded = _excluded_effect_context(scene,context)
    dark = evidence["night"]
    issues=[]
    for path,value in owned:
        wrong_day = (path=="light" and dark and value not in (
            *_EFFECTS["night"][2:4], *_EFFECTS["night_shop"][2:4],
            *_LEGACY_EFFECTS["night"][1:], *_LEGACY_EFFECTS["night_shop"][1:],
            "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。"))
        wrong_palette = False
        if path == "palette":
            from .composition_policy import palette_author_facts
            wrong_palette = value != _context_palette(context) or any(palette_author_facts(scene).values())
        if excluded or wrong_day or wrong_palette or _excluded_owned_effect(scene,path,value,context=context,evidence=evidence):
            issues.append({"severity":"error","code":"SHOT_AUTO_EFFECT_FACT_CONFLICT","path":"fields."+path,
                           "message":"已有自动光影/空间/配色建议与最新场景事实不相容；使用 revise 或重新规划，不直接投送。"})
    return issues


def expected_effects(scene, family, policy, *, _context_evidence=None):
    context, evidence = _context_evidence if _context_evidence is not None else scene_context_for(scene)
    if (not context or policy["role"] not in _ALLOWED or policy["blocked"] or scene.get("refs")
            or scene.get("production", {}).get("reference_edits") or scene.get("production", {}).get("cast")):
        return context, {}
    palette = _context_palette(context) if _palette_allowed(policy) else None
    if context["kind"] == "night_unspecified":
        values = {"light": "只使用夜间场景已有的可用光源，保留暗部层次与人物轮廓，不补造日光或窗外天光。"} if not _EXPLICIT_LIGHT.search(_visible(scene.get("goal", ""))) else {}
        if palette:
            values["palette"] = palette
        return context, values
    if _excluded_effect_context(scene,context):
        return context, {}
    row = _effect_row(context)
    values = {"palette": palette} if palette else {}
    from .shot_language import METHODS
    composition = _value(scene, "composition")
    auto_method = str(scene.get("fields",{}).get("composition",{}).get("source","")).startswith("shot:")
    if family != "face" and (auto_method or not (isinstance(composition, str) and composition in METHODS)):
        if row:
            if context.get("components"):
                # Only distinct, actual named scene roles. Don't sum multiple
                # competing light directions or create new scene objects.
                parts=[_effect_row(part)[1] for part in context["components"]]
                values["depth"] = "".join(dict.fromkeys(parts))
            else:
                values["depth"] = row[1]
        elif context["kind"] == "named_landmark" and isinstance(_value(scene,"layout"),dict) and any(
                a.get("role")=="地标完整可辨" for a in _value(scene,"layout").get("anchors",[])):
            values["depth"] = _LANDMARK_DEPTH
    from .author_facts import excluded_carriers
    forbidden=excluded_carriers(scene.get("fields",{}),scene.get("goal"))
    if "depth" in values:
        if _near_curve_view(scene):
            near_depth=_curve_depth(scene, no_rail=bool(forbidden & {"栏杆","扶手"}))
            coast_depth=_NEAR_COAST_NO_SKY_DEPTH if "天空" in forbidden else _NEAR_COAST_DEPTH
            values["depth"] = values["depth"].replace(_EFFECTS["stairs"][1],near_depth).replace(_EFFECTS["coast"][1],coast_depth)
        elif "天空" in forbidden:
            values["depth"] = values["depth"].replace(_EFFECTS["coast"][1],_COAST_NO_SKY_DEPTH)
    if "depth" in values:
        from .default_visual_vetoes import frame_clearance_vetoes
        vetoes = frame_clearance_vetoes(scene)
        if "frame_head_background" in vetoes:
            values.pop("depth")
        else:
            if _EFFECTS["architecture"][1] in values["depth"] and _architecture_head_space(scene,vetoes):
                values["depth"] = values["depth"].replace(_EFFECTS["architecture"][1],
                                                       _EFFECTS["architecture"][1]+_ARCHITECTURE_HEAD_SPACE)
            if wide_depth:=_wide_reader_depth(scene,context):
                # Keep independent physical carriers in a mixed site. A
                # single new vertical side relation can replace generic depth
                # rather than repeat it. Preserve the coastal horizon guard.
                values["depth"] = values["depth"] + wide_depth if context.get("components") or (
                    context["kind"]=="coast" and wide_depth.startswith("画面")) else wide_depth
    authored_goal = _visible(scene.get("goal", ""))
    scene_text = _visible(_value(scene, "scene"))
    # Explicit light or weather is an authored direction, not permission to add
    # another source. In those cases preserve the existing light.
    if not policy["facts"]["eyes"] and not policy["facts"]["mask"] and not policy["facts"]["back"]:
        weather=evidence["weather"]
        # The weather changes the quality of a proposed existing source,
        # never proves a new hard lamp. Typed/author light always wins in
        # propose_scene_effects, including incompatible or locked light.
        if (weather["kind"]=="overcast" and context["kind"] not in ("night","night_shop","night_unspecified")
                and not _EXPLICIT_LIGHT.search(re.sub(r"阴天|阴沉天空", "", authored_goal+scene_text))):
            values["light"] = _WEATHER_LIGHTS["overcast:"+("near" if family in _CLOSE else "wide")]
            context = {**context,"weather":weather,"lighting_variant":"weather:overcast"}
        elif not _EXPLICIT_LIGHT.search(authored_goal + scene_text):
            variant = specific_light(scene,_context=context)
            if variant and context["kind"] not in ("night","night_shop"):
                values["light"] = variant[1]
                context = {**context, "lighting_variant": variant[0]}
            elif row:
                values["light"] = row[2] if family in _CLOSE else row[3]
    if values.get("light") in _EFFECTS["coast"][2:4] and ("天空" in forbidden or forbidden & {"栏杆","扶手"}):
        values["light"] = _COAST_NO_SKY_LIGHT
    return context, values


def propose_scene_effects(scene, family, policy, *, _prepared_context=None):
    context_evidence = scene_context_for(scene, _prepared_context)
    context, values = expected_effects(scene, family, policy, _context_evidence=context_evidence)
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
        elif path == "palette":
            if old.get("source") not in (_SOURCE, "direction:natural-snapshot") or old.get("value") != DEFAULT_NATURAL_PALETTE:
                skipped.append(path)
                continue
        elif path in fields:
            skipped.append(path)
            continue
        updates[path] = {"status": "specified", "value": value, "source": _SOURCE}
    if "light" not in updates and str(context.get("lighting_variant", "")).startswith(("landmark:", "structure:")):
        context = {k: v for k,v in context.items() if k != "lighting_variant"}
    evidence=context_evidence[1]
    receipt = {"context": context, "applied": list(updates), "skipped": skipped,
               "evidence":{key:evidence[key] for key in ("components","night","night_evidence","weather")},
               "actual_image": "not_inspected", "scope": "creative_design_not_scene_fact_or_measurement"}
    return updates, receipt
