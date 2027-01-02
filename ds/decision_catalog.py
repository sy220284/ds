"""Aesthetic mechanisms only: no subject, venue, action or prompt examples."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any
import re
import unicodedata

AXES = ('hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion')

# A use is a selected aesthetic responsibility, not a scene fact or a
# completed set of axis settings. Targets are optional design goals in the
# axis's wire fields; an empty target map keeps the mechanism in its own role
# rather than substituting an unrelated, more easily represented setting.
@dataclass(frozen=True)
class Use:
    role: str
    targets: dict[str, Any]
    scope_kinds: tuple[str, ...]
    requires: tuple[str, ...] = ()
    evidence: str | None = None


@dataclass(frozen=True)
class Technique:
    id: str
    axis: str
    label: str
    effect: str
    uses: tuple[Use, ...]

    @property
    def requires(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(r for use in self.uses for r in use.requires))

    def public(self) -> dict:
        return {'id': self.id, 'axis': self.axis, 'label': self.label,
                'effect': self.effect, 'uses': [asdict(use) for use in self.uses],
                'requires': self.requires}


def t(i: str, axis: str, label: str, effect: str, *uses: Use) -> Technique:
    return Technique(i, axis, label, effect, uses)


# Scope sets describe where the mechanism is meaningful, not a search order
# for choosing a carrier. A frame target is intent; specific mechanism
# evidence and local binding remain independent of that intent.
F = ('frame',)
FR = ('frame', 'region')
FRS = ('frame', 'regions')
FA = ('frame', 'region', 'regions')
R = ('region',)
RS = ('regions',)
L = ('light',)
FL = ('frame', 'light')
FK = ('frame', 'link')
FRK = ('frame', 'regions', 'link')
RK = ('region', 'link')


def u(role: str, scope: tuple[str, ...], requires: tuple[str, ...] = (),
      evidence: str | None = None, **targets: Any) -> Use:
    return Use(role, targets, scope, requires, evidence)


# A single registry: the following declarations own all active responsibilities.
TECHNIQUES = (
    t('single-focus','hierarchy','单一视觉中心','主视觉中心承担最高局部反差与清晰度，陪体仅辅助读图。',
      u('priority', F, priority='dominant')),
    t('ranked-focus','hierarchy','主次两级','先读主视觉中心，再沿既有方向或形态关系读取辅助区域。',
      u('priority', F, priority='balanced')),
    t('environment-focus','hierarchy','环境整体优先','整体空间结构先读，局部锚点在已声明主体关系下保持可辨。',
      u('priority', F, priority='environment')),
    t('contrast-focus','hierarchy','局部反差聚焦','将最强有效明暗差集中到主锚点，避免背景抢亮。',
      u('salience_contrast', FR)),
    t('isolation-focus','hierarchy','孤立突出','在重复秩序中由密度或尺度差建立一个明确的独立焦点。',
      u('salience_isolation', FRK, ('repetition',), 'isolation')),
    t('dual-focus','hierarchy','双焦点往返','双焦点有明确主次与关联路径，避免无序竞争。',
      u('attention_path', FRS, ('secondary_region',), 'dual_focus')),
    t('thirds','composition','三分构图','主锚点偏离中轴，开放空间与已声明方向相容。',
      u('anchor', FR)),
    t('centered','composition','中心构图','主锚点稳定在中轴，避免无意义边缘挤压。',
      u('anchor', FR)),
    t('asymmetric','composition','非对称配重','以位置、大小、明度和留白实现不等量平衡。',
      u('balance', FRS)),
    t('golden-ratio','composition','黄金分割','将主锚点及重要分界组织在不等面积分割上。',
      u('anchor', FR)),
    t('diagonal','composition','对角线','以倾斜阅读轴组织视觉动势，不改变主体自身动作。',
      u('path', F)),
    t('triangular','composition','三角稳定','三点建立稳定重心；只有实际可辨的三个锚点才形成三角。',
      u('skeleton', FRS, ('multiple_anchors',), 'triangle')),
    t('leading-lines','composition','引导线','利用已有线性结构将阅读引向主视觉锚点。',
      u('path', FK, ('leading_line',), 'lead_path')),
    t('radial','composition','放射聚点','多方向线条汇向同一主要阅读点，边缘保留回旋空间。',
      u('path', FRS, ('leading_line',), 'radial')),
    t('s-curve','composition','S 形动线','连续反折和停顿形成有节奏的纵深阅读。',
      u('path', FK, ('curved_path',), 's_curve')),
    t('c-curve','composition','C 形包合','开放一侧给出进入路径，弧线将视线导向内部锚点。',
      u('path', FK, ('curved_path',), 'c_curve')),
    t('z-path','composition','Z 形阅读','横向起读、斜向过渡、再次横读，强调层间接续。',
      u('path', FRK, ('multiple_anchors',), 'z_path')),
    t('frame-within','composition','框中框','仅利用已有框架边界集中阅读，关键轮廓不被切断。',
      u('frame', FK, ('frame_structure',), 'frame_boundary')),
    t('negative-space','composition','负形与留白','使用连续低信息区域与主锚点形成有意义的形状和面积关系。',
      u('space', FR)),
    t('corner-balance','composition','边角配重','小面积高权重与较大低权重区域构成偏轴稳定。',
      u('balance', FRS)),
    t('rhythm','composition','重复节奏','由已有同类形态的间距和尺度控制阅读速度。',
      u('rhythm', FRK, ('repetition',), 'repetition')),
    t('break-rhythm','composition','重复破格','在既有重复单元中以一次形态差明确注意力。',
      u('rhythm_break', FRK, ('repetition',), 'rhythm_break')),
    t('grid','composition','网格秩序','规则交点与间距建立一致的视觉尺度。',
      u('skeleton', FRS, ('multiple_anchors',), 'grid')),
    t('figure-ground','composition','图底分离','用轮廓与背景的明度、形态或色彩差获得稳定可读性。',
      u('separation', FRK)),
    t('closed-loop','composition','闭合回环','多个已声明锚点形成往返回路，主读与次读有先后。',
      u('path', FK, ('multiple_anchors',), 'loop')),
    t('five-grid','composition','五分法','用不等于三分的细分比例，精确组织边界距离和视觉配重。',
      u('anchor', FR)),
    t('harmonious-triangle','composition','和谐三角骨架','用对角斜线与相接次轴形成主辅结构，不凭空增加锚点。',
      u('skeleton', F)),
    t('l-frame','composition','L 形边角','已有相交边缘形成侧向进入与稳定底边。',
      u('path', FK, ('leading_line',), 'l_path')),
    t('t-junction','composition','T 形交汇','已有交汇结构引导阅读并区分承接与主方向。',
      u('path', FK, ('leading_line',), 't_path')),
    t('v-convergence','composition','V 形汇聚','两条已有倾斜线形成共同阅读点。',
      u('path', FRK, ('leading_line',), 'v_path')),
    t('open-close','composition','开合章法','以来回疏密、包合和开放区控制读图起伏。',
      u('space_rhythm', FRS)),
    t('count-white','composition','计白当黑','以留白自身的完整形状和重量参与图底平衡。',
      u('space_balance', FRS)),
    t('dynamic-symmetry','composition','动态对称骨架','用交叉斜线与分割组织面积关系，而非要求主体静态对称。',
      u('skeleton', F)),
    t('layered','space','前中后层次','主要层信息最清楚，近层不遮关键轮廓，远层适度简化。',
      u('depth_disposition', FRS, depth='layered')),
    t('scale-depth','space','尺度递减','依据既有远近层的相对尺寸建立透视，保留形体比例。',
      u('scale_cue', FRS, ('multiple_anchors',), 'scale_depth')),
    t('air-perspective','space','空气透视','有已声明的空气介质或远层时，远处反差与纹理逐渐降低。',
      u('atmospheric_cue', FRS, ('depth_layers',), 'air_perspective')),
    t('texture-depth','space','纹理梯度','已有纹理随距离变化，不增添材质或纹理种类。',
      u('texture_cue', FRS, ('texture_surface',), 'texture_depth')),
    t('high-distance','space','高远','以已声明的垂直层差形成向上的阅读路径，强调高度关系。',
      u('vertical_depth', FRS, ('depth_layers',), 'high_distance')),
    t('deep-distance','space','深远','以层叠、藏露和递进尺度组织向深处延展的阅读。',
      u('receding_depth', FRS, ('depth_layers',), 'deep_distance')),
    t('level-distance','space','平远','以水平延展及递减的层间反差组织空阔空间。',
      u('horizontal_depth', FRS, ('depth_layers',), 'level_distance')),
    t('flat-space','space','平面化','压低层间透视和明暗差，利用图形间距建立关系。',
      u('depth_disposition', FRS, depth='flat')),
    t('overlap','space','层叠遮挡','利用既有叠层，保留关键轮廓与辨识部位。',
      u('occlusion', FK, ('overlap',), 'overlap')),
    t('near-far','space','远近错位','既有近远锚点形态或尺度对照，避免贴边切线。',
      u('depth_offset', FRS, ('multiple_anchors',), 'near_far')),
    t('reveal','space','藏露关系','用已经存在的遮挡边缘建立局部露出和阅读节奏。',
      u('reveal', FK, ('overlap',), 'overlap')),
    t('eye-level','camera','眼高视位','以主体眼高为观察位置参照，俯仰独立设定；不指定主体头部朝向。',
      u('camera_height', F, height='eye-level')),
    t('low-angle','camera','低机位','降低视点，与需要的独立镜头俯仰共同确定透视。',
      u('camera_height', F, height='low')),
    t('high-angle','camera','高机位','提高视点，展开已声明空间层次；俯仰可独立设定。',
      u('camera_height', F, height='high')),
    t('overhead','camera','垂直俯视','用垂直观察显露平面关系，不推断原场景内容。',
      u('camera_height', F, height='high'), u('camera_pitch', F, pitch_deg=-90)),
    t('oblique','camera','斜向视位','从斜向观察获得前后轮廓差，保持主体真实比例。',
      u('camera_yaw', F, yaw_deg=30)),
    t('side-view','camera','侧向视位','视点相对主平面侧移，强调深度与轮廓关系。',
      u('camera_yaw', F, yaw_deg=90)),
    t('dutch','camera','倾斜画面轴','滚转角产生动态张力，不改变其他相机轴或主体姿态。',
      u('camera_roll', F, roll_deg=9)),
    t('wide-perspective','camera','广角空间','近远相对投影更明显，重要形体避开边缘异常拉伸。',
      u('view_angle', F, evidence='view_angle', focal_mm=28), u('projection', F, projection='perspective')),
    t('normal-perspective','camera','自然透视','用适中视角保留空间与形体的自然关系。',
      u('view_angle', F, evidence='view_angle', focal_mm=50), u('projection', F, projection='perspective')),
    t('telephoto','camera','远摄压缩','较远观察与较窄视角形成相对压近的层间投影。',
      u('view_angle', F, evidence='view_angle', focal_mm=90), u('projection', F, projection='perspective'), u('distance_compression', F, evidence='telephoto_distance')),
    t('fisheye','camera','鱼眼投影','以显著广视角和明确曲线投影产生形态张力；关键轮廓避开无意变形。',
      u('projection', F, projection='fisheye')),
    t('oblique-projection','camera','斜投影','保持主平面的形态关系，退深沿斜向轴表达。',
      u('projection', F, projection='oblique')),
    t('orthographic','camera','正交投影','保持平行线和相对尺度，不伪造物理镜头读数。',
      u('projection', F, projection='orthographic')),
    t('isometric','camera','等距轴测','三轴等尺度缩短，适合基于几何秩序的视觉设计。',
      u('projection', F, projection='isometric')),
    t('one-point','camera','一点透视','主要深度线条趋向统一灭点，强调纵深秩序。',
      u('vanishing_structure', F, ('leading_line',), 'one_point'), u('projection', F, projection='perspective')),
    t('two-point','camera','两点透视','两个水平消失方向形成可辨的空间角度关系。',
      u('vanishing_structure', F, ('depth_layers',), 'two_point'), u('projection', F, projection='perspective')),
    t('three-point','camera','三点透视','三个消失方向协调形体高度和深度，保留一致投影。',
      u('vanishing_structure', F, ('depth_layers',), 'three_point'), u('projection', F, projection='perspective')),
    t('reflection-view','camera','反射视点','利用已确认反射面建立次级视角，并避免直接视点与反射混淆。',
      u('reflection_view', RK, ('reflective_surface',), 'reflection')),
    t('shift-corrected','camera','移轴保形','保持关键垂线与空间关系，减少非设计性梯形变形。',
      u('vertical_correction', F, evidence='vertical_correction')),
    t('selective-focus','focus','主读清晰','主视觉焦域清楚，非必要远层适度虚化。',
      u('focus_distribution', FA, focus='selective')),
    t('deep-focus','focus','深景深','多层视觉关系都需可读；不以全幅局部锐化替代光学清晰。',
      u('focus_distribution', FRS, focus='deep')),
    t('layered-focus','focus','分层焦域','主层与辅助层有明确清晰度等级。',
      u('focus_distribution', FRS, focus='layered')),
    t('tilted-plane','focus','倾斜焦平面','沿已声明的实际平面安排清晰带。',
      u('focus_plane', FR, ('visual_plane',), 'visual_plane')),
    t('split-focus','focus','分区双焦域','已声明两个空间层共享可读焦域，中间过渡避免伪造清晰结构。',
      u('focus_distribution', FRS, ('multiple_anchors', 'depth_layers'), 'split_focus', focus='split')),
    t('edge-focus','focus','边缘反差优先','提高重要边界的辨识度，控制非重要边缘反差。',
      u('edge_clarity', FR)),
    t('macro-detail','focus','微观细节焦域','已有细节的可读范围优先，其余层不得假定增加纹理。',
      u('micro_clarity', R, ('texture_surface',), 'texture_surface', focus='macro')),
    t('near-focus','focus','近层选择性对焦','已声明近层可读，其余层依据距离退虚。',
      u('focus_distribution', FR, ('depth_layers',), 'near_focus', focus='near')),
    t('soft-frontal','lighting','正面柔光','前向柔和主光形成平稳层次，限制无意义背景抢亮。',
      u('key_direction', FL, key_azimuth_deg=0), u('light_quality', FL, quality='soft')),
    t('side-light','lighting','侧光塑形','主体可见表面的横向明暗梯度塑造体积。',
      u('key_direction', FL, key_azimuth_deg=-65)),
    t('split-light','lighting','分割光','清晰分离受光与未受光区域，阴影方向服从主光。',
      u('key_direction', FL, key_azimuth_deg=90), u('light_partition', FL, evidence='split_light')),
    t('rim-light','lighting','逆光轮廓','主要光线从后侧分离既有外轮廓，正面不过度补亮。',
      u('key_direction', FL, key_azimuth_deg=145)),
    t('silhouette','lighting','剪影','明背景衬暗主结构，仅保留已有可辨轮廓与最低正面层次。',
      u('silhouette_contrast', FR, evidence='silhouette')),
    t('rembrandt','lighting','伦勃朗光','仅在已声明相容面部受光面形成暗侧小亮区。',
      u('key_direction', FL, key_azimuth_deg=-45, key_elevation_deg=45),
      u('face_pattern', FL, ('face_receiver',), 'face_light')),
    t('butterfly','lighting','蝴蝶光','仅在相容面部受光面，下方形成对称短阴影。',
      u('key_direction', FL, key_azimuth_deg=0, key_elevation_deg=45),
      u('face_pattern', FL, ('face_receiver',), 'face_light')),
    t('hard-shadow','lighting','硬光影几何','阴影长短、方向、软硬随已有遮挡及受光结构一致。',
      u('light_quality', FL, quality='hard'), u('shadow_geometry', FL, ('shadow_carrier',), 'shadow')),
    t('negative-fill','lighting','负补光','保留自然受光面并减少暗侧反射填充，塑造明暗分离。',
      u('subtractive_fill', FA)),
    t('raking-light','lighting','掠射光','沿实际表面以局部明暗表现已有纹理的微小起伏。',
      u('surface_incidence', L, ('texture_surface',), 'raking')),
    t('soft-ambient','lighting','柔和漫射','利用可解释的宽广光源组织柔和渐变，保持主次分离。',
      u('ambient_quality', FL)),
    t('gobo','lighting','斑驳投光','只有既有遮光载体才形成连贯的亮斑与阴影。',
      u('pattern_projection', L, ('shadow_carrier',), 'shadow')),
    t('volume-light','lighting','体积光','只在已声明的散射介质与有方向光源中呈现体积层次。',
      u('volume_scattering', L, ('scattering_medium',), 'scattering')),
    t('bounce','lighting','反射补光','利用相容的已有反射面降低暗侧反差，不新增光源或染色。',
      u('reflected_fill', ('light', 'region', 'link'), ('reflective_surface',), 'reflection_fill')),
    t('spot-shape','lighting','局部亮区','限制受光区域，主锚点清楚且受光面与方向一致。',
      u('light_coverage', ('light', 'region'), evidence='spot_shape')),
    t('achromatic','color','黑白灰阶','以明度层级代替色相竞争，保持亮暗大形。',
      u('color_mode', FR, mode='achromatic'), u('color_chroma', FR, saturation=0)),
    t('analogous','color','邻近色','以相邻色相建立统一关系，主辅区明度可分。',
      u('hue_relationship', FRS, relationship='analogous')),
    t('complementary','color','互补色','互补色控制面积与视觉权重，不要求实体改色。',
      u('hue_relationship', FRS, relationship='complementary')),
    t('split-complement','color','分裂互补','主色与分裂互补的低权重区域形成对照。',
      u('hue_relationship', FRS, relationship='split-complement')),
    t('triadic','color','三角色相','以主次面积组织三类色相，避免三色等权竞争。',
      u('hue_relationship', FRS, relationship='triadic')),
    t('tone-on-tone','color','同色层次','以近似色相的明度与饱和度变化塑造层次。',
      u('hue_relationship', FRS, relationship='tone-on-tone')),
    t('muted-accent','color','低彩基调与点色','保持低信息区域克制，将已有强调色集中在关键阅读区。',
      u('accent_distribution', FRS)),
    t('warm-cool','color','冷暖对照','不同区域的冷暖关系服务主次，固有色不被统一覆盖。',
      u('temperature_contrast', FRS, temperature='mixed')),
    t('high-chroma','color','高纯色结构','用有明确面积差的纯色区域构成视觉节奏。',
      u('color_chroma', FR, saturation=.8)),
    t('simultaneous-contrast','color','同时对比','通过实际相邻色域的色相或明度反差增强辨识，而非改变固有色。',
      u('adjacent_color_contrast', ('regions', 'link'), ('secondary_region',), 'color_adjacency')),
    t('value-bands','color','明度分带','以清晰的明中暗大区组织彩色画面，颜色仍服从实际明度关系。',
      u('value_distribution', FRS)),
    t('neutral','color','近中性色','降低无意义色相竞争，保留固有色和有效明暗。',
      u('color_chroma', FR, saturation=.22)),
    t('selective-detail','texture','选择性细节','只突出已有重要表面的细节，非关键区域不过度锐化。',
      u('detail_distribution', FA, detail='selective')),
    t('micro-relief','texture','微观起伏','已有表面细纹随实际光向呈现，不生成新的材料结构。',
      u('surface_relief', R, ('texture_surface',), 'micro_relief')),
    t('material-contrast','texture','材质反差','依照已有不同反射特性建立层次，不更换材质。',
      u('material_comparison', RS, ('multiple_materials',), 'materials')),
    t('translucency','texture','半透明层次','仅处理已声明透光材质的边缘、厚薄与光线透过关系。',
      u('transmission_response', R, ('translucent_surface',), 'transmission')),
    t('specular-shape','texture','镜面高光塑形','相容反光表面的亮形跟随主光与表面形状。',
      u('specular_response', R, ('reflective_surface',), 'specular')),
    t('matte-finish','texture','漫反射质感','突出柔和明度转折；不把已声明镜面材质变成哑光。',
      u('diffuse_response', R, ('diffuse_surface',), 'diffuse')),
    t('directional-grain','texture','纹理方向','保留已声明纹理方向与表面曲率、透视的一致关系。',
      u('texture_orientation', R, ('texture_surface',), 'texture_direction')),
    t('clean-edges','texture','干净边缘','保留清楚关键外形，限制边缘过锐和人工描边。',
      u('edge_integrity', FR)),
    t('restrained','finish','克制成像','优先保护明暗过渡、物色和主要轮廓。',
      u('tonal_curve', FA, tonal_curve='natural')),
    t('cinematic','finish','电影层次','采用有层次的黑白场与局部对比，保护原有关键颜色。',
      u('tonal_curve', FA, tonal_curve='cinematic')),
    t('low-key','finish','低调影调','以主要暗形组织画面，保留关键亮部，不必压死暗区。',
      u('tonal_curve', FA, tonal_curve='low-key')),
    t('high-key','finish','高调影调','整体高明度但关键轮廓仍分离，保持亮部层次。',
      u('tonal_curve', FA, tonal_curve='high-key')),
    t('film-grain','finish','胶片观感','颗粒在适当亮暗区域轻微呈现，已有关键细节保持清楚。',
      u('grain', FA, grain='fine')),
    t('cg-render','finish','三维成像设计','以统一明暗、真实材质响应和清楚形体转折建立三维观感。',
      u('medium', FA, medium='cg')),
    t('flat-graphic','finish','平涂图形','统一色块、明确边界与简化层次，弱化摄影光学散景。',
      u('medium', FA, medium='graphic'), u('representation_flat', FA)),
    t('ink-wash','finish','墨色虚实','利用已有形体的虚实和浓淡建立阅读关系，笔触与留白可辨。',
      u('medium', FA, medium='painting'), u('ink_wash', FA)),
    t('watercolor','finish','湿画过渡','既有形态的色阶、软硬边与透明层次协调。',
      u('medium', FA, medium='painting'), u('watercolor', FA)),
    t('impasto','finish','厚涂层次','以笔触方向和既定明暗塑造层次，不虚构新材质主体。',
      u('medium', FA, medium='painting'), u('impasto', FA)),
    t('limited-print','finish','限色版画','有限色层和清楚形体分界，印刷般纹理仅作为既有形态表达。',
      u('medium', FA, medium='graphic'), u('print_layers', FA)),
    t('linework','finish','线宽层级','以线宽、连续与断线明确视觉主次和结构关系。',
      u('line_weight', FA)),
    t('static','motion','静态可读性','未声明运动时不添加动作、轨迹或动态特效。',
      u('capture', FA, capture='static')),
    t('freeze','motion','瞬态凝固','已有运动的关键视觉关系清晰，不代选动作阶段。',
      u('capture', FA, ('motion',), 'motion', capture='freeze')),
    t('directional-blur','motion','方向性动感','已声明运动沿实际方向形成有限模糊，主锚点保留。',
      u('capture', FA, ('motion',), 'motion', capture='directional-blur')),
    t('panning','motion','追随运动','跟随已声明的移动关系，保持主焦点与相对动感。',
      u('capture', F, ('motion',), 'panning', capture='panning')),
    t('motion-parallax','motion','运动视差','只组织已存在的近远层相对移动速度，不生成轨迹内容。',
      u('parallax', FRS, ('motion', 'depth_layers'), 'motion_parallax')),
    t('long-exposure','motion','长曝光线迹','只有已声明的连续运动或发光轨迹时表现时间积分。',
      u('capture', FA, ('motion',), 'motion', capture='long-exposure')),
)

# Directory-only vocabulary and distinct, observable effects. No input parser.
_CATALOG_NOTES = {
    'single-focus': (('单焦点', '视觉中心'), '一个区域率先吸引目光，其他区域不抢夺注意力', '不是必须只有一个实体；与局部反差聚焦不同，不限定聚焦手段'),
    'ranked-focus': (('主次分明', '视觉层级'), '主读之后自然落到辅助区域', '次区需可辨而不等权竞争'),
    'environment-focus': (('环境优先', '空间主体'), '整体空间轮廓先于局部细节进入视野', '不是把明确主体任意缩小'),
    'contrast-focus': (('反差聚焦', '明暗聚焦'), '局部明暗交界最醒目，背景反差相对安静', '不等于全画面提高反差或主区最亮'),
    'isolation-focus': (('孤立突出', '群中突出'), '同类单元中一个尺度或间距异于其余', '依赖实际重复关系；不必增加对象'),
    'dual-focus': (('双焦点', '双视觉中心'), '注意力在两个有关联的读点之间往返', '仍保留首读层级，不把两个点都设为唯一主区'),
    'thirds': (('三分法', '九宫格'), '主要锚点接近三分位置，留下一侧空间', '三分是结构参照，不是所有物体必须对齐网格'),
    'centered': (('居中', '中心轴'), '主锚点横向居中，两侧可不等量', '中心位置不等于镜像对称'),
    'asymmetric': (('非对称平衡', '不对称构图'), '左右大小或亮度不等但整体稳定', '与边角配重不同，不要求小重物位于边角'),
    'golden-ratio': (('黄金比例', '黄金分割法'), '主次分界不等分，避免机械均分', '不是黄金螺旋，也不要求全部区域符合精确数值'),
    'diagonal': (('斜线构图', '对角线构图'), '斜向长轴带来跨画幅动势', '不等于滚转镜头或主体倾倒'),
    'triangular': (('三角形构图', '三点构图'), '三个可读锚点围合稳定重心', '与和谐三角骨架不同，着重实际三点而非分割轴'),
    'leading-lines': (('引导线构图', '导向线'), '清晰线性路径把视线送到目标区域', '终点可间接指向，不强制直线'),
    'radial': (('放射构图', '向心构图'), '多条不同方向的轴汇向主读点', '不同于单条引导线，至少应有可辨汇聚关系'),
    's-curve': (('S形构图', '蛇形线'), '方向连续反折，视线在弯道间推进', '不是在画面强画字母 S'),
    'c-curve': (('弧线构图', 'C形构图'), '开口弧形将视线包向内侧，同时留出口', '比闭环开放；不要求恰好半圆'),
    'z-path': (('Z形构图', '折线路径'), '两段横向读取通过斜向段接续', '依赖可见结构，不是在图中叠写字母'),
    'frame-within': (('框景', '框架构图', '画中框'), '外围已有边缘圈定内部阅读区域', '不同于 L 形边角，强调内外空间而非两线相交'),
    'negative-space': (('留白', '大面积留白', '正负空间'), '低信息负形连续，主形得到呼吸空间', '不是默认大幅缩小主区；留白量由目标决定'),
    'corner-balance': (('边角平衡', '对角配重'), '边角小而醒目的区域与对侧大区互衡', '重心不一定落在角点，避免边角堆满'),
    'rhythm': (('重复构图', '韵律'), '相似单元反复出现形成间距节拍', '保留重复规律，不要求加入破格'),
    'break-rhythm': (('打破重复', '节奏打破'), '统一节拍中的差异单元突出', '必须先有可辨重复背景，不能只靠增加杂物'),
    'grid': (('网格构图', '秩序构图'), '对齐边界和重复间隔形成平面秩序', '不等于三分锚点，也不强制对称'),
    'figure-ground': (('图底关系', '主体背景分离'), '关键轮廓在背景前清楚分开', '可由明度、色相或形态实现，不依赖虚化'),
    'closed-loop': (('环形构图', '回环动线'), '阅读路线可以返回起点，保持回读', '闭环起终点相同不证明路径长度为零'),
    'five-grid': (('五分构图', '五等分'), '更细的位置分档组织主次区域', '不是黄金比例的别名'),
    'harmonious-triangle': (('和谐三角', '黄金三角骨架'), '主对角轴与次轴形成方向分割', '不承诺出现三个物体，区别于实际三点构图'),
    'l-frame': (('L形构图', '边角框'), '相交的侧边与底边构成开放支架', '不等于封闭框景'),
    't-junction': (('T形构图', '交叉承接'), '一方向在另一方向处终止或衔接', '交汇处应有主次，不是十字交叉'),
    'v-convergence': (('V形构图', '汇聚线'), '两边倾斜向同一区域收束', '区别多轴放射，不要求两侧完全对称'),
    'open-close': (('开合', '疏密章法'), '密集包合与宽松开放交替出现', '区别连续留白，强调节奏变化'),
    'count-white': (('计白当黑', '留白成形'), '空白形状本身参与配重', '不是单纯减少物体或增加空白面积'),
    'dynamic-symmetry': (('动态对称', '斜线分割'), '交叉斜轴及比例分区赋予动态平衡', '不要求镜像，不等于简单对角线'),
    'layered': (('前景中景背景', '空间分层'), '不同距离群组清楚且读点位于主要层', '层次不意味着每层都要出现实体'),
    'scale-depth': (('大小透视', '近大远小'), '同类或已知尺寸的形体随深度递减', '不把真实大小不同误认为距离变化'),
    'air-perspective': (('大气透视', '远景雾感'), '远层边缘反差和细节逐渐弱化', '介质及距离影响体积感，不凭空添加雾'),
    'texture-depth': (('纹理递减', '纹理透视'), '远处纹理在投影中更密更小', '不是全局模糊，也不改变材质'),
    'high-distance': (('高远构图', '向上延展'), '层级向上叠起，形成高耸感', '属于空间组织，不等于高机位'),
    'deep-distance': (('深远构图', '纵深'), '层层藏露引导视线深入', '不是仅将所有远景模糊'),
    'level-distance': (('平远构图', '横向延展'), '远层沿水平向展开，层间反差递减', '不要求主体极小或横幅'),
    'flat-space': (('平面构图', '压平空间'), '形状与间距优先于纵深错觉', '不同于远摄透视，可能采用非摄影投影'),
    'overlap': (('前景遮挡', '空间叠压', '重叠'), '前层边缘盖住后层局部，建立前后关系', '遮挡已保护关键部位需另行检查'),
    'near-far': (('远近对比', '近远错位'), '近远轮廓和大小形成可辨错位', '区别连续尺度梯度，不要求同类重复单元'),
    'reveal': (('局部露出', '藏露'), '遮挡边缘留出可辨片段，引导想象完整形', '不同于一般叠压，局部露出是读图重点'),
    'eye-level': (('平视', '眼平', '平机位'), '相机位于参考主体眼高附近', '眼高位置与镜头水平是独立控制'),
    'low-angle': (('低视点', '低角度机位'), '较低观察位置改变遮挡和可见面', '不自动等同于仰拍；俯仰另定'),
    'high-angle': (('高视点', '高角度机位'), '较高观察位置使下方结构更可见', '不必向下俯拍，镜头方向另定'),
    'overhead': (('顶拍', '鸟瞰', '垂直俯拍'), '上方正向观察显露平面布局', '区别轻度俯视，具体透视由投影决定'),
    'oblique': (('斜侧拍', '斜视'), '相邻平面共同可见，产生轮廓层次', '不等于斜投影或倾斜画面'),
    'side-view': (('侧拍', '侧面视角'), '侧向主要轮廓及深度关系更突出', '不替作者决定主体朝向'),
    'dutch': (('荷兰角', 'Dutch Angle', '倾斜构图'), '水平或垂直轴整体旋转带来失衡张力', '仅滚转，不改变机位或动作'),
    'wide-perspective': (('广角', '宽视角'), '近远尺度差和视野覆盖更明显', '距离与焦距共同决定透视，广角不单独保证夸张'),
    'normal-perspective': (('标准镜头', '自然视角'), '比例与空间层次不过度夸张', '不承诺固定焦距符合所有画幅'),
    'telephoto': (('长焦', '远摄', '空间压缩'), '较远观察让前后层相对距离视觉缩短', '压缩来自视点距离，焦距负责视野'),
    'fisheye': (('鱼眼', '超广曲线'), '直线在离轴位置显著弯曲', '区别普通广角透视，不把曲线当错误'),
    'oblique-projection': (('斜投射', '斜投影视图'), '主正面保持形状，深度轴斜向延展', '不是摄影斜侧角的同义词'),
    'orthographic': (('正投影', '正交视图'), '平行边保持平行、尺度不随距离减小', '不应用未经声明的物理焦距'),
    'isometric': (('等轴测', '等角投影'), '三个轴向具有一致缩短率', '正交投影的特定视向，不是所有正交视图'),
    'one-point': (('单点透视', '一个灭点'), '主要深度平行线指向同一消失点', '需要真实方向线，不能任意画出汇聚线'),
    'two-point': (('双点透视', '两个灭点'), '两个横向平行方向各自汇聚，竖线可平行', '区别三点透视，第三消失方向不必出现'),
    'three-point': (('三点透视', '三个灭点'), '高度与两个深度方向分别汇聚', '不等于任意高低机位，依赖空间几何'),
    'reflection-view': (('镜像视角', '倒影视点'), '反射区域展示与直接视图相关但不同的方向', '使用真实反射界面，不假设出现第二主体'),
    'shift-corrected': (('移轴', '垂直线校正'), '关键垂直平行线保持平直可辨', '不等于正交投影，也不以裁切修正'),
    'selective-focus': (('浅景深', '主体对焦', '背景虚化'), '主要焦域清楚，非焦域逐渐退虚', '不同于人为局部锐化；距离和光学条件决定实际虚化'),
    'deep-focus': (('大景深', '深焦'), '前中远多个层次都可辨', '不代表所有微纹理同等锐利'),
    'layered-focus': (('分层清晰', '焦域层次'), '清晰度按读取层级变化', '区别双焦域，可有连续过渡'),
    'tilted-plane': (('倾斜焦面', '移轴焦平面'), '清晰带沿已声明倾斜平面展开', '不默认出现微缩玩具效果'),
    'split-focus': (('双焦平面', '双区域对焦'), '近远两处都清晰，中间可退虚', '不等于全景深，需明确双焦目标'),
    'edge-focus': (('边界清晰', '轮廓聚焦'), '关键边缘相对其余边缘醒目', '不是全局锐化，不保证光学焦点位置'),
    'macro-detail': (('微距', '细节特写'), '重要微尺度纹理落在清晰范围', '不是自动改变景别或放大主体'),
    'near-focus': (('前景对焦', '近层对焦'), '近处清楚而更远层逐渐退虚', '首读区可能不是最近层，应以明确层级协调'),
    'soft-frontal': (('正面光', '前向柔光'), '受光面均匀且阴影边缘柔和', '区别环境漫射，有明确前向主光'),
    'side-light': (('侧光', '侧向塑形'), '侧向梯度显示表面转折与体积', '不必把亮暗严格分成各半'),
    'split-light': (('半明半暗', '分割照明'), '同一主形出现明显亮暗分界', '区别普通侧光，强调分割边界'),
    'rim-light': (('逆光', '侧逆光', '轮廓光', '边缘光'), '背侧亮边从背景中勾出形体', '不等于剪影；正面可由作者指定补光'),
    'silhouette': (('剪影构图', '逆光剪影'), '主体大暗形在较亮背景上简化', '正面清晰细节不是此技法首要目标'),
    'rembrandt': (('伦勃朗照明', '三角光'), '暗侧出现小而相连的三角亮面', '依赖相容面部朝向与主光，不等于所有侧光'),
    'butterfly': (('蝴蝶照明', '派拉蒙光'), '正前上方主光形成鼻下对称短影', '依赖相容受光结构，不是任意顶光'),
    'hard-shadow': (('硬光', '影子构图', '明暗切割'), '明确遮挡投下清楚阴影形状', '投影几何需遮挡与接收面，不凭空加阴影'),
    'negative-fill': (('减光', '吸光', '负补光'), '暗侧反射填充减少，亮暗关系更强', '不是增加黑色灯光；不应覆盖已锁定主光方向'),
    'raking-light': (('擦光', '低角度掠光'), '细小表面起伏产生局部亮暗', '需要实际表面和入射关系，不等于全局硬光'),
    'soft-ambient': (('漫射光', '漫射环境光'), '大面积平缓明暗梯度与柔影', '区别正面柔光，不限定前向主光'),
    'gobo': (('图案投影', '斑驳光', '光斑'), '遮挡载体形成有结构的亮斑和暗形', '区别随机散景光点，需真实遮光关系'),
    'volume-light': (('体积光', '光束', '丁达尔光'), '空气或介质中可见方向性光束', '有介质和足够散射才成立，不自动加雾'),
    'bounce': (('反光板补光', '反射光'), '间接受光使暗部层次抬起', '必须有可解释反射路径，不将补光当新主光'),
    'spot-shape': (('聚光', '局部照明', '亮区构图'), '受光空间集中为有限亮形', '区别斑驳投影，不一定存在图案遮挡物'),
    'achromatic': (('黑白', '无彩色', '灰阶'), '无彩色明度分区承担视觉层级', '区别低饱和，黑白灰不保留有效色相'),
    'analogous': (('类似色', '相邻色'), '近邻色相构建统一色彩群', '区别同色层次，允许不同邻近色相'),
    'complementary': (('补色', '高反差配色'), '对向色相形成醒目色彩分离', '控制面积与明度，互补不必等量等饱和'),
    'split-complement': (('分裂补色', '分割互补色'), '一个主色对应互补色两侧的辅助色相', '区别三角色相，两个辅助色邻近同一补色'),
    'triadic': (('三色配色', '三等分色相'), '三组分散色相形成色彩节奏', '不应误作任意三种颜色或等权三分'),
    'tone-on-tone': (('同色系', '单色层次'), '同一色域的深浅与纯度形成纵向层次', '区别邻近色，更着重明度与饱和度'),
    'muted-accent': (('莫兰迪点色', '低饱和点色', '点睛色'), '低彩大区衬托小面积强调色', '区别全局低饱和，应保留有效点色'),
    'warm-cool': (('冷暖', '冷暖对比', '双色温'), '冷暖区域彼此衬托并分离层次', '色温与局部固有色不同，不强制互补色相'),
    'high-chroma': (('高饱和', '高纯度色块'), '鲜明色域通过面积差产生节奏', '区别互补配色，不限于对向色'),
    'simultaneous-contrast': (('相邻色对比', '同时色彩对比'), '相邻颜色的感知差异被边界增强', '需要相邻关系，不等于整体提高饱和度'),
    'value-bands': (('明度层次', '明暗色块'), '亮中暗大区具有不同视觉重量', '无论是否彩色均可用，不等于黑白'),
    'neutral': (('低饱和', '中性色', '克制配色'), '色相竞争降低，形状与明暗更明显', '不要求全灰，区别黑白灰阶'),
    'selective-detail': (('局部细节', '细节层级'), '重要材质纹理可辨，其他区域不抢焦', '和选择性对焦不同，控制细节表达而非焦平面'),
    'micro-relief': (('微纹理', '微观质感'), '表面细小起伏借光影获得体积', '不创造原本不存在的毛孔、划痕或杂质'),
    'material-contrast': (('材质对比', '软硬质感'), '不同表面的高光、粗糙或透光特性可区分', '要求已声明不同材料，不默认添物'),
    'translucency': (('透光', '半透明', '次表面质感'), '透射与内部散射使边缘厚薄可见', '不把不透明物体强制变透明'),
    'specular-shape': (('反光高光', '镜面高光'), '高光轮廓随表面形状和光源变化', '区别轮廓光，依赖反射材质'),
    'matte-finish': (('哑光', '漫反射'), '亮暗转折宽缓，无集中镜面尖峰', '不是后期强行抹除已声明镜面反光'),
    'directional-grain': (('方向纹理', '纹路走向'), '纹理沿曲面和透视连续变化', '区别胶片颗粒，表达实体表面方向'),
    'clean-edges': (('轮廓干净', '清晰边缘'), '关键形状边缘无多余重影、描边', '不等于边缘反差越大越好'),
    'restrained': (('自然成像', '克制质感'), '明暗和物色过渡稳定，效果不过度', '不等于低饱和或不允许艺术处理'),
    'cinematic': (('电影感', '电影影调'), '大暗亮形与中间调组织叙事层次', '区别胶片观感，颗粒不是唯一特征'),
    'low-key': (('暗调', '低调摄影'), '暗形占主要面积，关键亮部醒目', '不等于欠曝或剪影，暗部仍可有层次'),
    'high-key': (('亮调', '高调摄影'), '亮形占主要面积，轮廓靠微弱差异分开', '不等于过曝或纯白背景'),
    'film-grain': (('胶片', '胶片颗粒', '胶卷质感'), '细颗粒和柔和高光过渡形成成像观感', '区别材料纹理，不应随机污染实体细节'),
    'cg-render': (('CG', '3D渲染', '三维渲染'), '表面高光与投影呈现统一三维空间', '非真实渲染器保证，不必追求照片写实'),
    'flat-graphic': (('平面图形', '平涂', '扁平插画'), '大色块和利落边界组织画面', '区别平面化空间，属于成像表达'),
    'ink-wash': (('水墨', '墨韵', '国画'), '浓淡虚实和笔墨边缘组织留白', '不等于全部黑白，保留作者色彩意图'),
    'watercolor': (('水彩', '湿画法'), '透明色层、渗化与干湿边缘共同表现', '区别柔焦摄影，湿边是绘画媒介效果'),
    'impasto': (('厚涂', '厚涂油画', '笔触'), '厚重不规则笔触随形体明暗变化', '不把真实实体生成为颜料堆'),
    'limited-print': (('版画', '限色印刷', '丝网印刷'), '有限色层形成分色和印刷边界', '不是任意低饱和，明确色层更重要'),
    'linework': (('线稿', '线描', '线条插画'), '轮廓线粗细与断续表达近远、主次', '不等于全图均一描边'),
    'static': (('静止', '静态构图'), '主要形状与细节稳定可辨', '只是成像时间策略，不推断主体必须不动'),
    'freeze': (('高速凝固', '定格', '瞬间冻结'), '实际运动状态在短时间内保持清晰', '不决定作者动作或关键帧'),
    'directional-blur': (('运动模糊', '方向模糊'), '沿运动投影方向出现短拖影', '区别散焦，拖影依赖实际位移和曝光'),
    'panning': (('追焦', '摇拍', '跟拍'), '相对主体清楚，背景出现方向性位移', '依赖相机与主体相对运动，不加任意条纹'),
    'motion-parallax': (('动态视差', '运动视差'), '近远层在观察移动中产生不同相对位移', '区别普通尺度深度，需实际时间关系'),
    'long-exposure': (('长曝光', '光轨', '慢门'), '连续位移跨曝光时段留下轨迹', '不自动发明车流、水流或光源'),
}

BY_ID = {x.id:x for x in TECHNIQUES}
FEATURES = frozenset(k for x in TECHNIQUES for k in x.requires)
if (len(BY_ID)!=len(TECHNIQUES) or {x.axis for x in TECHNIQUES}!=set(AXES)
        or set(_CATALOG_NOTES)!=set(BY_ID) or not all(t.uses for t in TECHNIQUES)):
    raise RuntimeError('inconsistent aesthetic registry')


def uses_for(identity: str) -> tuple[Use, ...]:
    """Return the declared responsibilities for an explicit technique ID."""
    return BY_ID[identity].uses


def _search_key(value: str) -> str:
    return re.sub(r'[\s_\-]+','',unicodedata.normalize('NFKC',value).casefold())


def catalog(axis: str | None = None, identity: str | None = None,
            query: str | None = None) -> list[dict]:
    if query is not None and not _search_key(query):
        raise ValueError('检索词不能为空。')
    term=_search_key(query) if query is not None else None
    rows=[]
    for technique in TECHNIQUES:
        if axis is not None and technique.axis!=axis or identity is not None and technique.id!=identity:
            continue
        aliases,observable,boundary=_CATALOG_NOTES[technique.id]
        if term is not None and not any(term in _search_key(v) for v in
                (technique.id,technique.label,*aliases,technique.effect,observable)):
            continue
        rows.append({**technique.public(),'aliases':list(aliases),'observable':observable,'boundary':boundary})
    return rows
