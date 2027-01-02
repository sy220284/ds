"""Curated, replayable visual combinations. Ranking is observed, never inferred."""
from copy import deepcopy
from .decision_catalog import AXES, BY_ID

FAMILY = 'environment-portrait'
CRITERIA = ('focus','composition','light_color','natural_form','texture')


def _entry(identity, name, techniques, constraints, scores, notes, sample_count=1, discarded=0):
    axes={BY_ID[t].axis for t in techniques}
    if axes!=set(AXES):
        raise ValueError(f'incomplete visual template: {identity}')
    return {
        'id':identity, 'label':name, 'family':FAMILY, 'effect':notes[0],
        'techniques':list(techniques),
        'aspect_ratio':'9:16', 'framing':'full', 'objective':'dramatic',
        'constraints':{'priority':'dominant','front_detail_required':True,**constraints},
        'required_carriers':sorted({c for t in techniques for c in BY_ID[t].requires}),
        'review':{'scope':'provisional_human_visual_review','date':'2027-01-01',
                  'model_version':'unconfirmed','score':sum(scores),
                  'evidence_status':'historical_observation_unlinked',
                  'reviewer_verification':'unconfirmed','ranking_scope':'exploratory_not_reproduced',
                  'criteria':dict(zip(CRITERIA,scores)), 'max_per_criterion':20,
                  'sample_count':sample_count,'scored_sample_count':1,'discarded_trials':discarded,
                  'observation':notes[1], 'weakness':notes[2]},
    }


# Comparable full-frame environmental portraits, reviewed as actual images.
# The judgments are one reviewer's provisional scores, not universal quality
# or a prediction. No authored subjects, scenery or generated prompts.
_TEMPLATES = (
    _entry('diagonal-sculpture','黑白雕塑 · 对角明暗',
           'contrast-focus diagonal asymmetric figure-ground layered oblique selective-focus split-light achromatic material-contrast low-key freeze'.split(),
           {'anchor':[.64,.52],'visible_height':.80,'camera_height':'subject-mid','pitch_deg':0,'focal_mm':50},
           (19,19,19,17,17),
           ('对角结构、明暗几何与独立形体相互支撑。',
            '暗亮大区明确，主体轮廓与高光同时可辨，细节具有雕塑层次。',
            '高反差不宜压没暗侧层次；背景形体可能与轮廓竞争。')),
    _entry('arc-shadow','弧线光影 · 冷暖配重',
           'contrast-focus c-curve corner-balance figure-ground layered high-angle layered-focus hard-shadow warm-cool material-contrast cinematic freeze'.split(),
           {'anchor':[.68,.60],'visible_height':.67,'camera_height':'high','pitch_deg':-30,'focal_mm':45},
           (19,18,19,16,17),
           ('弧线包合、边角配重与几何投影形成完整阅读路径。',
            '两次试图均呈现弧线与投影节奏，冷暖配重和受光面可辨。',
            '前景权重过强可能抢焦；俯拍高度有时未完全命中。'),sample_count=2),
    _entry('frame-rhythm','局部框架 · 重复破格',
           'single-focus frame-within break-rhythm figure-ground layered oblique layered-focus side-light muted-accent material-contrast cinematic freeze'.split(),
           {'anchor':[.58,.52],'visible_height':.76,'camera_height':'eye-level','yaw_deg':20,'pitch_deg':0,'focal_mm':55},
           (18,17,17,17,17),
           ('局部框架和重复秩序服务独立视觉锚点与集中点色。',
            '调整版由封闭框架改为斜向局部框架，空间更开放且色彩主次明确。',
            '重复结构边缘仍可能与主轮廓相切；需结合实际几何确认。'),discarded=1),
)


def templates(identity=None):
    """Static visual-review ordering, not a personalized recommendation."""
    rows=sorted(_TEMPLATES,key=lambda x:(x['family'],-x['review']['score'],x['id']))
    return deepcopy([row for row in rows if identity is None or row['id']==identity])
