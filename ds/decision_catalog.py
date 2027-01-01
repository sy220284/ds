"""Aesthetic mechanisms only: no subject, venue, action or prompt examples."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any

AXES = ('hierarchy','composition','space','camera','focus','lighting','color','texture','finish','motion')

# Composition mechanisms can cooperate when they perform different jobs.
COMPOSITION_GROUP = {
    'centered':'anchor','thirds':'anchor','golden-ratio':'anchor','five-grid':'anchor',
    'asymmetric':'balance','corner-balance':'balance','negative-space':'space','count-white':'space','open-close':'space',
    'diagonal':'path','leading-lines':'path','radial':'path','s-curve':'path','c-curve':'path','z-path':'path','closed-loop':'path','l-frame':'path','t-junction':'path','v-convergence':'path',
    'triangular':'skeleton','grid':'skeleton','dynamic-symmetry':'skeleton','harmonious-triangle':'skeleton',
    'frame-within':'frame','figure-ground':'separation','rhythm':'rhythm','break-rhythm':'rhythm',
}


@dataclass(frozen=True)
class Technique:
    id: str
    axis: str
    label: str
    effect: str
    defaults: dict[str, Any] = field(default_factory=dict)
    requires: tuple[str, ...] = ()

    def public(self) -> dict:
        out=asdict(self)
        if self.axis=='composition':out['responsibility']=COMPOSITION_GROUP[self.id]
        return out


def t(i, axis, label, effect, requires=(), **defaults):
    return Technique(i,axis,label,effect,defaults,tuple(requires))

# A single unified registry. Parameters describe only design relationships.
# `requires` names abstract visual evidence, never examples of physical objects.
TECHNIQUES = (
    t('single-focus','hierarchy','单一视觉中心','主视觉中心承担最高局部反差与清晰度，陪体仅辅助读图。',priority='dominant'),
    t('ranked-focus','hierarchy','主次两级','先读主视觉中心，再沿既有方向或形态关系读取辅助区域。',priority='balanced'),
    t('environment-focus','hierarchy','环境整体优先','整体空间结构先读，局部锚点在已声明主体关系下保持可辨。',priority='environment'),
    t('contrast-focus','hierarchy','局部反差聚焦','将最强有效明暗差集中到主锚点，避免背景抢亮。',priority='dominant'),
    t('isolation-focus','hierarchy','孤立突出','在重复秩序中由密度或尺度差建立一个明确的独立焦点。',requires=('repetition',),priority='dominant'),
    t('dual-focus','hierarchy','双焦点往返','双焦点有明确主次与关联路径，避免无序竞争。',requires=('secondary_region',),priority='balanced'),
    t('thirds','composition','三分构图','主锚点偏离中轴，开放空间与已声明方向相容。'),
    t('centered','composition','中心构图','主锚点稳定在中轴，避免无意义边缘挤压。',anchor_x=.5),
    t('asymmetric','composition','非对称配重','以位置、大小、明度和留白实现不等量平衡。'),
    t('golden-ratio','composition','黄金分割','将主锚点及重要分界组织在不等面积分割上。'),
    t('diagonal','composition','对角线','以倾斜阅读轴组织视觉动势，不改变主体自身动作。'),
    t('triangular','composition','三角稳定','三点建立稳定重心；只有实际可辨的三个锚点才形成三角。',requires=('multiple_anchors',)),
    t('leading-lines','composition','引导线','利用已有线性结构将阅读引向主视觉锚点。',requires=('leading_line',)),
    t('radial','composition','放射聚点','多方向线条汇向同一主要阅读点，边缘保留回旋空间。',requires=('leading_line',)),
    t('s-curve','composition','S 形动线','连续反折和停顿形成有节奏的纵深阅读。',requires=('curved_path',)),
    t('c-curve','composition','C 形包合','开放一侧给出进入路径，弧线将视线导向内部锚点。',requires=('curved_path',)),
    t('z-path','composition','Z 形阅读','横向起读、斜向过渡、再次横读，强调层间接续。',requires=('multiple_anchors',)),
    t('frame-within','composition','框中框','仅利用已有框架边界集中阅读，关键轮廓不被切断。',requires=('frame_structure',)),
    t('negative-space','composition','负形与留白','使用连续低信息区域与主锚点形成有意义的形状和面积关系。'),
    t('corner-balance','composition','边角配重','小面积高权重与较大低权重区域构成偏轴稳定。'),
    t('rhythm','composition','重复节奏','由已有同类形态的间距和尺度控制阅读速度。',requires=('repetition',)),
    t('break-rhythm','composition','重复破格','在既有重复单元中以一次形态差明确注意力。',requires=('repetition',)),
    t('grid','composition','网格秩序','规则交点与间距建立一致的视觉尺度。',requires=('multiple_anchors',)),
    t('figure-ground','composition','图底分离','用轮廓与背景的明度、形态或色彩差获得稳定可读性。'),
    t('closed-loop','composition','闭合回环','多个已声明锚点形成往返回路，主读与次读有先后。',requires=('multiple_anchors',)),
    t('five-grid','composition','五分法','用不等于三分的细分比例，精确组织边界距离和视觉配重。'),
    t('harmonious-triangle','composition','和谐三角骨架','用对角斜线与相接次轴形成主辅结构，不凭空增加锚点。'),
    t('l-frame','composition','L 形边角','已有相交边缘形成侧向进入与稳定底边。',requires=('leading_line',)),
    t('t-junction','composition','T 形交汇','已有交汇结构引导阅读并区分承接与主方向。',requires=('leading_line',)),
    t('v-convergence','composition','V 形汇聚','两条已有倾斜线形成共同阅读点。',requires=('leading_line',)),
    t('open-close','composition','开合章法','以来回疏密、包合和开放区控制读图起伏。'),
    t('count-white','composition','计白当黑','以留白自身的完整形状和重量参与图底平衡。'),
    t('dynamic-symmetry','composition','动态对称骨架','用交叉斜线与分割组织面积关系，而非要求主体静态对称。'),
    t('layered','space','前中后层次','主要层信息最清楚，近层不遮关键轮廓，远层适度简化。',depth='layered'),
    t('scale-depth','space','尺度递减','依据既有远近层的相对尺寸建立透视，保留形体比例。',requires=('multiple_anchors',),depth='deep'),
    t('air-perspective','space','空气透视','有已声明的空气介质或远层时，远处反差与纹理逐渐降低。',requires=('depth_layers',),depth='deep'),
    t('texture-depth','space','纹理梯度','已有纹理随距离变化，不增添材质或纹理种类。',requires=('texture_surface',),depth='deep'),
    t('high-distance','space','高远','以已声明的垂直层差形成向上的阅读路径，强调高度关系。',requires=('depth_layers',),depth='deep'),
    t('deep-distance','space','深远','以层叠、藏露和递进尺度组织向深处延展的阅读。',requires=('depth_layers',),depth='deep'),
    t('level-distance','space','平远','以水平延展及递减的层间反差组织空阔空间。',requires=('depth_layers',),depth='deep'),
    t('flat-space','space','平面化','压低层间透视和明暗差，利用图形间距建立关系。',depth='flat'),
    t('overlap','space','层叠遮挡','利用既有叠层，保留关键轮廓与辨识部位。',requires=('overlap',),depth='layered'),
    t('near-far','space','远近错位','既有近远锚点形态或尺度对照，避免贴边切线。',requires=('multiple_anchors',),depth='deep'),
    t('reveal','space','藏露关系','用已经存在的遮挡边缘建立局部露出和阅读节奏。',requires=('overlap',),depth='layered'),
    t('eye-level','camera','眼高视位','以主体眼高为观察位置参照，俯仰独立设定；不指定主体头部朝向。',height='eye-level',pitch_deg=0,projection='perspective',focal_mm=50),
    t('low-angle','camera','低机位','降低视点，与需要的独立镜头俯仰共同确定透视。',height='low',pitch_deg=12,projection='perspective',focal_mm=40),
    t('high-angle','camera','高机位','提高视点，展开已声明空间层次；俯仰可独立设定。',height='high',pitch_deg=-22,projection='perspective',focal_mm=45),
    t('overhead','camera','垂直俯视','用垂直观察显露平面关系，不推断原场景内容。',height='high',pitch_deg=-90,projection='perspective',focal_mm=50),
    t('oblique','camera','斜向视位','从斜向观察获得前后轮廓差，保持主体真实比例。',height='eye-level',pitch_deg=0,yaw_deg=30,projection='perspective',focal_mm=50),
    t('side-view','camera','侧向视位','视点相对主平面侧移，强调深度与轮廓关系。',height='eye-level',pitch_deg=0,yaw_deg=90,projection='perspective',focal_mm=50),
    t('dutch','camera','倾斜画面轴','滚转角产生动态张力，不改变其他相机轴或主体姿态。',height='eye-level',roll_deg=9,projection='perspective',focal_mm=40),
    t('wide-perspective','camera','广角空间','近远相对投影更明显，重要形体避开边缘异常拉伸。',projection='perspective',focal_mm=28),
    t('normal-perspective','camera','自然透视','用适中视角保留空间与形体的自然关系。',projection='perspective',focal_mm=50),
    t('telephoto','camera','远摄压缩','较远观察与较窄视角形成相对压近的层间投影。',projection='perspective',focal_mm=90),
    t('fisheye','camera','鱼眼投影','以显著广视角和明确曲线投影产生形态张力；关键轮廓避开无意变形。',projection='fisheye',focal_mm=12),
    t('oblique-projection','camera','斜投影','保持主平面的形态关系，退深沿斜向轴表达。',projection='oblique'),
    t('orthographic','camera','正交投影','保持平行线和相对尺度，不伪造物理镜头读数。',projection='orthographic'),
    t('isometric','camera','等距轴测','三轴等尺度缩短，适合基于几何秩序的视觉设计。',projection='isometric'),
    t('one-point','camera','一点透视','主要深度线条趋向统一灭点，强调纵深秩序。',requires=('leading_line',),projection='perspective',focal_mm=40),
    t('two-point','camera','两点透视','两个水平消失方向形成可辨的空间角度关系。',requires=('depth_layers',),projection='perspective',yaw_deg=35,focal_mm=40),
    t('three-point','camera','三点透视','三个消失方向协调形体高度和深度，保留一致投影。',requires=('depth_layers',),projection='perspective',pitch_deg=18,yaw_deg=30,focal_mm=38),
    t('reflection-view','camera','反射视点','利用已确认反射面建立次级视角，并避免直接视点与反射混淆。',requires=('reflective_surface',),projection='perspective',focal_mm=50),
    t('shift-corrected','camera','移轴保形','保持关键垂线与空间关系，减少非设计性梯形变形。',projection='perspective',pitch_deg=0,focal_mm=45),
    t('selective-focus','focus','主读清晰','主视觉焦域清楚，非必要远层适度虚化。',focus='selective'),
    t('deep-focus','focus','深景深','多层视觉关系都需可读；不以全幅局部锐化替代光学清晰。',focus='deep'),
    t('layered-focus','focus','分层焦域','主层与辅助层有明确清晰度等级。',focus='layered'),
    t('tilted-plane','focus','倾斜焦平面','沿已声明的实际平面安排清晰带。',requires=('visual_plane',),focus='tilted-plane'),
    t('split-focus','focus','分区双焦域','已声明两个空间层共享可读焦域，中间过渡避免伪造清晰结构。',requires=('multiple_anchors','depth_layers'),focus='split'),
    t('edge-focus','focus','边缘反差优先','提高重要边界的辨识度，控制非重要边缘反差。',focus='edge'),
    t('macro-detail','focus','微观细节焦域','已有细节的可读范围优先，其余层不得假定增加纹理。',requires=('texture_surface',),focus='macro'),
    t('near-focus','focus','近层选择性对焦','已声明近层可读，其余层依据距离退虚。',requires=('depth_layers',),focus='near'),
    t('soft-frontal','lighting','正面柔光','前向柔和主光形成平稳层次，限制无意义背景抢亮。',key_azimuth_deg=0,key_elevation_deg=20,quality='soft',fill='moderate',contrast_ev=1.5),
    t('side-light','lighting','侧光塑形','主体可见表面的横向明暗梯度塑造体积。',key_azimuth_deg=-65,key_elevation_deg=28,quality='soft',fill='low',contrast_ev=2.4),
    t('split-light','lighting','分割光','清晰分离受光与未受光区域，阴影方向服从主光。',key_azimuth_deg=90,key_elevation_deg=20,quality='hard',fill='low',contrast_ev=3.2),
    t('rim-light','lighting','逆光轮廓','主要光线从后侧分离既有外轮廓，正面不过度补亮。',key_azimuth_deg=145,key_elevation_deg=20,quality='medium',fill='low',contrast_ev=2.8),
    t('silhouette','lighting','剪影','明背景衬暗主结构，仅保留已有可辨轮廓与最低正面层次。',key_azimuth_deg=175,key_elevation_deg=8,quality='medium',fill='none',contrast_ev=4.2),
    t('rembrandt','lighting','伦勃朗光','仅在已声明相容面部受光面形成暗侧小亮区。',requires=('face_receiver',),key_azimuth_deg=-45,key_elevation_deg=45,quality='medium',fill='low',contrast_ev=3),
    t('butterfly','lighting','蝴蝶光','仅在相容面部受光面，下方形成对称短阴影。',requires=('face_receiver',),key_azimuth_deg=0,key_elevation_deg=45,quality='medium',fill='low',contrast_ev=2.2),
    t('hard-shadow','lighting','硬光影几何','阴影长短、方向、软硬随已有遮挡及受光结构一致。',key_azimuth_deg=-55,key_elevation_deg=36,quality='hard',fill='low',contrast_ev=3.4),
    t('negative-fill','lighting','负补光','保留自然受光面并减少暗侧反射填充，塑造明暗分离。',key_azimuth_deg=-50,key_elevation_deg=30,quality='soft',fill='none',contrast_ev=3),
    t('raking-light','lighting','掠射光','沿实际表面以局部明暗表现已有纹理的微小起伏。',requires=('texture_surface',),key_azimuth_deg=75,key_elevation_deg=10,quality='medium',fill='low',contrast_ev=2.8),
    t('soft-ambient','lighting','柔和漫射','利用可解释的宽广光源组织柔和渐变，保持主次分离。',key_azimuth_deg=35,key_elevation_deg=40,quality='diffuse',fill='moderate',contrast_ev=1),
    t('gobo','lighting','斑驳投光','只有既有遮光载体才形成连贯的亮斑与阴影。',requires=('shadow_carrier',),key_azimuth_deg=-45,key_elevation_deg=40,quality='hard',fill='low',contrast_ev=3),
    t('volume-light','lighting','体积光','只在已声明的散射介质与有方向光源中呈现体积层次。',requires=('scattering_medium',),key_azimuth_deg=130,key_elevation_deg=35,quality='hard',fill='low',contrast_ev=3),
    t('bounce','lighting','反射补光','利用相容的已有反射面降低暗侧反差，不新增光源或染色。',requires=('reflective_surface',),key_azimuth_deg=-45,key_elevation_deg=30,quality='soft',fill='moderate',contrast_ev=1.8),
    t('spot-shape','lighting','局部亮区','限制受光区域，主锚点清楚且受光面与方向一致。',key_azimuth_deg=-40,key_elevation_deg=30,quality='hard',fill='none',contrast_ev=3.5),
    t('achromatic','color','黑白灰阶','以明度层级代替色相竞争，保持亮暗大形。',mode='achromatic',relationship='achromatic',saturation=0,temperature='neutral'),
    t('analogous','color','邻近色','以相邻色相建立统一关系，主辅区明度可分。',mode='color',relationship='analogous',saturation=.42,temperature='neutral'),
    t('complementary','color','互补色','互补色控制面积与视觉权重，不要求实体改色。',mode='color',relationship='complementary',saturation=.58,temperature='mixed'),
    t('split-complement','color','分裂互补','主色与分裂互补的低权重区域形成对照。',mode='color',relationship='split-complement',saturation=.48,temperature='mixed'),
    t('triadic','color','三角色相','以主次面积组织三类色相，避免三色等权竞争。',mode='color',relationship='triadic',saturation=.55,temperature='mixed'),
    t('tone-on-tone','color','同色层次','以近似色相的明度与饱和度变化塑造层次。',mode='color',relationship='tone-on-tone',saturation=.35,temperature='neutral'),
    t('muted-accent','color','低彩基调与点色','保持低信息区域克制，将已有强调色集中在关键阅读区。',mode='color',relationship='accent',saturation=.32,temperature='neutral'),
    t('warm-cool','color','冷暖对照','不同区域的冷暖关系服务主次，固有色不被统一覆盖。',mode='color',relationship='warm-cool',saturation=.45,temperature='mixed'),
    t('high-chroma','color','高纯色结构','用有明确面积差的纯色区域构成视觉节奏。',mode='color',relationship='accent',saturation=.8,temperature='neutral'),
    t('simultaneous-contrast','color','同时对比','通过实际相邻色域的色相或明度反差增强辨识，而非改变固有色。',requires=('secondary_region',),mode='color',relationship='simultaneous',saturation=.48,temperature='neutral'),
    t('value-bands','color','明度分带','以清晰的明中暗大区组织彩色画面，颜色仍服从实际明度关系。',mode='color',relationship='value-bands',saturation=.40,temperature='neutral'),
    t('neutral','color','近中性色','降低无意义色相竞争，保留固有色和有效明暗。',mode='color',relationship='neutral',saturation=.22,temperature='neutral'),
    t('selective-detail','texture','选择性细节','只突出已有重要表面的细节，非关键区域不过度锐化。',detail='selective'),
    t('micro-relief','texture','微观起伏','已有表面细纹随实际光向呈现，不生成新的材料结构。',requires=('texture_surface',),detail='fine'),
    t('material-contrast','texture','材质反差','依照已有不同反射特性建立层次，不更换材质。',requires=('multiple_materials',),detail='selective'),
    t('translucency','texture','半透明层次','仅处理已声明透光材质的边缘、厚薄与光线透过关系。',requires=('translucent_surface',),detail='selective'),
    t('specular-shape','texture','镜面高光塑形','相容反光表面的亮形跟随主光与表面形状。',requires=('reflective_surface',),detail='selective'),
    t('matte-finish','texture','漫反射质感','突出柔和明度转折；不把已声明镜面材质变成哑光。',requires=('diffuse_surface',),detail='soft'),
    t('directional-grain','texture','纹理方向','保留已声明纹理方向与表面曲率、透视的一致关系。',requires=('texture_surface',),detail='fine'),
    t('clean-edges','texture','干净边缘','保留清楚关键外形，限制边缘过锐和人工描边。',detail='clean'),
    t('restrained','finish','克制成像','优先保护明暗过渡、物色和主要轮廓。',medium='photography',tonal_curve='natural',grain='none',halation='none'),
    t('cinematic','finish','电影层次','采用有层次的黑白场与局部对比，保护原有关键颜色。',medium='photography',tonal_curve='cinematic',grain='fine',halation='subtle'),
    t('low-key','finish','低调影调','以主要暗形组织画面，保留关键亮部，不必压死暗区。',medium='photography',tonal_curve='low-key',grain='none',halation='none'),
    t('high-key','finish','高调影调','整体高明度但关键轮廓仍分离，保持亮部层次。',medium='photography',tonal_curve='high-key',grain='none',halation='none'),
    t('film-grain','finish','胶片观感','颗粒在适当亮暗区域轻微呈现，已有关键细节保持清楚。',medium='photography',tonal_curve='filmic',grain='fine',halation='subtle'),
    t('cg-render','finish','三维成像设计','以统一明暗、真实材质响应和清楚形体转折建立三维观感。',medium='cg',tonal_curve='natural',grain='none',halation='none'),
    t('flat-graphic','finish','平涂图形','统一色块、明确边界与简化层次，弱化摄影光学散景。',medium='graphic',tonal_curve='flat',grain='none',halation='none'),
    t('ink-wash','finish','墨色虚实','利用已有形体的虚实和浓淡建立阅读关系，笔触与留白可辨。',medium='painting',tonal_curve='ink',grain='none',halation='none'),
    t('watercolor','finish','湿画过渡','既有形态的色阶、软硬边与透明层次协调。',medium='painting',tonal_curve='wash',grain='none',halation='none'),
    t('impasto','finish','厚涂层次','以笔触方向和既定明暗塑造层次，不虚构新材质主体。',medium='painting',tonal_curve='painterly',grain='none',halation='none'),
    t('limited-print','finish','限色版画','有限色层和清楚形体分界，印刷般纹理仅作为既有形态表达。',medium='graphic',tonal_curve='print',grain='fine',halation='none'),
    t('linework','finish','线宽层级','以线宽、连续与断线明确视觉主次和结构关系。',medium='illustration',tonal_curve='graphic',grain='none',halation='none'),
    t('static','motion','静态可读性','未声明运动时不添加动作、轨迹或动态特效。',capture='static'),
    t('freeze','motion','瞬态凝固','已有运动的关键视觉关系清晰，不代选动作阶段。',requires=('motion',),capture='freeze'),
    t('directional-blur','motion','方向性动感','已声明运动沿实际方向形成有限模糊，主锚点保留。',requires=('motion',),capture='directional-blur'),
    t('panning','motion','追随运动','跟随已声明的移动关系，保持主焦点与相对动感。',requires=('motion',),capture='panning'),
    t('motion-parallax','motion','运动视差','只组织已存在的近远层相对移动速度，不生成轨迹内容。',requires=('motion','depth_layers'),capture='parallax'),
    t('long-exposure','motion','长曝光线迹','只有已声明的连续运动或发光轨迹时表现时间积分。',requires=('motion',),capture='long-exposure'),
)

BY_ID = {x.id:x for x in TECHNIQUES}
FEATURES = frozenset(k for x in TECHNIQUES for k in x.requires)
if (len(BY_ID)!=len(TECHNIQUES) or {x.axis for x in TECHNIQUES}!=set(AXES)
        or set(COMPOSITION_GROUP)!={t.id for t in TECHNIQUES if t.axis=='composition'}):
    raise RuntimeError('inconsistent aesthetic registry')


def catalog(axis: str | None = None, identity: str | None = None) -> list[dict]:
    return [x.public() for x in TECHNIQUES if (axis is None or x.axis==axis) and (identity is None or x.id==identity)]
