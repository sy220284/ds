"""Reviewed whole-frame facts, distinct from actor properties and search text.

Catalogue records derive exact witnesses from frozen target/value digests in
the shared registry. Typed controls derive witnesses from their actual values;
a title, stale source ID, or an incidental object mention proves nothing.
"""
from typing import Any
import re

GLOBAL_TERMS = {
    'camera.angle': {
        'up': ('仰拍','向上仰拍','仰视机位'),
        'down': ('俯拍','向下俯拍','俯视机位'),
        'level': ('平视','平视机位','水平机位'),
        'vertical_up': ('垂直仰拍','正下方垂直仰拍'),
        'vertical_down': ('垂直俯拍','垂直顶拍','顶拍','顶视'),
        'low_position': ('低机位','地面低机位','贴地机位'),
        'high_position': ('高机位',),
        'over_shoulder': ('越肩','过肩','越肩取景','过肩取景'),
        'back_view': ('背面机位','背面视点','背面取景'),
        'direct_selfie': ('直接前摄','前摄自拍','直接前摄取景'),
        'mirror_selfie': ('镜面自拍','镜面取景自拍','镜面反射自拍'),
    },
    'framing': {
        'full_body': ('全身','全身入画','全身人像','人物完整入画'),
        'half_body': ('半身','半身人像','腰部以上'),
        'bust': ('胸上近景','胸上人像'),
        'long': ('远景','环境远景'),
        'medium': ('中景',),
        'close': ('近景',),
        'detail': ('特写','局部特写','局部景别'),
        'hand_detail': ('手部近景','手部特写','手部局部特写'),
        'foot_detail': ('接地局部特写','脚部特写','脚与地面接触特写'),
        'face_detail': ('面部特写','脸部特写','头像特写'),
        'collar_detail': ('领肩局部近景','领口结构特写'),
    },
    'light': {
        'window': ('窗光','窗面光','窗户光'),
        'hard': ('硬光','硬主光'),
        'soft': ('柔光','柔和主光'),
        'backlight': ('逆光','背光主光','后侧主光'),
        'rim': ('后侧轮廓光','侧后轮廓光','发丝轮廓光'),
        'table_lamp': ('桌灯','台灯','桌边灯'),
        'practical': ('画内实景灯','实景灯光'),
        'screen_spill': ('屏幕反光','屏幕补光','预览屏反光'),
        'raking': ('掠射光','表面掠射光'),
        'transmitted': ('透射光','背面透射光'),
    },
    'palette': {
        'mono': ('黑白','灰阶','纯黑白灰阶','黑白灰阶','黑白画面','灰阶画面','全幅灰阶','黑白摄影','灰阶摄影','全幅黑白','整体纯黑白','无彩色','低饱和黑白'),
        'chroma': ('彩色','全彩','全彩画面','彩色画面','高饱和色彩','强烈高饱和色彩'),
        'warm_cool': ('冷暖对照','冷暖对比'),
    },
    'scene': {
        'street_crossing': ('人行横道','十字路口的人行横道'),
        'coastal_steps': ('临海石阶','海边石阶','临海步道石阶'),
        'workshop_table': ('工作室操作台','工作室场景'),
        'library': ('图书馆','公共图书馆'),
        'market': ('街市摊位','市场摊位'),
        'platform': ('公共交通站台','车站站台'),
        'covered_arcade': ('有顶拱廊', '有顶连续拱廊'),
        'spiral_stair': ('旋梯', '螺旋楼梯'),
        'glass_greenhouse': ('玻璃温室', '玻璃花房'),
        'canyon_floor': ('峡谷', '峡谷谷底'),
        'lake_shore': ('湖岸', '湖边', '湖畔'),
        'arcade': ('拱廊',),
        'stairs': ('楼梯',),
        'greenhouse': ('温室', '花房'),
        'arch_portal': ('拱门','拱口'),
        'arcade_roof': ('顶面','廊顶','顶棚'),
        'arcade_opening': ('侧向开口','侧面开口'),
        'stair_tread': ('阶面','梯段','梯级'),
        'stair_opening': ('内侧开口','内侧弧形开口'),
        'stair_railing': ('栏杆','栏线'),
        'glass_enclosure': ('玻璃','玻璃面','玻璃顶面','玻璃外壳'),
        'glass_frame': ('框架','框架接缝'),
        'greenhouse_vegetation': ('植物','植被','植被层'),
        'rock_wall': ('岩壁','岩面'),
        'lake_water': ('湖面','湖水','水面','水域'),
        'lake_opposite_bank': ('对岸','远岸'),
        'lake_near_bank': ('近岸',),
        'canyon_floor_component': ('谷底','谷底地面'),
    },
    'focus': {
        'near_eye': ('近侧眼对焦','近眼合焦','眼部对焦'),
        'mirror_virtual': ('镜中虚像对焦','镜中对焦'),
        'through_glass': ('透过玻璃对焦','玻璃后实物对焦'),
        'prop_contact': ('接触点对焦','道具接触处对焦'),
        'face_and_hand': ('脸和手同时清晰','脸手同时合焦'),
    },
    'post': {'grain': ('颗粒','亮度颗粒','细颗粒','粗颗粒','粗重胶片颗粒'),
             'no_grain': ('无颗粒','完全无颗粒')},
    'style': {'photography': ('真实摄影','实拍摄影'),
              'illustration': ('扁平矢量插画','矢量插画','平面矢量插画')},
    'material': {
        'glass': ('透明玻璃材质','玻璃材质'),
        'ceramic': ('有釉陶瓷材质','釉面陶瓷材质'),
    },
}
GLOBAL_PARENTS = {
    ('camera.angle','vertical_up'): ('up',),
    ('camera.angle','vertical_down'): ('down',),
    ('framing','hand_detail'): ('detail',),
    ('framing','foot_detail'): ('detail',),
    ('framing','face_detail'): ('detail',),
    ('framing','collar_detail'): ('detail',),
    ('scene','covered_arcade'): ('arcade',),
    ('scene','spiral_stair'): ('stairs',),
    ('scene','glass_greenhouse'): ('greenhouse',),
}
GLOBAL_EXCLUSIVE = {
    'camera.angle': (('up','down'),('up','level'),('down','level'),('direct_selfie','mirror_selfie')),
    'palette': (('mono','chroma'),),
    'post': (('grain','no_grain'),),
    'style': (('photography','illustration'),),
    'framing': (('full_body','half_body'),('full_body','bust')),
}

GLOBAL_LABELS = {
    '机位':'camera.angle','拍摄角度':'camera.angle','镜头角度':'camera.angle',
    '景别':'framing','画幅裁切':'framing','构图裁切':'framing',
    '光线':'light','光影':'light','灯光':'light','配色':'palette','场景':'scene','后期':'post','对焦':'focus',
}

# Each record is classified by actual effect and owning scope. Cases with no
# affirmative canonical fact are still reviewed, but never assert invented
# global constraints. Numeric alternatives intentionally remain numeric
# values in one typed field; they are not synonymous techniques.
GLOBAL_REVIEW: dict[str, tuple[str, str, tuple[tuple[str, str], ...]]] = {}
def _review(identity, family, reason, *facts):
    if identity in GLOBAL_REVIEW:raise RuntimeError(f'duplicate global review {identity}')
    GLOBAL_REVIEW[identity]=(family,reason,tuple(facts))

# 15 camera-angle choices: position is not pitch, and view path is not lens.
a='camera.angle'
_review('angle-oblique-eye-level','camera_position','斜侧且与近人眼齐平；是机位高度而非精确俯仰，无水平角证明。')
_review('angle-front-selfie-elevated','camera_selfie','轻俯的持机自拍；与直摄角度、镜面路径分开。',(a,'down'),(a,'direct_selfie'))
_review('angle-low-near-ground','camera_position','贴地观察脚步，文本未明示上仰，不能推定俯仰。',(a,'low_position'))
_review('angle-step-side-elevated','camera_position','上一级台阶侧俯并保留站位；非垂直顶视。',(a,'down'))
_review('angle-over-shoulder-slight','camera_over_shoulder','双人观察者近肩作前景；与目标自身肩部观察有不同所有者。',(a,'over_shoulder'))
_review('shot-back-view','camera_orientation','从主体背后观察，正面五官不入画。',(a,'back_view'))
_review('shot-high-angle','camera_position','高于头部斜向俯视；非垂直俯拍。',(a,'down'),(a,'high_position'))
_review('shot-low-angle','camera_position','低于腰部微仰；区别单纯贴地位置。',(a,'up'),(a,'low_position'))
_review('shot-over-shoulder-context','camera_over_shoulder','主体自身斜后方越肩，不增加观察者；和双人过肩不是同一所有者。',(a,'over_shoulder'))
_review('angle-selfie-direct-front','camera_selfie','直接前摄、不经镜面，无已声明等效焦距。',(a,'direct_selfie'))
_review('angle-selfie-direct-front-wide-26eq','camera_selfie','同直接前摄路径；约26mm等效观感为附加光学约束，非物理焦距。',(a,'direct_selfie'))
_review('angle-selfie-direct-front-secondary-reflection','camera_selfie','直摄主体并保留侧边次级手机反射；不同于主取景经镜。',(a,'direct_selfie'))
_review('angle-selfie-intentional-mirror','camera_selfie','主取景通过镜面、左右以主体自身为准。',(a,'mirror_selfie'))
_review('precision-angle-vertical-up','camera_position','垂直向上，不与轻微仰拍或贴地等同。',(a,'vertical_up'))
_review('precision-angle-workplane-grazing','camera_position','沿已存在工作面掠视，不猜俯仰值。')

# Framing keeps distance and visible body portion independent.
f='framing'
_review('framing-waist-up','frame_extent','腰上中景，脸与动作手入画。',(f,'half_body'),(f,'medium'))
_review('framing-chest-up-headroom','frame_extent','胸上近景及头顶留白，不能推定完整半身。',(f,'bust'),(f,'close'))
_review('framing-environment-fullbody','frame_extent','头至鞋完整、支撑面和环境同框；距离未明定。',(f,'full_body'))
_review('framing-pair-action-medium','frame_interaction','双人肩脸同握点中景；不能按单人全身解释。',(f,'medium'))
_review('framing-hand-detail-join','frame_interaction','仅手与道具近景接触，脸不入画。',(f,'hand_detail'),(f,'close'))
_review('shot-environment-long','frame_extent','全身完整远景；小比例主体是明确设计意图。',(f,'full_body'),(f,'long'))
_review('shot-narrative-detail','frame_interaction','局部关键物与接触手，脸出画；不同于头部特写。',(f,'hand_detail'))
_review('precision-frame-ground-contact','frame_extent','脚和承托面的局部特写，保留接触端点。',(f,'foot_detail'))
_review('precision-frame-collar-construction','frame_extent','领肩结构近景，须有既有明确领肩衣装载体（含无人服装商品）；脸可作为参照但非焦点。',(f,'collar_detail'),(f,'close'))
_review('frame-selfie-direct-no-phone','frame_selfie','直摄取景使手机及反射留在画外，保留声明人物与背景。',(a,'direct_selfie'))
_review('frame-selfie-direct-secondary-reflection','frame_selfie','直摄主体，必须保留反射里的拍摄手机。',(a,'direct_selfie'))
_review('frame-selfie-mirror-phone-visible','frame_selfie','镜面主取景，反射手机完整可辨。',(a,'mirror_selfie'))
_review('frame-selfie-mirror-phone-cropped','frame_selfie','镜面主取景，手机及反射保持画外。',(a,'mirror_selfie'))
_review('frame-handoff-shared-light','frame_interaction','已绑定交接道具、双方真实握点和同一受光区域，不引入新光源。')

# Lighting: physical carrier, light quality and direction are independent.
l='light'
_review('light-diffuse-window','light_source','窗面侧前宽柔主光；不自行声称阴天。',(l,'window'),(l,'soft'))
_review('light-side-back-strand','light_source','少数发丝和远肩窄亮边，非整体逆光主光。',(l,'rim'))
_review('light-table-lamp-local','light_source','桌灯局部暖反射，另一侧仍环境光。',(l,'table_lamp'),(l,'practical'))
_review('light-cloud-cut-shade','light_source','阴天来自一侧，暗侧与亮侧软分离。',('weather','overcast'),(l,'soft'))
_review('light-screen-gentle-spill','light_source','预览屏只在指腹产生弱冷反光，不染整脸。',(l,'screen_spill'))
_review('precision-light-window-bounce','light_rig','绑定主体、窗面扩散和低位反射两束光；不等同单窗光。')
_review('precision-light-hard-with-negative-fill','light_rig','窄硬主光和吸光暗侧，不添补光。')
_review('precision-light-rear-split','light_rig','后侧主光及弱前脸回光，整体非局部发丝轮廓。')
_review('precision-light-raking-relief','light_rig','绑定实物低位掠射，要求纹理与真实材质。')
_review('precision-light-transmitted-edge','light_rig','绑定既有物件，只有已透光材质才出现透射亮层。')
_review('precision-light-practical-pool','light_rig','绑定暖画内实景灯附近物件，独立冷环境回光。')

p='palette'
for identity,reason in {
'palette-mist-brown-muted':'雾蓝灰大面、淡茶棕小面；比例不同于等面积冷暖。',
'palette-green-ivory-accent':'墨绿环境深部与米白边缘分离。',
'palette-olive-clay-zone':'低明橄榄灰背景及近物陶土红，点色位置明确。',
'palette-graphite-teal-breath':'石墨背景暗部与深青布料，保留真实受光。',
'palette-cobalt-red-yellow':'钴蓝主、朱红辅、明黄点；与橙蓝黄主次不同。',
'palette-dark-copper':'炭黑冷灰底和暖铜小受光面。',
'palette-ink-ochre':'纸白、墨灰、淡赭的局部笔触，不套摄影高光。',
}.items():_review(identity,'palette_literal',reason,(p,'chroma'))
_review('palette-warm-grey-tone','palette_literal','暖灰中性大面和明暗分离；无足够证据称明确多彩。')
_review('precision-palette-graded-achromatic','palette_mode','整幅中性灰阶，合并旧纯黑白灰阶入口。')
for identity,reason in {
'precision-palette-unequal-area':'只组织原色板已声明主辅点色，保留明确面积比及固有色，不额外固定70/25/5。',
'precision-palette-luma-separation':'保留既定色相，优化相邻轮廓明度。',

'precision-palette-bound-accent':'绑定已入画道具，把色板已有点色留在真实边缘。',
'precision-palette-color-edge-buffer':'相邻高纯色间用已有低纯窄带，和全幅低饱和不同。',
}.items():_review(identity,'palette_relation',reason)
_review('precision-palette-warm-cool-zones','palette_relation','只组织既有冷暖区域及中性缓冲，不另选色。',(p,'warm_cool'))
for identity,reason in {
'precision-palette-analogous-tide':'相邻蓝绿，主岩青、松针绿辅及雾青小亮面。',
'precision-palette-opposed-coral-teal':'青橙对照；贝灰作为过渡，非近等面积双主色。',
'precision-palette-split-violet-citrus':'蓝紫主、两个分开的暖邻色，不等权。',
'precision-palette-triad-clay-leaf-plum':'陶橙、叶绿及灰藤紫三色不同权重。',
'precision-palette-paired-cool-warm':'灰舟蓝及红檀棕近等面积，少量中性缓冲。',
'precision-palette-low-key-earth':'黑橄榄、暗莓灰、烟沙米的低明调。',
'precision-palette-wood-backdrop':'服饰色分配独立于现有暖木环境，不当光色。',
'precision-palette-metal-backdrop':'主体蓝绿铜棕与现有冷金属背景分配独立。',
'precision-palette-spring-clear':'纱纹嫩青、蜜杏白和花蕾粉，浅中明度。',
'precision-palette-traditional-misty-green':'竹月青浅绢白暖赭，异于春系粉点色。',
'precision-palette-vivid-color-blocks':'柿虹橙主、电石蓝辅、黄色点；与钴蓝主方案不同。',
'precision-palette-fluorescent-pinpoint':'酸绿色只落现有小标记，不推定发光材质。',
'precision-palette-vivid-on-deep':'低明靛黑大面与榴红主体对照。',
}.items():_review(identity,'palette_literal',reason,
    *((p,'warm_cool'),) if identity in ('precision-palette-opposed-coral-teal','precision-palette-paired-cool-warm') else ())

# Distinct focal planes and scene carriers, not interchangeable names.
for identity,reason in {
'focus-background-soft-context':'主体清晰、环境大轮廓保留；不指定具体眼或接触点。',
}.items():_review(identity,'focus_target',reason)
_review('focus-near-eye-crisp','focus_target','近侧眼和睫根锐利、远眼耳侧渐柔。',('focus','near_eye'))
_review('focus-prop-contact','focus_target','绑定道具与主要接触手，非脸部对焦。')
_review('focus-face-hand-separated','focus_target','脸及主动作手都可读，非极浅景深单点。',('focus','face_and_hand'))
_review('precision-focus-mirror-virtual-image','focus_target','对焦镜中虚像而非镜面。',('focus','mirror_virtual'))
_review('precision-focus-through-clear-glass','focus_target','对焦透玻璃后的实物，不把反射当实物。',('focus','through_glass'))
for identity,reason in {
'depth-rim-near-interior':'近门沿、人物和门内暗形三层。',
'depth-blank-floor-distance':'前空地、脚接触、中后低反差立面。',
'depth-oblique-table-plane':'近桌角、手道具及桌后空隙。',
'depth-soft-rear-plants':'叶缘避手脸、主受光层和背景叶团空隙。',
'shot-foreground-frame':'只从既有近物取一边，框景不添加门或叶。',
}.items():_review(identity,'depth_planes',reason)
for identity,key,reason in (
('scene-street-crossing','street_crossing','横道、人行道、等候区，明确不自动加车流行人。'),
('scene-coastal-steps','coastal_steps','临海石阶至平台、护栏与海平线，不预设天气。'),
('scene-workshop-table','workshop_table','工作台、储物和通行空间；工具必须已声明。'),
('scene-public-library','library','书架通道、借阅台、阅读位；不加读者或书名。'),
('scene-market-stall','market','摊台遮棚通道；货物人数沿已有设定。'),
('scene-transit-platform','platform','候车边界门区与安全距离；不自行添人。'),
('scene-covered-arcade','covered_arcade','连续拱口连接顶面，侧向开口与通路分隔；不同于书架通道或无顶柱列，不绑定光源。'),
('scene-spiral-stair','spiral_stair','阶面绕内侧开口上升，栏线随阶道弯曲且具垂直间隔；没有指定人物、旋向或机位。'),
('scene-glass-greenhouse','glass_greenhouse','明确选择玻璃外壳、框架和内部植被通行空区；不把一般温室解释成玻璃建筑，不声明天气、反光或光源。'),
('scene-canyon-floor','canyon_floor','两侧高起岩壁夹持谷底的狭长空间；与开敞海岸、一般坡地不同，不预设岩石颜色、河流或天气。'),
('scene-lake-shore','lake_shore','近岸与对岸围出湖面，水陆边界双层；不同于海岸石阶及海天线，不预设倒影、浪花或天气。'),
):_review(identity,'scene_location',reason,('scene',key))

# Exact structures present in the five selected R15 scene values. A site name
# alone does not prove these components.
R15_SCENE_COMPONENTS = {
    'scene-covered-arcade': ('arch_portal','arcade_roof','arcade_opening'),
    'scene-spiral-stair': ('stair_railing','stair_tread','stair_opening'),
    'scene-glass-greenhouse': ('glass_enclosure','glass_frame','greenhouse_vegetation'),
    'scene-canyon-floor': ('rock_wall','canyon_floor_component'),
    'scene-lake-shore': ('lake_water','lake_opposite_bank','lake_near_bank'),
}
for identity, components in R15_SCENE_COMPONENTS.items():
    family, reason, facts = GLOBAL_REVIEW[identity]
    GLOBAL_REVIEW[identity] = (family, reason, (*facts, *(('scene', component) for component in components)))

for identity,reason in {
'negative-no-layout-icons':'禁止后贴角标边框和拼接，不排除现实物理边界。',
'negative-no-plastic-skin':'禁塑料高光及磨平；不生成皮肤标记。',
'negative-no-unowned-limbs':'禁止多余及无连接肢体，保留真实接触点。',
'negative-no-imposed-watermarks':'禁止未声明品牌与水印，保留实际结构。',
}.items():_review(identity,'negative_constraint',reason)
for identity,reason in {
'visual-priority-local-contrast':'首读区局部明度差；不改焦点。',
'visual-priority-scaled-mass':'连贯主大形与附属小形；不改布局。',
'visual-priority-quiet-neighborhood':'降低首读邻域纹样密度；不加光斑。',
'secondary-read-prop-rhythm':'绑定已有次读道具，沿既有动作方向。',
'secondary-read-return-echo':'既定第二焦点与首读方向相呼应，不新增物件。',
'edge-treatment-clear-tangents':'主体与贴近背景线形成分离，不移动轮廓。',
'edge-treatment-corner-rhythm':'角部细碎短锐边减弱，保护必保元素。',
'edge-treatment-open-continuation':'允许裁切的次要轮廓延至画外，保留完整必保对象。',
'density-balance-concentrated-detail':'主焦点密纹与次读疏纹，不新增装饰。',
'density-balance-negative-contour':'已留白区域低频面与必要实体边界。',
'depth-organization-overlap-order':'只读取既有遮挡顺序而不新改遮挡。',
'depth-organization-distance-decay':'前中后反差衰减，不更改焦段/光圈。',
'depth-organization-parallel-planes':'近后层方向边与间隙，不加额外雾/散景。',
'story-cue-prop-use-evidence':'绑定实际道具及已说明使用痕迹，缺痕迹不新造。',
'story-cue-prop-contact-state':'实际接触/受力和当前动作阶段，不写未来动作。',
}.items():_review(identity,'composition_relation',reason)

for identity,reason in {
'precision-lens-actual-35mm':'物理焦距35mm，未声明等效焦距。',
'precision-lens-actual-85mm':'物理焦距85mm，有别于35mm。',
'precision-aperture-f28':'f/2.8，景深仍取决于焦距、距离和感光面。',
'precision-aperture-f8':'f/8，不能仅凭光圈断言全清晰。',
'precision-sensor-active-36x24':'36×24mm有效感光面。',
'precision-sensor-active-173x130':'17.3×13mm有效感光面。',
'precision-focus-plane-070m':'实际对焦距离0.7m，非相机到主体任意距离。',
'precision-focus-plane-3m':'实际对焦距离3m。',
'precision-coc-0020mm':'实际弥散圈0.02mm，不单独证明景深。',
}.items():_review(identity,'optics_numeric',reason)
for identity,reason in {
'precision-post-optical-lateral-color-fringe':'收敛非本色的外周紫绿边，不消真实色散。',
'precision-post-optical-stray-ghost-control':'收敛不存在的二次亮斑，保留实际炫光。',
'precision-post-highlight-rolloff':'只压近白过渡，不强加HDR或抹反射。',
'precision-post-shadow-chroma':'暗部无关彩点降弱，保留真实反射色。',
'precision-post-microtexture-protect':'真实纹理锐度上限与反相边抑制。',
'precision-post-neutral-reference':'局部中性锚点校正，不全幅改变冷暖。',
'precision-post-edge-hierarchy':'主叙事轮廓清楚，次要纹理稍退，不加暗角或虚化。',
}.items():_review(identity,'post_local',reason)
_review('precision-post-luminance-grain','post_local','已有中间调细亮度颗粒，亮留白和平色干净。',('post','grain'))

for identity,reason in {
'material-tone-matte-midtones':'哑光底色的宽转折及纤维暗面，非固有服饰色。',
'material-tone-satin-taper':'缎料窄高光与褶沟暗部，不能当金属反射。',
'ambient-color-overcast-cool':'朝外受光面浅青灰反射，仅环境参考；不反推天气。',
'ambient-color-wood-warm':'实际木面附近弱暖反光，不等同全图色板。',
'material-bound-clear-glass':'预先绑定真实玻璃表面，非任意道具变透明。',
'texture-bound-glass-edges':'同一已声明玻璃表面厚边折射，非材质替代。',
'material-bound-glazed-ceramic':'预先绑定真实有釉陶瓷表面。',
'texture-bound-glaze-detail':'同一真实釉面细微起伏，不创新缺陷。',
'material-bound-frosted-glass':'已确认半透明磨砂表面，散射使透后轮廓模糊，区别于透明玻璃的清晰透后成像。',
'texture-bound-frosted-glass-detail':'同一磨砂半透明玻璃表面的实际细颗粒与散射细节，不改透光类别或虚构损伤。',
'material-bound-unglazed-ceramic':'已确认无釉哑光坯体，宽缓亮暗转折区别于有釉窄亮带；不把两区釉层方法用于单一表面。',
'texture-bound-unglazed-ceramic-detail':'同一真实无釉坯体的原有细粒起伏，不假定孔洞或人为老化。',
'grading-neutral-material-fidelity':'中性影调、高光与暗部层次，非更改材质本色。',
}.items():_review(identity,'surface_or_reference',reason)

GLOBAL_ASSET_FACTS={identity:facts for identity,(_,_,facts) in GLOBAL_REVIEW.items()}

def r15_scene_exclusions(word: str, *, typed: bool=False) -> tuple[str, ...]:
    """Exact physical nouns, never a component modified by a new owner/detail."""
    # Legacy literal vocabulary already handles ordinary positive and
    # negative single terms. Add bounded exclusion syntax for the new scene
    # facts, including explicit offscreen and homogeneous noun lists.
    names = {phrase:key for key,aliases in GLOBAL_TERMS["scene"].items()
             for phrase in aliases}
    word = re.sub(r"^(?:场景|排除项|排除|负面提示)[：:]","",word)
    match = re.fullmatch(r"(?:不要|不许|禁止|避免|排除|不得|别|勿|不能|无|没有)(?:任何|所有|出现|有|添加|保留|拍到|显示)*(.*)",word)
    if match:
        body=match[1]
    elif match := re.fullmatch(r"(.+?)(?:不入画|不出现|不可见|在画外)",word):
        body=match[1]
    elif typed:
        body=word
    else:
        return ()
    tokens=re.split(r"、|以及|和|与|及",body)
    if not tokens or not all(token in names for token in tokens):
        return ()
    return tuple(names[token] for token in tokens)

GLOBAL_RETIRED={'palette-neutral-monochrome':('precision-palette-graded-achromatic','同一全幅无局部色灰阶效果；采用明确whole_frame/color_mode，保留明度和材料层次。')}
GLOBAL_FIELD_AXES={axis:axis for axis in (
'camera.angle','camera.orientation','camera.lens_mm','camera.aperture','camera.sensor',
'camera.focus_distance_m','camera.circle_of_confusion_mm','framing','light','palette',
'scene','focus','depth','negative','visual_priority','secondary_read','edge_treatment',
'density_balance','depth_organization','story_cue','post','material_tone_reference',
'ambient_color_reference','material','texture','grading',
)}

# Exact labels declared by bundled framing records (not arbitrary prose).
_SHOT_FACTS={
'腰上中景':('half_body','medium'),'胸上近景':('bust','close'),'环境全身':('full_body',),
'双人中景':('medium',),'手部近景':('hand_detail','close',),
'环境远景':('full_body','long'),'叙事局部':('hand_detail',),
'接地局部特写':('foot_detail',),'领肩局部近景':('collar_detail','close'),
}

def global_typed_facts(path: str, value: Any):
    """Yield actual typed facts (axis,key); preserve partial and bound spans."""
    if path=='camera.orientation' and isinstance(value,dict):
        pitch=value.get('pitch_deg')
        from .core.numeric import finite_number
        from .optics import pitch_elevation
        if finite_number(pitch):
            pitch = pitch_elevation(pitch)
            yield 'camera.angle','vertical_up' if pitch==90 else 'vertical_down' if pitch==-90 else 'up' if pitch>0 else 'down' if pitch<0 else 'level'
    elif path=='camera.angle':
        from .optics import declared_pitch
        if fact:=declared_pitch({'status':'specified','value':value}):
            direction,magnitude,_=fact
            yield 'camera.angle','vertical_up' if direction=='up' and magnitude==90 else 'vertical_down' if direction=='down' and magnitude==90 else direction
    elif path=='framing':
        from .shot_semantics import frame_axes
        axes=frame_axes(value)
        if axes:
            if not axes.body_conflict and axes.body in ('full','half'):
                yield path,'full_body' if axes.body=='full' else 'half_body'
            if not axes.distance_conflict and axes.distance in ('远景','中景','近景'):
                yield path,{'远景':'long','中景':'medium','近景':'close'}[axes.distance]
        if isinstance(value,dict):
            shot=value.get('shot')
            if isinstance(shot,str):
                for key in _SHOT_FACTS.get(shot,()):yield path,key
    elif path=='style' and isinstance(value,str):
        for key in ('mono','chroma'):
            if value.strip() in GLOBAL_TERMS['palette'][key]:yield 'palette',key
    elif path in ('palette','style','grading','post') and isinstance(value,dict) and value.get('scope')=='whole_frame':
        mode=value.get('color_mode')
        if mode in ('black_and_white','grayscale'):yield 'palette','mono'
        elif mode=='full_color':yield 'palette','chroma'
    elif path=='light' and isinstance(value,dict):
        rows=value.get('lights')
        if not isinstance(rows,list):return
        for row in rows:
            if not isinstance(row,dict):continue
            modifier=row.get('modifier');role=row.get('role')
            if modifier=='window':yield path,'window'
            if role=='practical':yield path,'practical'
            if role=='key':
                quality=row.get('quality');angle=row.get('azimuth_deg')
                if quality=='hard':yield path,'hard'
                elif quality in ('soft','diffuse'):yield path,'soft'
                if type(angle) in (int,float) and 105 < abs(angle) <=180:
                    yield path,'backlight'
                # Exact registered typed rig shape, not a label alone.
                target=row.get('target')
                if isinstance(target,dict) and target.get('kind')=='prop':
                    signature=(row.get('label'),modifier,quality,angle,row.get('elevation_deg'))
                    if signature==('表面掠射','grid','defined',-75,9):yield path,'raking'
                    elif signature==('后方透射光','diffusion','diffuse',158,18):yield path,'transmitted'
    elif path=='material' and isinstance(value,dict):
        controls=value.get('controls')
        if isinstance(controls,dict) and isinstance(controls.get('surfaces'),list):
            for surface in controls['surfaces']:
                if not isinstance(surface,dict):continue
                if surface.get('material')=='透明玻璃':yield path,'glass'
                elif surface.get('material')=='有釉陶瓷':yield path,'ceramic'

# Frozen reviewed target/value digests. Changed content requires re-review.
GLOBAL_ASSET_DIGESTS = {
    'scene-covered-arcade': '9e35d6364cd55e9409d6e49dfd8bd072371fcda7cd7210abfcdfb57e6e7c8fd8',
    'scene-spiral-stair': 'b49df7c869a6fd8a67265f9a8a1e03a76915bc5327286729abd16804f13b3781',
    'scene-glass-greenhouse': 'bc2935f712a331a183788118e3b5d20e6ee376c586897874bd719db12b1bc59b',
    'scene-canyon-floor': '5bac1d26e7b2a139be48a4aaee4f0db861da7dca6312a427ca266cbf14e6cede',
    'scene-lake-shore': 'f72b0cbde5f925fa90c7456ebf07d4b6bc66cf025bf65a95b8531792eb014760',
    'material-bound-frosted-glass': '3bba224ccb26b7c4c3346cf8624fbe896825e857e1f98a044073255b2f2527a8',
    'texture-bound-frosted-glass-detail': 'f39bbc9677ec213ae60c757979ed56fa09b4363d67cf855c7c2af1ddaf0f7c25',
    'material-bound-unglazed-ceramic': '777b43c639d0b6ca1dafaa53efbb4a5e1b69ecb92e4a6073d0d87973cd12ee87',
    'texture-bound-unglazed-ceramic-detail': '56384bfa67f220b745e1e420d438836e3fdd7e331d100bfbd8ae44818c9f8787',
    'ambient-color-overcast-cool': '0caa543ad3cd09d7ec17a5d1db54bcc08487bfb8d1df0629f93e1a1fbf9944e2',
    'ambient-color-wood-warm': '95511e4d94d3e9a378c45f0e3085f9c7b5aae1fd395342c7c6c47b2413896f43',
    'angle-front-selfie-elevated': '18f8a61cbdc30dcd961804668ba49b0513c1d9bd040ae2dfa7d1b792ac745240',
    'angle-low-near-ground': '305b2e29e0c3ada151404383d9501e55c76eac15b7caf3b0eb07c204cb8aea31',
    'angle-oblique-eye-level': '18558e9a5927256c50cf59532a39e2e144ae87a15fb4fd6811de5dd3d89a7363',
    'angle-over-shoulder-slight': '02fd6ba14f06ceed022057d376c391cf16f7ba045358e2cf18423adc3cf37df3',
    'angle-selfie-direct-front': 'a9ec4a5d047e6422f0ba413b4a79f9096994b095dbb4ee29ed51e0996dfd615e',
    'angle-selfie-direct-front-secondary-reflection': 'ae18aa0ea107fc67d182f48ee1ffd49ed043a9be64e50e307c83c36aa42b480d',
    'angle-selfie-direct-front-wide-26eq': 'f1ae3de84ebc920c368a52cdc13e55ab868c61ae91699fc290cb511e2a53ceb5',
    'angle-selfie-intentional-mirror': 'c05ee57de51e8df6d7f57c545570e40a39a5ebffac3d99b53a116616b086d0ef',
    'angle-step-side-elevated': '8977ceff6383d2510c94f6e03afefda8baf33ca2bdcad4e32066596507584348',
    'density-balance-concentrated-detail': 'e4f15af0ff8e9755d9a24a2d992d21c54c06edf605de13412f75aeadeb470156',
    'density-balance-negative-contour': 'ac3ffa19d91d2aeb4a6a2db88885b94499ac5b987f20db068807f832004b3b5d',
    'depth-blank-floor-distance': 'a0b470f24c008090454def2a1c2128bd868a54114e9c4a31b947e9cbc03992ae',
    'depth-oblique-table-plane': '10e0551fa087dbe759cda831e880dd2739dedcdf474f121812b538eb11622417',
    'depth-organization-distance-decay': 'c5ce899ed858541f1b91dbe44cbddcca435d7a3fcb305aa1845ad487e1d33370',
    'depth-organization-overlap-order': '64df4f6ebc83d9fe532c7cd457a1815bdd8eafe5d1eccb36255b9ebc7da9926a',
    'depth-organization-parallel-planes': '7357259acd05661cffb4fec4a640b58092277d1f0d958163b1737620db8b2f52',
    'depth-rim-near-interior': 'b50f4a1b8ff56f3a737462c88da491540a3c68097b35323afb472b6562581b54',
    'depth-soft-rear-plants': '3b13d9595fc6a5493eac438c2c600a51a082bedcf8b49d0b09ff4e54146d4c1e',
    'edge-treatment-clear-tangents': '7cac81314561047b68184409449214da72836a7f8dade0fad1a2fa561acac3c8',
    'edge-treatment-corner-rhythm': '097ef25975f27cc55c71fa92dc13496214d2a1cff11d1e9ce49e0a20260ab926',
    'edge-treatment-open-continuation': '07a5ebcdfa1639d42d06f1d26fb6a6ea00ccdbf4dae2f39abb1ee5c8ce84560a',
    'focus-background-soft-context': '1e244047d28c2dfb8403c104fd9c0a5280abab2fa5a1066fc70c26ac188d4ff9',
    'focus-face-hand-separated': 'a5c9002287746f039e59917f88cb674665c9a9e01284463b0fc05e28b53c8a03',
    'focus-near-eye-crisp': '6ba9f73e50945414adeca87aeb99a54e3bbac3dabd8905c2594d6824ca4b75c5',
    'focus-prop-contact': 'db9b357b9cc1d5e2ee60696ad3bbc13e1e2385fdd8e502a1a180b03b80337e84',
    'frame-handoff-shared-light': '206e1cebc48ec7170740788c2632c372786e8a6bad9ff6dde052d53d534f0717',
    'frame-selfie-direct-no-phone': 'f217b12f6a72f4b4220706267b52393762f18b5160e7d0fb8ff32e9622fcb7a3',
    'frame-selfie-direct-secondary-reflection': 'b867842c3db648444e0dd738e4b9fe36e255c7203f392dcac2a4842c05fb950b',
    'frame-selfie-mirror-phone-cropped': '29812e32c779a5b032cd63c4e4aeedbc13756150af4cbf51c9d8326941ccd78c',
    'frame-selfie-mirror-phone-visible': '5ef43a93ffb99cf983fa00cb0fc0612d4e3dc2323817947fa97ea855b3d7971f',
    'framing-chest-up-headroom': 'd482dd67d073c8d4055aecd79d3db07a5e8aed901d2cb4a11934f1fa67bb96e9',
    'framing-environment-fullbody': '95dae2a98909aecf7d6612177fee79ff7506455c3a94d5de7f01e18a94d2464f',
    'framing-hand-detail-join': '176c1bb61ea672ff2e18119bb9f50a932245f464597815caf1fd2de15adbbad4',
    'framing-pair-action-medium': '393c76705ee33806f25bef5b7ca3f2f4d3b7d11befb81c2c2d61f4e58dd0dfde',
    'framing-waist-up': 'b575e3dd1c8e41c27225e99a5eccddfa78a2732eb376823bed913ee37b02f1ca',
    'grading-neutral-material-fidelity': '6371a9e5583d495af2979288a177eb3779621ba18ee126af3429d7bbe6f4e74e',
    'light-cloud-cut-shade': 'e5ead6934ff5c914c3ab99dafc4815b04da9e94059b86eee0f4a951c28e1992d',
    'light-diffuse-window': '13c6777c3aad80106533bb22ec9854206969d396b081f499e450319584f1b50b',
    'light-screen-gentle-spill': '55f4a7d049c8803382145e8a74d564c2379dd272a89a7e0291173197136bfd17',
    'light-side-back-strand': 'a1d920c797f4de6a68082a0c71644e53d0675d2e7fa15b1a0ac1912858cc65fd',
    'light-table-lamp-local': '13c72a7b872b45de3deac584471ad99658099d08472c7c08920dd4a7cd465801',
    'material-bound-clear-glass': '4e702e85ed0ce9a0d72510773bde423243a20498410a9e74f8c93145cdcc5818',
    'material-bound-glazed-ceramic': 'c0c17e9c104580c0a166e7e2f43b7b7945f5a386035f0f558cda1f29b593408c',
    'material-tone-matte-midtones': 'b0c14b431a2e98d8f0512b937555d4adbfae4f899ccf5bd0b6ea770bfc7fd662',
    'material-tone-satin-taper': '3995db6cf3c51fb1cdfbab5bfd8fa497ed7c93f777d98f141e8014c7e843ef0e',
    'negative-no-imposed-watermarks': '062095378235ce62c4edf4626152d9ee0ed81fd23adafc01303cff417354fc33',
    'negative-no-layout-icons': '13830bca01e3e17741f892a8940022c1427cc6c116cb8eff62e6e723e49567af',
    'negative-no-plastic-skin': 'dbad6205dd1308000a46b8a39be469f77b52a80d31f0c0dd2684e1405a8ad6a5',
    'negative-no-unowned-limbs': '3201dd817466263f7a6d269bb78d49c0ce2f953b22d9281ffe2ac81705fb9cbe',
    'palette-cobalt-red-yellow': '36b4f4e2190c3d22b826873a3a19c74363a53b8fb3d8ac9056457f6e95b16482',
    'palette-dark-copper': 'c91faa2343633f17893604ba0e15fa3e70e6a5f3e07950aaddaad7d59c1cd446',
    'palette-graphite-teal-breath': 'c0886ee3c4167c7a76f4458f585c79f0df58ad44ac52be5d8e9f1d52a0934308',
    'palette-green-ivory-accent': '61de51f52f55511cc3d124b110e95ab326ac3eda67a7ff97ed9a644a23acffec',
    'palette-ink-ochre': '18e74bc7898becff346234642c8f31a94551675d35e5a80aedcf0ae75985bd53',
    'palette-mist-brown-muted': '71a42c987093d64ceb0fd85d73a4b95b612b5750ba01d4b432d8717c8792c0d5',
    'palette-olive-clay-zone': 'bc520a66d179183cf5e1b4285f20ef55039d2276a81f34756ce26ab0210b5e97',
    'palette-warm-grey-tone': 'bdf74aeae42126240839e5644b46d17c33878ec12799db38abddcd3c13fb2b04',
    'precision-angle-vertical-up': 'e7e9e59f5fbbf14b0ce44a8e28302428bd4b9eae1d634e18b9b8ad83106b02ca',
    'precision-angle-workplane-grazing': '7c0a8db729fde4ef0212991c853333ce71d7efdfc2743c4688866d552715facc',
    'precision-aperture-f28': '3c4fc63134bcc1539bc5674dd715a44b70541ddae1fc5b957945929949aa645a',
    'precision-aperture-f8': 'ed244c23de1e5edaec6027cb76592209d2ed528fadeaee58b62b80c6765ac6c2',
    'precision-coc-0020mm': '3a01552e678d874cbeff0b5b9ca34b8f6d32a38b4c60483c1198f12afb0529cd',
    'precision-focus-mirror-virtual-image': 'fb683c1d551115796de564cafd0be4d2d2f0a7a38f9f818482cc21e35411177c',
    'precision-focus-plane-070m': '3c0b28c4a1c9334d71dbe0ea76f6e6a48859ed3433b0564676ee47debbd9e0f1',
    'precision-focus-plane-3m': '31510e6438eb23df579d741f86ef08186fde19d73f8801a99ce90567d2afdd3a',
    'precision-focus-through-clear-glass': 'c4bb97be9a9e279113bb6ab5386cee940a7ef9491b94f94b5cd17937b4741107',
    'precision-frame-collar-construction': '7ad46e7bc355cbbc2173890e03e5e8cb2d2a9d78fa00b86e9e28486cbbffaf18',
    'precision-frame-ground-contact': '0c9e188d36231a7d177ed6d1800522afe2ca8d3050c4b55fb3944e30529bfb73',
    'precision-lens-actual-35mm': '6da9dc3accfeaf0d82f6416d93213626fc53d8b8c67e3847675009bc45644939',
    'precision-lens-actual-85mm': 'b68477f12000578ad1551a473e61af8fb259170f04bb419a810c92c8fd3be0fd',
    'precision-light-hard-with-negative-fill': '9e94f77a71c63f79d2be091830d55e9f8a67e067e5866af91b3ac192fd882d09',
    'precision-light-practical-pool': 'e6c6d747f2d234f98cb3866db59139357fe3b32a423e101bbc81da98e85ed598',
    'precision-light-raking-relief': '10addd197deb97e4197504ee50202c977609b58f7809805bd9a204451bec3905',
    'precision-light-rear-split': 'd0bc351c761f06cfa546dcc8e09e49d605d2ede7ff02a078e77b23b5ef711d02',
    'precision-light-transmitted-edge': '38dd2756c78d5607343705dedc93694cc98ba769ac13a6594624a0bf0f38c0e7',
    'precision-light-window-bounce': '588a567d3e3774a25091caa3072aace701b4f70748bf45334ab248becdfad4d4',
    'precision-palette-analogous-tide': '3f10f0362bdd474b9ffa47701a3f04414d8a5a39c521c08faab4c67c2bf762a6',
    'precision-palette-bound-accent': 'e8c05b04637b5cc674dfd40936ba1040bbd55df4e336b7bb5241186e39589d95',
    'precision-palette-color-edge-buffer': '0a2f06ff1408e199c301dd77a145a76520fecbdb0dc8427e3cd2f75ac0b5cb66',
    'precision-palette-fluorescent-pinpoint': 'ca0f4e92aceab8ca448839ddcbbc0531ff0a5d451e6427932b90b86ed1577d80',
    'precision-palette-graded-achromatic': '8d4c8339136b8bac5be517be2755c79e15b2cf1ea3dab579a994f27b5e0ae2ac',
    'precision-palette-low-key-earth': 'e0e1776386b8cb79c588094b3dfc0c3b16f574ffe21e37d114b335af73822353',
    'precision-palette-luma-separation': 'ee88ca56495bf823779a00216430cae88a2790f8b1a8026ee25af4a15e2a4c6d',
    'precision-palette-metal-backdrop': '0d26b653ab700665df80cf3b5b424b405f2c70c75d81bdaa69faf8fe5002518a',
    'precision-palette-opposed-coral-teal': 'e208abe633151b8480ff3d6f53b7b95a7b95a53929fa96c205ad016df53540cd',
    'precision-palette-paired-cool-warm': '7939beec18d10e2284d04aa79ff61805e1504e799fe592359d01400035e5fbab',
    'precision-palette-split-violet-citrus': '1da6d725090dc40aa883dfa9ab002ed0166e224a450515177ba253f20c09d6bb',
    'precision-palette-spring-clear': 'c62997d939605c3ce2b98b98f9c36d7158049e704aa2d89216876042a52a3cdc',
    'precision-palette-traditional-misty-green': '5ef1df12b0a06fed5b6a994836130ba898474782a36a267867da50f4339383c2',
    'precision-palette-triad-clay-leaf-plum': '68e88141280d06d1f3412f64368cd29d2634888a2ec6acb9ecd1df5f5eff3bb6',
    'precision-palette-unequal-area': 'cbfdd1d8e5b9b99e33690bf39c8837fd1a6661aa362a9e3437033b48f3714b49',
    'precision-palette-vivid-color-blocks': '7b08475e87ecf0d9c828d4e73fd743f8ba48ce1172419cf7656ab020b2716c08',
    'precision-palette-vivid-on-deep': 'ee83955cf3aa8d4f065c55cba2df5047f6505c55f34aeb19a51c630ec3d86239',
    'precision-palette-warm-cool-zones': '4755269b3f972541426df2c36f42dcdd94f3666bc3ef74a20772a3ed76a4353d',
    'precision-palette-wood-backdrop': '94206303bdc44ef8130bcb08dc0d41ba0109bafba5279a44c9af86a9788f6e64',
    'precision-post-edge-hierarchy': '755aa2ead9d873a273d00eddcb659220c17f77c3f70d59514e3651c8117830d0',
    'precision-post-highlight-rolloff': 'f50f257af458de700f9694abf93a96b9f9c36dd7b88b2cf20ef45096e24e8757',
    'precision-post-luminance-grain': '7ea9a9851089207dc645fed95679d75862065c7e0a31dae62ee750a754d5402d',
    'precision-post-microtexture-protect': 'd46f7c0a52aea31dbfba473fca4a62d5f12657a0f8230529e8883f66739983e5',
    'precision-post-neutral-reference': '19e6c96e58b6ebfe17db18c41460da9bb35c004972d9f722e7f66a60a9c5a74c',
    'precision-post-optical-lateral-color-fringe': '6d54cdd9e5a9a88dcb6eb1192210711b6b958a8ead3c88784dd6fa648ce1c3b8',
    'precision-post-optical-stray-ghost-control': '155475efe705017f2abbc3d7f08516542cd1f582ca638b89629d302d983f6e97',
    'precision-post-shadow-chroma': '9053be0751cf57fb4cc77ccb3d8828ae3bfccd14c8a85944644d817345d6cd57',
    'precision-sensor-active-173x130': '2e9c0bd71b670b5c444247278028a725a573b07e96670fbee77a69829e5b6cff',
    'precision-sensor-active-36x24': '26966ff72e5916129218610cd09ba9453570c49ec2b7a668df65de5f0401e40d',
    'scene-coastal-steps': 'e545153d9b085df02a846c1ad770e5b94ffb0d7b3ad9544dff082c6c25ba1dbf',
    'scene-market-stall': '2102d402f0c28822f820cc810f417bb66e87249eb101d19c6e93a137718f18df',
    'scene-public-library': 'c67f9d2dca717c6b2e4019cb75e5929af2f4bb2172e08a04082584b5b64b6bbb',
    'scene-street-crossing': '4c29276a2348cd929462e03e39dc5d14dea1cc9b159e703a0f56a7db1d5ba5f3',
    'scene-transit-platform': '6ca3adb09ab875b5b2c3feb75d5734e33bf1498238f0bc4a1387679cd604c090',
    'scene-workshop-table': '77470d60524bb0d753fb151075a7842621c5ef8aac83f4978b4c3764445bd1d0',
    'secondary-read-prop-rhythm': 'b6620823494885110e07b1653f595ac9d181f744ff54ae04e8f25503985f8859',
    'secondary-read-return-echo': '9c15279afe61c60981ecc60d51c636a2638b52c057cc3ccd2b359be2a2cd08d7',
    'shot-back-view': 'c83c5d70b99e3d73e53c77af3c9f3be7c071403644e6221201da77e779c64a67',
    'shot-environment-long': '0c2740dca4fa71bccbd21c68747327564bc78c10e3cc1cc201278806c38f896f',
    'shot-foreground-frame': 'fecb00c0cf1e08d9dee3e9069e595aeed1cd35feb8fe2a86422a636a9da1bf5e',
    'shot-high-angle': '2ddcfa1edef4b68129ddee6407c62dd60d895f3dbbdf7643f3aec359fd75d486',
    'shot-low-angle': '1d90724a588f6e8515d8b466b18dc7fbf7439deceb0823e5f52a23b3433caa0f',
    'shot-narrative-detail': 'b5591b5ea9a400624693c4fbcafab72e91331548ae2bcec599c5f7b6b835a8cc',
    'shot-over-shoulder-context': 'e8ebc427bbb8223be460c278099e4da309f3cecb8f3689321ee22b96738bd072',
    'story-cue-prop-contact-state': '1de2e5cca755b2545e484885425ecf0703e92af0b71997ed0282afc5b9b8c81b',
    'story-cue-prop-use-evidence': '8ed14f8a3eafdcd92311d44c4537afdb58852d542fe5e63f740fa94e3268d340',
    'texture-bound-glass-edges': '6f99607be9af5b4b0cd4631724a17ca2eb4b5b57c4d67364bc2137e57fbe4335',
    'texture-bound-glaze-detail': '570f7cc5db5b8fb75f0a31f6856e118c08b4f812e7bdcd63b3439f0ad4facafe',
    'visual-priority-local-contrast': '00a4da2c512e1babe0495bf1bd56701f6af241f47ebf3b4a6481e6dfb1b7f94d',
    'visual-priority-quiet-neighborhood': '2aaa6081185619b129846a175ecfd6c664d328b8ab6ee97bb7b66bfb1e4c5386',
    'visual-priority-scaled-mass': '1548219c00436eaf24d7d0f4d27fd4f5c3bc3bae0f8fb7ab6ae0ffdcf507fe8e',
}


def global_record_digest(row: dict) -> str:
    """Freeze full reviewed records, including applicability and bindings."""
    import json
    import hashlib
    return hashlib.sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

GLOBAL_RECORD_DIGESTS = {
    'scene-covered-arcade': '21ba639f1da2de3e375101491f26d0c8856111a5bc58d4ce17d2b1e7b554f1f1',
    'scene-spiral-stair': '0bcb774560c2c60da69088d6499c0013dff91206bb910ce9c9b9c6dd446cc6fd',
    'scene-glass-greenhouse': '8ec018bbace4427d8b2933df0afeb1b78083f472d2f5a2e972773ebe9580e997',
    'scene-canyon-floor': 'ac8ef34e1b7a16748df2c43a65a9008c499da90b92be5608b214389ec9de8383',
    'scene-lake-shore': '7ef27d4e3e37c9aba1c4e42306d004f5d66579d0d5cc24be04f131766e0e2459',
    'material-bound-frosted-glass': 'e3fa9efa0b51488df8a3434a963ffd01f85ce9ccb41faf7bee8cda5ed402124b',
    'texture-bound-frosted-glass-detail': '7a6d88e72206a9c3a0b17b4a2e45db7b3c0fde6eb17a39b738095c44d788177e',
    'material-bound-unglazed-ceramic': '4e8afe8ab6ede4c56254b21b5783b0cf0201b1de52bee6155e6313296592c6c7',
    'texture-bound-unglazed-ceramic-detail': '44f96b5fab8fa8b29c6849effe7baaf76081392fab9b8c861ed51ca794c5577e',
    'ambient-color-overcast-cool': '3ddf3988f54c77a577fe9aa99b2ba607841921d0a43627360c199cbb5a8680f8',
    'ambient-color-wood-warm': '78d5171afc0bdcbe1b4dadfcf648c01e0ea37c5f76cc662835026c39e86ca3c8',
    'angle-front-selfie-elevated': '7adcbad84beb252f4baf17371362cf753bd808862e2bf71186092183daa0bc8a',
    'angle-low-near-ground': 'a78f877f3434c4f9c27071e191e8657c06bdded9afeb4da18d9ed1301dd4a0e0',
    'angle-oblique-eye-level': '4b0b4be1b9903edec59a458096feb32b863107284e6d95b7cdbdfe28181d422f',
    'angle-over-shoulder-slight': '5d04c2213958aafed069d3e7b578536eb01b05b806d8f9ae7e606d968cf066ea',
    'angle-selfie-direct-front': 'c3d684a52e5722c4a8f9beb335c4fa9816d9fd152abada5a6a53afddaa43ed96',
    'angle-selfie-direct-front-secondary-reflection': '80deed1e673f8e8cb546ba80b27b7c84c62e4e64de8f58328cbe1e83a5063927',
    'angle-selfie-direct-front-wide-26eq': 'be50e86b84ec3f57c8fbe64f08df79450633353c5d6e250c6d1d21d2f4052947',
    'angle-selfie-intentional-mirror': '91ddd3eb17f4f694ce3e92a505c58484a3b28771d5fc536ce6fc93c5e2a88581',
    'angle-step-side-elevated': '6fd8fd3b1060f6fd515255f7bdea91f468a4fb02a9fb69b300acafe7b9312cfe',
    'density-balance-concentrated-detail': '7abb3e9f470827983d12b408510e873ee9f4964814d4227dc5a4c7e340ce92a7',
    'density-balance-negative-contour': '56b40793a4079218428273dfaa139f4fe375db472d2a09e041575beaf68b94e5',
    'depth-blank-floor-distance': '0fdfccdef44b029f1ecec680f63cacd79b4cf639a5fe58aa9d34e7546fe74027',
    'depth-oblique-table-plane': '8e5ae672629bb235133debcd5e4f3790f0442ee8af19147ac30492c90fe7f1aa',
    'depth-organization-distance-decay': '723ed0091566ca591fa8b115cada312e16256d054ca5aa3db6d5980a0018df54',
    'depth-organization-overlap-order': 'ef29e158c756d26bcdd191173619f309bd6276c4853d8015347af1800d37a2fc',
    'depth-organization-parallel-planes': 'e65246e726285c029ce77154a9f42bce77d5afb2723e0af0cffe062c95656d7a',
    'depth-rim-near-interior': 'f7b816af0e1a7c76faa4c87066efe271d209b7e7318b5461b8c3634d1a392a4c',
    'depth-soft-rear-plants': '0cc557499ac6d74d7359dd86caf2c5ade50983632b32f2e5ee77161ce6943b50',
    'edge-treatment-clear-tangents': '83ed571ffb1f84ebc93f771298a039a7075358523b47095743d55b334fd1e50e',
    'edge-treatment-corner-rhythm': 'a47ff1e5b7c13a94692fefa69c8e8bfa68ff27d1579d40cd00783d10682562fa',
    'edge-treatment-open-continuation': '5ee706a37fa8110af51fdfbf647622b24aa68aa253a5c06a4c05a1fa227cfcaf',
    'focus-background-soft-context': '5e03a33d9c8cafa756d219229eaa268ec1929212f85e567eca19160d98f05bea',
    'focus-face-hand-separated': '257896920bb90003cba4b89ab1baeef6dda2399a2b39659df45a8ddf742be001',
    'focus-near-eye-crisp': 'a0730aa3e5b63d67b9e954ffdd8495876b38e282720677e2368c0ce9b6a7069c',
    'focus-prop-contact': '45c15904207bc16c4c6cf2d7368c8e3972d5dc5404c225a6e22b083c387c098f',
    'frame-handoff-shared-light': '749d9ee49da69d59709c545a0fec057c1343b7f94c89834faded3f5a1f5c881f',
    'frame-selfie-direct-no-phone': 'e9fe5c4c98b097df0262dc24d35fcd46423a2eb933b5c47dd85facb4462f3b86',
    'frame-selfie-direct-secondary-reflection': '507b3029fe7493505a06f3603fb3200cc804d7033009084d4855ff9739bfcd53',
    'frame-selfie-mirror-phone-cropped': '6834a24ee7752cef852c58ace0fc32f51a2b16bad06241c3a75190355de876f8',
    'frame-selfie-mirror-phone-visible': 'f82aedc9290c6d2216f3b085edd123b105be2a130e3b9ac1236cacd75b9ca67f',
    'framing-chest-up-headroom': '2c98a7bf231009e51d9d6ec22192a1e26411cc88a444c4a2859cd7826b483fa5',
    'framing-environment-fullbody': '02d4e8db6bcd0e284bb71cc12136dc081c6e27ee15b3c5ec7127cf581b718774',
    'framing-hand-detail-join': 'ad83499e61b7bbd208689b075ef773d0ce2a3ab9755ced66e4a6e90b455fa960',
    'framing-pair-action-medium': 'b0c1cca3b07a666b99012ac64c61cceb68e1855ac7dcf32c8598aac6c711216b',
    'framing-waist-up': '8d55442f3433f14683468f0050d357e2db3bb3e3b0ca2c6ba03526e12625c8cd',
    'grading-neutral-material-fidelity': '2e46dbd46e18f83bf5629576ec9a59047f18500277850a24546e871ec8efb984',
    'light-cloud-cut-shade': '8c54418bfe0865b074deb172db4b834ff64699f7a2fb7fe696de6580512e52a5',
    'light-diffuse-window': 'd76395d78535a3197e66ff920758766798efb76eedcf17b65b4277b1c22753c0',
    'light-screen-gentle-spill': '1568c5e38df633cfc13431023165eeb9151ba8156bf22bb51662fd73f17c7ba3',
    'light-side-back-strand': '0c1fca2c6e95d5335dff1e1e21427ecb957db54b8ab698b5bf6e6909ecc8f3ed',
    'light-table-lamp-local': 'c89a7ed73ac6b4ec4de875fd2b2c4fca1108095305da01f5372104763f517d6d',
    'material-bound-clear-glass': 'bd12a921101bf54593cf3f9c2273eba857f423e6c1c7e65ca490fd640f0b7dbd',
    'material-bound-glazed-ceramic': 'c1ad366f93cf58fe59b6f1bf83c664b3eb7fa76b43c7b10b6bb3764560e86f20',
    'material-tone-matte-midtones': '6c3013f09e33eb219dd949dc398ee28c14f3245f82bd5bf64a8e20adbb102fed',
    'material-tone-satin-taper': 'ed8c57e38a1839c0a629f7ae314a63975e5b83b91905f5c271ee0791305618d5',
    'negative-no-imposed-watermarks': '28fef0a1af9b1235ac15a7606bef1d430e75a4de4671ecf15675cbf6a562ecfc',
    'negative-no-layout-icons': '44baf5923b16036ef4fc7a5ef1d23a6a13e8a4f8c0fb35231a9a379ae36a346d',
    'negative-no-plastic-skin': '0620760f6d2d995db56897ee35ef4a75ef2b7c04fac4c8513e40c2f083b0941f',
    'negative-no-unowned-limbs': '4076fce872515fc649db175b0a58485562047eb8e8a1ae041cd9d86b3541bfd8',
    'palette-cobalt-red-yellow': '6b070a1fc30906f3e6a92378c0f631ee703636577736e6a22a0bacef17eb693b',
    'palette-dark-copper': 'ee7d4733845d73175a7474ff4b90d79245693277f4404c3af0a0985902b58040',
    'palette-graphite-teal-breath': '21f944c24b193134b68267d97cb3b7b587e11b67dd3196c5a795ad3baf2b2b6d',
    'palette-green-ivory-accent': '1b4a6504f0f77cd743a15befe0e2a9d6fd9b52949f0868274d913049eeef07ca',
    'palette-ink-ochre': '9cbae4ae28e3882061177bbd6d2d37ea47358a9bf15d4d5c385eace3f91f9918',
    'palette-mist-brown-muted': 'f505bc9a5e979853eebd0b62fbff47765f8538b53adc8bc42687a3e435ae7b57',
    'palette-olive-clay-zone': '22d878ffbce4b76f959c17cbbdbc14847ef766f60c554e876f90fe4aa658b09e',
    'palette-warm-grey-tone': '97d19e8be4661a29d3e38f883f16efe5042891de3183d3e92e52f819505f9c65',
    'precision-angle-vertical-up': 'aa48e36a90b75f305d91603d8ab1cc85ef37fa1b5c223c56a022af3bfdf99552',
    'precision-angle-workplane-grazing': '5593c0f43b2f9675feea48fed4cfbe0e802fdc4f6cdaa1fd045d32562980b7e1',
    'precision-aperture-f28': '7fae30d05759292a9bdf4f2ea41c83a8d3b7f0e7f0d081035dc423cbe1436c36',
    'precision-aperture-f8': '198fbc72a2cddbdd7fca01fa0fc12e1bafb0bade5e65127d0a0357567cec2a8b',
    'precision-coc-0020mm': '7bfaf4e99a8e7338b56615781782339cbed6b851dfc6caf7820057e0bb382886',
    'precision-focus-mirror-virtual-image': '995d82b18a012ca31c62b658a239d99fdbdf1674dd65391c342918604b8ba028',
    'precision-focus-plane-070m': 'b9dd38cf7d70ee4c057957f0a2d5ccb97ee79572b212c5d7fc451161442109a1',
    'precision-focus-plane-3m': 'bb16861feaf85fa16d78d007c8525d0bad4f48b0b7f4dc554574217ff0d7b52c',
    'precision-focus-through-clear-glass': '3aba6eab98b97ae996646303ac6fba4a58f03cfad0bafe086b766162d736b064',
    'precision-frame-collar-construction': '6a9518dd13b40350d9a570a992367bee953924da98be65bc49d83f15f990e8f5',
    'precision-frame-ground-contact': 'c1192359ab5c7c3139e9c357df8ff94b58b25fd10d0fe57def9dc5fbf9608214',
    'precision-lens-actual-35mm': 'a9d58529b303e797496fd6a3f1fe0b7148e7be24bb5c642dfc1cf3f636bf953c',
    'precision-lens-actual-85mm': '00c803de88789eed12a9c2dc9c992d49f3a895a8e3f927422dad324aca60ae3b',
    'precision-light-hard-with-negative-fill': 'c6b761093233a0b265b3d97854309ca638f419cf66b68b58ded9d63f4335fd28',
    'precision-light-practical-pool': '12ed6de4482421b265cab88c405f79f5a236af5ec4aa3fa1c543c8ec430a02fc',
    'precision-light-raking-relief': 'eed345f947db8b18b1fb4346282c0bfdadf82b8fd645451d86a590063fd97f76',
    'precision-light-rear-split': 'de24ab6dac7a031314389770a9105be348cd51c3120b975f4f56ec0f02e3390f',
    'precision-light-transmitted-edge': '58b428c6d4dbcab8e4c6ca1332c9d73a398accb1c4544a873bd7b1c5b913d5e6',
    'precision-light-window-bounce': 'c4dc22bd1dc3afc453ec205583e63771e1dc000952384a9fd05621a601d81bf8',
    'precision-palette-analogous-tide': 'fad67a4de7fd309044a76bec0991778a1de584dd2eb5792ae8308bf6ee0b3f51',
    'precision-palette-bound-accent': '55e4abf12a0af13c8eec83ff84adedfeb2509d057ee94d2e6c1c7294817e0684',
    'precision-palette-color-edge-buffer': '2cec164049ce27f8d39c5e86833bd91ad51dfd43f17211527fc1bb021657a3bf',
    'precision-palette-fluorescent-pinpoint': '90057104e7db573a5ae1d528605a250c6472c218468bc665e6c84cc0038a77f5',
    'precision-palette-graded-achromatic': '7d96a9e8454283c0c2272e148f6d58170c61e45a71d933e28c2ed0e7fa1f70f0',
    'precision-palette-low-key-earth': '100d38199f84b744294f643529d74ca5a63ea921b7aa0742287a339621495dda',
    'precision-palette-luma-separation': '55ea2015836d34e89883d6017e90f1c00591c2a11f80333c9bd4308d32da212f',
    'precision-palette-metal-backdrop': '39014f1f06ee27dcdd2e52f7c9bb21f6f88a1ec2119a1ba4b60d04867277c358',
    'precision-palette-opposed-coral-teal': 'aaeb27f5c25ba7354a6f58a35d244977115a5627b7ce2567b4d4fd1dd5e93ee4',
    'precision-palette-paired-cool-warm': 'd7a075ee245274a7c42c1219d7f16e7d7ef3871ab9a37d3fab7ead96bb66b82b',
    'precision-palette-split-violet-citrus': '3ea4c353899a90b470e7aa1b4a95df591e5ea157f54f438dbd88668aa0c5aff3',
    'precision-palette-spring-clear': 'd8ff32591a73f43e4f74ba6fee35942ee979de44c87379a2a10964fc8845bbbb',
    'precision-palette-traditional-misty-green': '0ddd7cc77e3e423fa0cc668e78322c33ef3eeed6f37a784e9bc7ce11d1e53896',
    'precision-palette-triad-clay-leaf-plum': 'f6863c644befdf77fbbc2f80b9a6851c41a0ebfd3c5d7d1a9a68c89b1b08b74e',
    'precision-palette-unequal-area': '91b8ad61684f951d0a428abd6338e5caa9c26852b8ec3b69297d13e98fbb3339',
    'precision-palette-vivid-color-blocks': '72cc42fa8d6513b053a5cd6afea20ae83745c6f6883015bb3b163fa3e73e98b8',
    'precision-palette-vivid-on-deep': '94968ce1f0dc60f1eabf7a264d89ac5ba0301f2cdf13bee3a2aefd6b54adca77',
    'precision-palette-warm-cool-zones': 'fe858876afd6526c90fc600403281963c02fb30c4badf567dc6665b17d364c70',
    'precision-palette-wood-backdrop': 'd89639cab9f6926b3d6cfce921b6d4d0a066fe419460d218f7c60b8e54ff9e7e',
    'precision-post-edge-hierarchy': '5f6f3cf516c2ffc39f3420b8dd6b9cb544425ab9fc2af1bec912faff688dedce',
    'precision-post-highlight-rolloff': '9795d6c8af8c562edf5a5f325983124a517454088a9519874a4e34ee1408a574',
    'precision-post-luminance-grain': '2794f12faa9ff8c6041b7f92b4e9abf23fb06caf0e2849b29d30348cb1a36d71',
    'precision-post-microtexture-protect': '3bc716cddcbbe334972d29e4166473b683bf1124695088b533d17a7a42025e62',
    'precision-post-neutral-reference': '9bfcb75c77c8ba3f4b809bee718d767706dd10243a5b33eb2168a0409f26787a',
    'precision-post-optical-lateral-color-fringe': '977cc3f54dce7b272c58cef0a537a5ea92dca92353d5e76db465347f4dc9e8b0',
    'precision-post-optical-stray-ghost-control': '966e4cce38c06466b077890d1ff262a649c72e1c70d9b2d710d9e7465e4a61c0',
    'precision-post-shadow-chroma': '1afd4e19cb441458bdc141f98c2d46f5b081c0b5bf5a340ec14cb3701f48a8ad',
    'precision-sensor-active-173x130': '9a8fe5a3b3bcd558553d445bd01f169a7355276bc5f11317e79b2dda69ae45a2',
    'precision-sensor-active-36x24': 'd7f99f185478d76728265fc1359d42407de47f2777eb091448e3e9b39fd88129',
    'scene-coastal-steps': '10eeef9d884fa569da2b1e6ce253139afa7e7301ab2429082d0219a868c7f9ed',
    'scene-market-stall': '433bdbed2a94840305b8860bb50dc443283bcbd7f6192674e76d08d43848a699',
    'scene-public-library': '7972c061673feb02842ebb2e44002d08d6461ba5f4462ecc81696e4468f834f5',
    'scene-street-crossing': '4a32d9235c6bc36ee90f2b4b12f9c5378463b79507073245441d4d8e74a0058e',
    'scene-transit-platform': '8768e6bcb018470ac9944b186fb8e18096eca2d79fb02da46e05ca8682be9dbf',
    'scene-workshop-table': 'b8648edae4500923a341da0697e4c38d1b6a5063f903dfe7c8e68497ff10f62e',
    'secondary-read-prop-rhythm': 'a60f67592c4f3bc61ac8713a0c03886e68a3b08c992c819a1d3bca86e39a5f01',
    'secondary-read-return-echo': 'e9e1d0280f037d66b92fc138a27dc145e1012526f3b2363d2b659afb426f805f',
    'shot-back-view': '1bcf7b2553c2026add1e7b94c7f5c6795b94358ffbd049c9e4a30d0eae8615dd',
    'shot-environment-long': '16787a41ae97670ca662adcddd1e3549261511a78bf88f87650abb661f78977c',
    'shot-foreground-frame': '57b9fb6e6ae43d185b8e1848cfdb80b955e30768e33d372aa4d5fe04a2e759c4',
    'shot-high-angle': 'd011f4d5c610ff48454a623d2f5a67c77d5f974ec6685409564a86f739bf6a93',
    'shot-low-angle': 'ec409944153856548ff06638fbf6ef15e7259ac2b5d14286da4125446b368a17',
    'shot-narrative-detail': '922e5c31654cdb49c7d9c1f52d97ee5c7913e4abe01a50961e6438fcb774d02d',
    'shot-over-shoulder-context': 'b6225e5e81a738fb159b4283e2ed79232db25f82fe7f9361de9176ddb3965808',
    'story-cue-prop-contact-state': '96cb8f4bd3e89b7a50add650f641d67d1d1636b9f5eb5ed1b898c54e3cd2e992',
    'story-cue-prop-use-evidence': '511ee7e15e6b18fc8bc6bc5e197acb64b59d389ec3bcf774819850f581e25de1',
    'texture-bound-glass-edges': 'c2df1ad1b255b7211361e0a35d25b227ea06a829561601b9790637e5e6a6eb3a',
    'texture-bound-glaze-detail': 'c261b532f46f21545628bfdbdd9285236320018c4592af38494d9d6cdd724c0d',
    'visual-priority-local-contrast': '2aa2e1bab4966da85b5690b36bf9426f2e1bc3c95acbc576c201d1979f203b88',
    'visual-priority-quiet-neighborhood': 'a206f11c4dbe0cbcde765affe8436bf73e7e2abada8115d7089d8648a9aa6a67',
    'visual-priority-scaled-mass': '91679e1656fdf65262bf5d51204627a9f59d399155f9945c3cc47e21dd934782',
}


_LOOK_FAMILY_LABELS={
    'palette_literal':'色板主辅点色候选',
    'palette_mode':'整幅色彩模式',
    'palette_relation':'可组合色彩关系（不替换色板）',
    'light_source':'光源与受光区域',
    'light_rig':'结构化布光组合',
    'post_local':'局部成像修饰',
}


def global_look_choice_metadata(row: dict) -> dict | None:
    """Expose similar control families without conflating distinct effects."""
    identity=row.get('id')
    if row.get('target') not in ('palette','light','post') or identity not in GLOBAL_REVIEW:return None
    # Search/presentation metadata is not part of the frozen asset content.
    record={k:v for k,v in row.items() if k not in {'kind','dimension','match','context_note','wardrobe_review'}}
    if global_record_digest(record)!=GLOBAL_RECORD_DIGESTS.get(identity):return None
    family,reason,_=GLOBAL_REVIEW[identity]
    return {'family':family,'label':_LOOK_FAMILY_LABELS.get(family,family),
            'variant_role':'additive_relation' if family=='palette_relation' else 'distinct_authored_candidate',
            'distinction':reason,'scope':'reviewed_authored_controls_not_pixels',
            'actual_image':'not_inspected'}
