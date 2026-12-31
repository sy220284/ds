"""Manually audited body mechanisms; visual conditions are local, not inferred.

Facts refer to the actual complete reviewed value, not an asset's name or ID
alone. The registry does not treat a phase change, contact topology, bound
object or person side as an interchangeable synonym.
"""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from string import Formatter
import json
import re
from .author_facts import STANDING_BASE, STANDING_SETTLED, STANDING_STABLE

BODY_FIELDS = frozenset(("pose","action","hand_gesture","head_pose","body_balance",
                         "body_orientation","footwork","interaction","motion"))
BODY_TERMS = {"body": {
    "standing": (*STANDING_BASE,"站姿"),
    "standing_settled": STANDING_SETTLED,
    "standing_stable": STANDING_STABLE,
    "seated": ("坐着","坐姿","坐在椅子上"),
    "seated_settled": ("坐定",),
    "seated_stable": ("坐稳",),
    "cross_legged": ("盘腿坐","盘腿坐姿"),
    "side_seated": ("侧坐","侧坐姿势"),
    "squat": ("蹲姿","蹲着","下蹲","深蹲","蹲身","蹲下"),
    "kneel": ("跪姿","跪着","跪地"),
    "single_knee": ("单膝跪地","单膝跪姿"),
    "both_knees": ("双膝跪地",),
    "heel_seat": ("跪坐","双膝跪坐"),
    "lying": ("躺着","躺姿","卧姿"),
    "supine": ("仰卧","平躺"),
    "side_lying": ("侧卧","侧躺"),
    "prone": ("俯卧","趴着"),
    "running": ("奔跑","跑步","跑动"),
    "jump": ("跳跃","跳起","起跳","跃起"),
    "airborne": ("腾空","双脚离地"),
    "cycling": ("骑车","骑自行车","骑行"),
    "dribble": ("运球","拍球"),
    "shoot": ("投篮",),
    "stretch": ("伸懒腰","伸展身体"),
    "head_turn": ("回头","回眸","转头"),
    "head_left": ("向左回头","向左回眸","向左转头","头朝左转","左转头","向左侧回头","向左后方转头","朝左回头","向人物自身左后方转头","向自身左转头"),
    "head_right": ("向右回头","向右回眸","向右转头","头朝右转","右转头","向右侧回头","向右后方转头","朝右回头","向人物自身右后方转头","向自身右转头"),
    "lip_touch": ("指尖触唇","指尖轻触下唇","手指贴在嘴唇上","指尖轻触嘴唇"),
    "wrist_touch": ("右手轻触左手腕","右手触左手腕"),
    "hair_adjust": ("拨发","撩发","整理头发"),
    "hair_tuck": ("整理鬓发","把鬓发别到耳后"),
    "hand_reach": ("伸手","伸出手","伸手将触未触"),
    "lean_forward": ("身体前倾","躯干前倾"),
}}
BODY_PARENTS = {("body", k): (v,) for k,v in (
    ("standing_settled","standing"),("standing_stable","standing"),
    ("seated_settled","seated"),("seated_stable","seated"),
    ("cross_legged","seated"),("side_seated","seated"),
    ("single_knee","kneel"),("both_knees","kneel"),("heel_seat","both_knees"),
    ("airborne","jump"),("hair_tuck","hair_adjust"),
    ("supine","lying"),("side_lying","lying"),("prone","lying"),
    ("head_left","head_turn"),("head_right","head_turn"),
)}


@dataclass(frozen=True)
class StaticPoseLiteral:
    """One exact reviewed body state, with a coarser planning envelope."""
    body_key: str
    semantic_state: str
    silhouette: str | None


# These are already reviewed body terms, not another synonym registry.
# A knee-supported pose is distinct from a crouch even though both share a
# low silhouette class. Standing uses the ordinary full-figure envelope.
_STATIC_POSE_STATES = {
    "standing": ("standing",None),
    "standing_settled": ("standing",None),
    "standing_stable": ("standing",None),
    "seated": ("seated","seated"),
    "seated_settled": ("seated","seated"),
    "seated_stable": ("seated","seated"),
    "cross_legged": ("seated","seated"),
    "side_seated": ("seated","seated"),
    "squat": ("crouching","low"),
    "kneel": ("kneeling","low"),
    "single_knee": ("kneeling","low"),
    "both_knees": ("kneeling","low"),
    "heel_seat": ("kneeling","low"),
    "lying": ("lying","lying"),
    "supine": ("lying","lying"),
    "side_lying": ("lying","lying"),
    "prone": ("lying","lying"),
}
_STATIC_POSE_LITERALS = {term: StaticPoseLiteral(key, state, shape)
                         for key,(state,shape) in _STATIC_POSE_STATES.items()
                         for term in BODY_TERMS["body"][key]}
STATIC_POSE_TOKEN = re.compile(r"(?:"+"|".join(re.escape(term) for term in sorted(
    _STATIC_POSE_LITERALS,key=len,reverse=True))+r")")


def static_pose_literal(text):
    """Exact complete affirmative phrase; ownership and polarity belong to caller."""
    return _STATIC_POSE_LITERALS.get(text) if isinstance(text,str) else None


def static_pose_entails(actual, required):
    """A specialized actual state entails its parent, not the reverse."""
    return required in _ancestors(actual)


# Rows are individually reviewed: actual distinguishing mechanism rather than
# a title paraphrase. Empty facts mean no broad standalone author proposition
# is established. The mechanism still has a visible-part contract below.
_ROWS = {}
def _review(identity, mechanism, *facts):
    if identity in _ROWS:
        raise ValueError(identity)
    _ROWS[identity] = (mechanism, tuple(("body", f) for f in facts))

# Static support geometry. Static stand/sit imply body state even if cropped;
# local support/hand contacts require visible endpoints independently.
_review("pose-free-hand-brace","hand contact with known support; load elsewhere")
_review("pose-asymmetric-standing","single planted foot, asymmetric shoulder/hip","standing")
_review("pose-seated-side-offset","seated legs slant to one side, at least one grounded foot","seated","side_seated")
_review("pose-elbow-knee-supported","seated forearm rests on thigh","seated","lean_forward")
_review("pose-rail-staggered","forearm rail contact plus staggered feet")
_review("pose-palm-rest-up","palm rests near knee, distinct from free palm gesture")
_review("bms-pose-stand-square","upright neutral standing, not a stride","standing")
_review("bms-pose-stand-front-split","standing split stance; no next step","standing")
_review("bms-pose-seat-planted-feet","bound seat and actual planted feet","seated")
_review("bms-pose-floor-cross-legged","floor-seated crossed lower legs","seated","cross_legged")
_review("bms-pose-side-seat-one-palm","side seated, palm support and weight on hips","seated","side_seated")
_review("bms-pose-deep-squat-heels","grounded heel squat; no knee bearing","squat")
_review("bms-pose-single-knee","one knee and opposite foot bearing","single_knee")
_review("bms-pose-both-knees-heel-seat","both knees bearing and hips on heels","heel_seat")
_review("bms-pose-supine-bent-knees","supine contact and bent knees","supine")
_review("bms-pose-side-lie-stacked","side-lying shoulder/hip support","side_lying")
_review("bms-pose-prone-forearm","prone body and forearm support","prone")
_review("natural-pose-stair-pause","bound stair standing support","standing")
_review("dynamic-pose-stretch","grounded overhead arm extension","stretch","standing")
_review("dynamic-pose-run","one foot bears, opposite knee forward, arms alternate","running")
_review("dynamic-pose-jump","airborne; no ground contact","airborne")
_review("dynamic-pose-dribble","ball detached, palm downward; distinct from held ball","dribble")
_review("dynamic-pose-shoot","ball detached, upward follow-through; distinct from dribble","shoot")
_review("dynamic-pose-cycle","three separate seat/pedal support and two handle grips","cycling")

# Action phases: adjacent moments are not identical.
_review("action-handoff-held-item","giver still supports one end")
_review("action-receiver-precontact","receiver approaching opposite end; no contact","hand_reach")
_review("action-cup-lift-early","cup base has just cleared table")
_review("action-door-turn-pause","hand remains on opening door; support foot stationary")
_review("action-button-unfinished","button before buttonhole insertion")
_review("action-half-rise-seat","seat-to-standing transition, not completed standing","lean_forward")
_review("action-step-stop-turn","front foot stable, rear heel raised, shoulder turns before hip")
_review("action-map-fold","bilateral different roles and partly open fold")
_review("action-basket-lift","handle loaded and base just clear")
_review("action-clay-press","stable base with local finger indentation")
_review("action-repair-align","approaching edges still separated")
_review("action-book-return","book supported and not yet released into shelf")
_review("action-ticket-present","two fingers pinch ticket, verifier not contacted")
_review("action-umbrella-close","collapse phase plus handle/runner ownership, not straps")
_review("action-sketch-mark","pen tip contact paper, opposite hand anchors paper")
_review("action-umbrella-fasten-strap","already collapsed, strap end pinched")
_review("action-handoff-receive-before-release","receiver contacts while giver still supports")
_review("body-interact-prop-reach-open-gap","same precontact hand reach family with explicit side, no inferred hand","hand_reach")
_review("body-interact-prop-lift-one-edge","near edge lifts while opposite edge remains supported")
_review("body-interact-prop-slide-with-base","base slides on support without lift")
_review("body-interact-prop-release-on-surface","stable base and released grip but fingers still touching")
_review("bms-action-heel-entry","leading heel entry, rear toe contact, forward weight transfer")
_review("bms-action-pivot-on-ball","forefoot pivot while opposite foot traces arc")
_review("bms-action-brake-forward","forward brake, not stationary rest")
_review("bms-action-rise-from-squat","transition from squat, knees begin extension")
_review("bms-action-push-up-side-lie","side-lying transition, shoulder elevated and hip still supported")
_review("bms-action-recover-one-knee","rear knee just lifted, rear toes still bearing")
_review("bms-action-page-turn-first-contact","right fingertips lift only first page edge")
_review("bms-action-hair-tuck","fingers guide temporal hair behind same ear","hair_tuck")
_review("bms-action-sleeve-adjust","hands have distinct sleeve folding roles")
_review("natural-action-stop-on-support","already stopped, both feet on declared surface; floor or stair is the actual support binding")
_review("natural-action-attention-return","hold at contact point; gaze selection independent")

# Global relation rows are not actor-specific standalone facts. Distinct role,
# contact and phase remain separate; no arbitrary participant is inferred.
_review("interaction-asymmetric-handoff","two actors contact same prop, load still on giver")
_review("interaction-open-shoulder-conversation","half-offset shoulders and unequal gesture")
_review("interaction-read-different-pages","one anchors page while partner points")
_review("body-interact-handoff-hover","typed giver hold, receiver reach and contact gap")
_review("body-interact-handoff-contact","typed hold/contact; two non-overlapping contacts")
_review("body-interact-handoff-release","holder changes while giver still lightly touches")
_review("body-interact-handoff-clear","holder stable and giver fully detached")
_review("body-interact-offer-on-surface","prop rests on surface, receiver reaches")
_review("body-interact-steady-near-edges","prop base rests and two different actor edges touched")
_review("body-interact-wait-sideways","both stopped with staggered shoulders")
_review("body-interact-greet-lowered-elbow","low-amplitude greeting versus partner turns")
_review("body-interact-reply-small-palm","different response gesture amplitude")
_review("body-interact-step-side-offset","two trajectories, unsynchronized feet")
_review("body-interact-offer-forearm-gap","forearm offered but no contact")
_review("body-interact-accept-forearm-balance","actual subject-bound support by partner")
_review("body-interact-close-stop-room","stopped near each other without contact")
_review("body-interact-give-back-space","one steps back and gap opens")
_review("interaction-move-aside","local one-actor torso/shoulder space-giving")
_review("interaction-respond-not-mirror","local asymmetric response")
_review("interaction-shared-rail-two-contacts","local forearm on separated rail contact")
_review("body-interact-support-forearm-rest","local forearm rest, no full load")
_review("body-interact-support-palm-brace","bound right palm load-bearing")
_review("body-interact-support-seat-edge","seated actual seat edge support","seated")
_review("body-interact-support-near-separate","palm approaching but not bearing","hand_reach")

# Contact mechanism and explicit side remain testable.
_review("body-mech-jar-grip","two hands grip before twist")
_review("body-mech-jar-twist","two hands counter-rotate after gripping")
_review("body-mech-lift-support","two palms bear while base stays supported")
_review("body-mech-lift-clear","two palms lift base clear")
_review("body-mech-luggage-tension","right handle tension before lift")
_review("body-mech-luggage-lift","right support, shoulder drop, left counterweight, base clear")
_review("bms-hand-palm-open","right palm opens away from support")
_review("bms-hand-wrist-touch","right fingertips touch left wrist","wrist_touch")
_review("bms-hand-small-stop","left palm at chest, small stop gesture")
_review("mature-contact-fingertip-lower-lip","unspecified hand and fingertip-lip contact","lip_touch")
_review("bms-balance-midline","two feet bear evenly")
_review("bms-balance-rear-weight","rear foot primary, anterior foot light contact")
_review("bms-balance-left-palm-support","left palm shares weight; feet grounded")
_review("bms-orientation-left-rib-turn","thorax rotates left while pelvis remains")
_review("bms-orientation-fold-forward","hip-driven forward tilt, no pelvis turn","lean_forward")
_review("bms-orientation-one-shoulder-lower","right shoulder lower, pelvis level")
_review("mature-pose-languid-poised","relaxed posture without another support or position")
_review("bms-head-tilt-right","lateral head tilt; not yaw")
_review("bms-head-tuck-extend","chin retracts while head remains vertical")
_review("natural-head-turn","side and turn extent are explicit independent parameters","head_turn")
_review("natural-head-eyes-before-turn","initial small head follow, gaze separately set")
_review("natural-head-return-front","returning toward front; not completed front")
_review("bms-footwork-front-toe-touch","forepart light contact, other foot bears")
_review("bms-footwork-side-glide","one foot moves laterally without crossing")
_review("bms-footwork-step-up-support","bound upper step and lower rear foot")
_review("precision-motion-shutter-crisp-reference","short exposure crisp action edges, conditional on motion")
_review("precision-motion-shutter-fine-trace-reference","short localized directional blur, conditional on motion intent")

BODY_ASSET_FACTS = {identity:facts for identity,(_,facts) in _ROWS.items()}
BODY_REVIEW_DISPOSITIONS = {identity:mechanism for identity,(mechanism,_) in _ROWS.items()}
BODY_RETIREMENTS = {
    "natural-head-left-back": ("natural-head-turn","same head-turn mechanism; side=left, extent=back"),
    "natural-head-right-back": ("natural-head-turn","same head-turn mechanism; side=right, extent=back"),
    "bms-head-left-part-turn": ("natural-head-turn","same head-turn mechanism; side=left, extent=part"),
    "bms-action-reach-before-contact": ("body-interact-prop-reach-open-gap","same hand approach gap; side=right, same object and phase"),
    "natural-action-pause-response": ("natural-action-stop-on-support","same stopped phase on bound flat or stair support"),
    "natural-action-stair-stop": ("natural-action-stop-on-support","same stopped phase on bound stair support"),
}

# Essential observable endpoints: groups simultaneously required, alternatives
# within a group. Omitted parts are NOT presumed cropped.
BOTH_HANDS=(("left_hand",),("right_hand",))
EITHER_HAND=(("left_hand","right_hand"),)
BOTH_FEET=(("left_foot",),("right_foot",))
EITHER_ARM=(("left_arm","right_arm"),)
BOTH_ARMS=(("left_arm",),("right_arm",))
FACE=(("face",),)
TORSO=(("torso",),)
R_HAND=(("right_hand",),)
L_HAND=(("left_hand",),)
PARTS = {}
def _parts(ids, groups, slot="subject"):
    for identity in ids.split():
        assert identity in _ROWS
        PARTS.setdefault(identity,{})[slot]=groups

_parts("pose-free-hand-brace pose-palm-rest-up", EITHER_HAND)
_parts("pose-elbow-knee-supported", EITHER_ARM)
_parts("pose-rail-staggered", EITHER_ARM+BOTH_FEET)
_parts("dynamic-pose-stretch dynamic-pose-jump", BOTH_FEET+BOTH_ARMS)
_parts("dynamic-pose-run", BOTH_FEET+BOTH_ARMS)
_parts("dynamic-pose-dribble dynamic-pose-shoot", R_HAND)
_parts("dynamic-pose-cycle", BOTH_FEET+BOTH_HANDS)
_parts("action-handoff-held-item action-receiver-precontact action-cup-lift-early action-door-turn-pause action-basket-lift action-book-return action-ticket-present action-handoff-receive-before-release", EITHER_HAND)
_parts("action-button-unfinished action-map-fold action-clay-press action-repair-align action-umbrella-close action-sketch-mark action-umbrella-fasten-strap bms-action-sleeve-adjust", BOTH_HANDS)
_parts("action-half-rise-seat action-step-stop-turn bms-action-heel-entry bms-action-pivot-on-ball bms-action-brake-forward bms-action-rise-from-squat bms-action-recover-one-knee natural-action-stop-on-support", BOTH_FEET)
_parts("bms-action-push-up-side-lie", EITHER_ARM+TORSO)
_parts("body-interact-prop-lift-one-edge", L_HAND)
_parts("body-interact-prop-slide-with-base body-interact-prop-release-on-surface bms-action-page-turn-first-contact natural-action-attention-return", R_HAND)
_parts("body-interact-prop-reach-open-gap", (("{side}_hand",),))
_parts("bms-action-hair-tuck", EITHER_HAND+(("hair",),))
_parts("interaction-asymmetric-handoff interaction-read-different-pages", EITHER_HAND)
_parts("interaction-asymmetric-handoff interaction-read-different-pages", EITHER_HAND,"partner")
_parts("interaction-open-shoulder-conversation body-interact-greet-lowered-elbow", EITHER_ARM)
_parts("body-interact-handoff-hover body-interact-handoff-contact body-interact-handoff-release body-interact-offer-on-surface body-interact-steady-near-edges",L_HAND)
_parts("body-interact-handoff-hover body-interact-handoff-contact body-interact-handoff-release body-interact-handoff-clear body-interact-offer-on-surface body-interact-steady-near-edges",R_HAND,"partner")
_parts("body-interact-handoff-clear",L_HAND)
_parts("body-interact-reply-small-palm", EITHER_HAND,"partner")
_parts("body-interact-step-side-offset body-interact-give-back-space", BOTH_FEET)
_parts("body-interact-step-side-offset", BOTH_FEET,"partner")
_parts("body-interact-offer-forearm-gap", EITHER_HAND)
_parts("body-interact-offer-forearm-gap", EITHER_ARM,"partner")
_parts("body-interact-accept-forearm-balance", TORSO)
_parts("interaction-shared-rail-two-contacts body-interact-support-forearm-rest", EITHER_ARM)
_parts("body-interact-support-palm-brace", R_HAND)
_parts("body-interact-support-near-separate", EITHER_HAND)
_parts("body-mech-jar-grip body-mech-jar-twist body-mech-lift-support body-mech-lift-clear bms-hand-wrist-touch", BOTH_HANDS)
_parts("body-mech-luggage-tension body-mech-luggage-lift bms-hand-palm-open", R_HAND)
_parts("bms-hand-small-stop", L_HAND)
_parts("mature-contact-fingertip-lower-lip", EITHER_HAND+(("mouth",),))
_parts("bms-balance-left-palm-support", L_HAND+BOTH_FEET)
_parts("bms-footwork-front-toe-touch bms-footwork-side-glide bms-footwork-step-up-support", BOTH_FEET)
# Static body support can be understood when its lower limbs are cropped.
# Head orientation requires the head, but face may be intentionally turned
# away: do not require both face and hair or infer the gaze direction.
_parts("natural-head-turn natural-head-eyes-before-turn natural-head-return-front bms-head-tilt-right bms-head-tuck-extend",(("face","hair"),))


def digest(record):
    return sha256(json.dumps([record["target"],record["value"]],ensure_ascii=False,
                  sort_keys=True,separators=(",",":")).encode()).hexdigest()


def contract_digest(record):
    return sha256(json.dumps([record.get(k) for k in ("target","value","bindings","requirements","patches")],
        ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

# Frozen by the review, not regenerated at import time.
BODY_REVIEWED_DIGESTS = {
    'natural-action-stop-on-support': 'dc5317a452e4661964fff32d1d63f2de3962f9ea7a14219ff0e3ce9b266b1173',
    'action-basket-lift': '748291043ca51d03480bbd55f7d00454949f2f04c481fae4f73a8ba9d287192c',
    'action-book-return': '09ec46a1c91cdc4ac5fa7d90b00ec63f5ce66424b821645732850c10ab2ab372',
    'action-button-unfinished': 'b08fc4e1454f07c981290b185fe0d83b518a063cf2cedc7a97e143d3a02c4904',
    'action-clay-press': '62ffb38f9fc80bed568827018310ee756023be4c85326228186be4c481c72939',
    'action-cup-lift-early': '457841fe0417d98bab242361e6311e2c2913b893b67bad9cfd53b60349d419ee',
    'action-door-turn-pause': '41d4c7052b72863bb28f42cba9863325971f91f496f1bb766053bbe3a5564b0f',
    'action-half-rise-seat': '81460d1979b2719e90abad6bfd247a03300c2a954b66ea5ac32472b6abf37565',
    'action-handoff-held-item': 'b5db743bf1dd9961309391bec40d1742827fd2f43631328a4fe14496e71a755e',
    'action-handoff-receive-before-release': '3b4a116b09c76ddbb3ef0780d56d936dc50fc9b97eaee8b52c4a2e6b07e839b4',
    'action-map-fold': 'ea8303f3101cc6c7a9d753eb21ff2337b0d18ed4e1a76c13892544b70418cf8f',
    'action-receiver-precontact': '44d215be2c1de144c256da0f14f4ac60be35de24896e34c2d797ca689cc96218',
    'action-repair-align': '71b9cd4f6f2c25e055fb5ba85827c3d5a626001c754492ca3d3ff332ea00401a',
    'action-sketch-mark': 'd2d8657add5e3dae4b0de1105d1cead0d7fb5b8ab45ae9c3847986f6754ff405',
    'action-step-stop-turn': '81239dc3b6ec54ccf3715835cff1c680bea6c76907d96ccc7d9ab0cfee9353e6',
    'action-ticket-present': '846fed4e7548aa3e4f7d7a41b5fd4c681308d57641ebec103fa902dd23a80bc2',
    'action-umbrella-close': '75f94ed59e17249e9118f92f985c67d33614dfa7eb303ad526bea19ed06b3ae4',
    'action-umbrella-fasten-strap': '0dfddc4604f05e497d3ee80a5f90c19f07d3d1e171c7571bc7c04b985477f01b',
    'bms-action-brake-forward': 'd904f74b20614cbec6915276ca5ce34e5444146700e14898a121ab77ac0c912d',
    'bms-action-hair-tuck': 'b8a90b1cfa71cb08c467cf9afca69721f4323fc0dfa870ee79ce2a9b6025caa4',
    'bms-action-heel-entry': '2cddb32f3d1626583835e46a26d70c8fdc78263f8ba910de2b85efbcae08fe03',
    'bms-action-page-turn-first-contact': '3ebc7def8ff36be8f317fa3bedeb01a303afd38eb51389621879b847ce7723ed',
    'bms-action-pivot-on-ball': 'fe8f1878b1fe49c7526441d7bf5626a6660e468d4d5129049af43c764af0fe49',
    'bms-action-push-up-side-lie': '469bb7ff900c464fb2408e3b47d4272d945a0a3297428ad69b851486fc8eadac',
    'bms-action-recover-one-knee': '4170b4241cafaa101ae8e35a41c5b325ebf68b87dec664ca8e4df9b9fed5f976',
    'bms-action-rise-from-squat': '8a3390ea70c1b6c68beda41974e10322cf59e4a88d62e4f4bc7624d2d7ac4663',
    'bms-action-sleeve-adjust': 'fb9df5371e482026cd476c0a533787958635efe992d04618a64ede325a4ba453',
    'bms-balance-left-palm-support': '47514a4cc093a2bda5ab2074a7753ac8708b8711eccca5fa50d7aedcbe9dd5a7',
    'bms-balance-midline': 'a7b6213d94dd98acaa7e66b8f52fd706e263c752342b5e07f525ae4101856c93',
    'bms-balance-rear-weight': 'dc82628782b22eca4aeec404ca62520e44a1cd623db78edd1c410484239a79a3',
    'bms-footwork-front-toe-touch': '72a95edf136ca9ab78d26741e23060b786ffbf020450e590830f9b8d8360be3c',
    'bms-footwork-side-glide': '40dffbe326dfd28ee42da1e9ea08bd5ac1703ddde0ab31b3a5f68545cce78cdd',
    'bms-footwork-step-up-support': 'f4f5dd15494927d918e7dffb5789de19147c6c2fc1f700a7bceda44bcdfd754e',
    'bms-hand-palm-open': '984ba35a84c9484c921ce34ecb035588e713ee2f9506d9de80a1a5a699dd657c',
    'bms-hand-small-stop': 'e7fa8440f37704571a233a27164401b377deb2dd7300f398a5dd5889e22b0ce8',
    'bms-hand-wrist-touch': 'e7cee3b79daee5a3cae81d0323494cd63b0093fd443691bf9561918602a836bb',
    'bms-head-tilt-right': '732e0cd9989787e80ae9e49c9b72b0b1e38313844eca5fea46dcb6392bfe451e',
    'bms-head-tuck-extend': '75c500790da3f90296d2583ba6fbaa837e352de733ee3290fe7767e0ba3d5ac6',
    'bms-orientation-fold-forward': '3e7545e6ef7800aa94845f9a23012eb8a7b82ed5cd1e99450f5b22873dd63bbe',
    'bms-orientation-left-rib-turn': '677c90a60eb8726fa139b7d0d3724c6f4bc3862bab0b8f4b350a8a91ce6cd19b',
    'bms-orientation-one-shoulder-lower': '98924f1882f947e5c2f051e65f8d465c6a1f30ce91f9a415620b68a4b49bede3',
    'bms-pose-both-knees-heel-seat': '31e512d899e1d8432137b4857f42bd4ca19afdba19023904ef51354b59c0108a',
    'bms-pose-deep-squat-heels': 'e2c5617670392365c63f2c78045b8255ce78019057b5c844a8a05aaf9d7c0c12',
    'bms-pose-floor-cross-legged': '367bf7cf717e37a2204c1f5fa78dea1b3105cba74aec93e616a9af8c9c941fc2',
    'bms-pose-prone-forearm': 'e7477c78cdb17fc9d5b012f124a8d80f749e6e9f185fbb9d6addb79a4e5ee5ee',
    'bms-pose-seat-planted-feet': '9ab776dfa8ce35e5dc9d567fdcbdced816a9d0120dd81e5dbd85eca88633f4a6',
    'bms-pose-side-lie-stacked': 'f019b7ce444186e7c00081a60524c5b77b5a5f51fe74fcefaa320388833e6741',
    'bms-pose-side-seat-one-palm': '94482e670e6e542eddf3024aea0ade8423af55e49ae4ad35eb9c07c6aefa3690',
    'bms-pose-single-knee': 'd1da00264ea0d745bf43892fac180e5c37d1a4f8eda86c82dc047368d3253ab4',
    'bms-pose-stand-front-split': 'c083fe3b96f773568071186470df2e8728efd93dde6791ce6c97ff3cde437a1d',
    'bms-pose-stand-square': 'da75021103fca12596ec18fab0dc78e8d8c22989aa8ff7328d760e5101c2de92',
    'bms-pose-supine-bent-knees': '7784eb5a85713c6ad0106ec417277bea0a428e3d12681e84805773d0ae14b4cf',
    'body-interact-accept-forearm-balance': '2a96dca73d7eda8adcfbecc1c6874c129c064581635c3943b95df61a82c25aa8',
    'body-interact-close-stop-room': '3600836e0d50f8c8bcb8e2822503e69f9ef5758d7afbe7aceea3ba78522011ff',
    'body-interact-give-back-space': 'e784027a40118de5da39ededfc52987ca5dbe020571e3e5e377249d690946369',
    'body-interact-greet-lowered-elbow': '21484bf744fdf246ff4953dc5e33b2df25629567d5b290ce0e8d58710a43ae72',
    'body-interact-handoff-clear': '2c463ee0ea476688ce4663d47c924329b27430e93ec3e6426cc9bbaa44a481b0',
    'body-interact-handoff-contact': '73d00dc5dd66fefd518212c1b2aacc9d6d5f72e806fae8bee5a1d8413d925fd1',
    'body-interact-handoff-hover': 'ad32dd7cbb9b70f10a2525be80ac9ee13a62d2b1796c48b03758273215198934',
    'body-interact-handoff-release': '64500dbe9399fd31e0e01638a9942f37ccdc2680ce176e8532127204fb9424ae',
    'body-interact-offer-forearm-gap': '9ff6263263bd28c7a12e958f1862731a1a5860153a4eaa8646a60041bb835377',
    'body-interact-offer-on-surface': 'b7afe926e3339000269901e00028cdac77695da9e6ba442d37a864bdbcaf8164',
    'body-interact-prop-lift-one-edge': '29bd44fe724ba0a3ef42fd2b6022c730777ea7a09b35b4811582376da36463bc',
    'body-interact-prop-reach-open-gap': 'a124a28abab1f283920392bec0251e9200374a522fa78f225069cf09200963b6',
    'body-interact-prop-release-on-surface': 'ce07452a7177f5b6dcc59211e49d9d9eafe6756f6574f63e6bcd3c6f9431aacd',
    'body-interact-prop-slide-with-base': '77696cafc3c4bc815a520aaf39e37826d0f18b790962eccddb45fea98942f16d',
    'body-interact-reply-small-palm': '9e3e2bc14b780e2ff1c9b355ecc05f849b75686e6cb0078ffbdb7e1ce4bde4c7',
    'body-interact-steady-near-edges': '08b14d501c8eda00b804512a1658d3b16890e88284535a94ec9198dce826a4dd',
    'body-interact-step-side-offset': '9f300dbf6390f54ede6ab74d5f56d3e025cd7144bdf98c77bbf5eaad5a210c27',
    'body-interact-support-forearm-rest': '3346af1169b10b9dba23b7e742ff789c2057fe185ff9d880aa6a7814cf1499aa',
    'body-interact-support-near-separate': '42b819a14f1dead8341e26e9a308a3ea0238b034335bb9f756ef03e827cc79a5',
    'body-interact-support-palm-brace': 'b14c6a07f4f38c7b51d4c25f58951d29cb71f7760be1240e7617b7b986ad1d8a',
    'body-interact-support-seat-edge': '33a16cb512194ebd273f0b3ef747a0b8309603ad591b1009cc0855eb3e5790dd',
    'body-interact-wait-sideways': 'db8cd8914f2b72acc5ed2db6b31b5e863f70e72ee2cd601e431707f8b5739b9a',
    'body-mech-jar-grip': 'c95985dd6474a78ce66c21c0cbe8903c3c5db7e443fe067a4eda41974541b30c',
    'body-mech-jar-twist': '055386fe58607cea54303e987e505d74a99c077792b0a25f29fdcfe482a1c32d',
    'body-mech-lift-clear': 'fd933a12e59102ccf9477ba18678bb7c5c57b628dff6df73b7b136f724c7ecbe',
    'body-mech-lift-support': '495e71c24cbf92159be73797ab1246727efebe1227fa8762c9364b41fa0d3a91',
    'body-mech-luggage-lift': '93b799e6f6c8ce5330159d9a500845873b3416762d4d320d6baaaa6fbf6a0dba',
    'body-mech-luggage-tension': 'f1d87094d65dd97698c82439df5955ded22655b43f52876ee2f7e3bc96b0c50f',
    'dynamic-pose-cycle': '641d4b5c265387431ae32e002c03cbbb340453bf3b607b25a63a55f8efee967e',
    'dynamic-pose-dribble': '84083642c98d87838a38bd65d50424ca7b2f717f1341484028c152f9ae6bbeff',
    'dynamic-pose-jump': '32e03877a34ed4678fa2ae364a02f7d187ed24936017425d1c42d213d4517d16',
    'dynamic-pose-run': 'a07ab8628b6e1fd3b29b9eaa2619e25e15b6e1d2986e5654ffa965421bd78f81',
    'dynamic-pose-shoot': '30934f9d5e1795d8cdb105fd5bf0f0257330552358892a044cc4aa52a599850a',
    'dynamic-pose-stretch': '5b19d7eda25b2c0b0cc80a6ab461b8d13cc83cb2bae4100f74a25e700559df4f',
    'interaction-asymmetric-handoff': 'e9076d1498e1ec76702a7c39714da718d49573d5e40447dd8c07c6b34263a531',
    'interaction-move-aside': '3184505e437b5e3a5eaee3495db1d125be4628323eb0947d667ab32927babcdc',
    'interaction-open-shoulder-conversation': '772fad46b864065c5b00f0c1a227f8f1f5503c1d6b493e12f613f4901328603f',
    'interaction-read-different-pages': 'e51cdbbb9bc9d956c949d741388b1b7adad7ba3419e6751aee7447237e1f4c16',
    'interaction-respond-not-mirror': '538aaaf00b935ade8dc5ba17296e9059e3952399c70974adea4da60d4b4ebb71',
    'interaction-shared-rail-two-contacts': 'f62711ca1df9e9c9a88c01d3517549afae70d141807dd55ee80789948b0c85f2',
    'mature-contact-fingertip-lower-lip': '56debceb3f1c324c39f6f14fdeddb8369f6b71213f3d7b6fccaa6d46a09f0e79',
    'mature-pose-languid-poised': 'e170da7a20916723187401642ecae63dc9fdbf980059f10eccce3f821b5949b0',
    'natural-action-attention-return': 'aec3d16a2f1a197a59640dbb4714e6ef17cbcd9a2285c2ee9165d44f7ff581b1',
    'natural-head-eyes-before-turn': '5b35a5032ba5c237efc2f79fa529cbd14aeaa2a6d4aeece2fc0e8098cebb5f7a',
    'natural-head-return-front': '07cb07bff0bcba06b0779c43810d40fdd71e67d9d9d1d9450ab11a66757e433a',
    'natural-head-turn': '4a9dfb25a42471bd58f98d46c33e1f753c9be167d2c1e9203af6bfc311d6ec11',
    'natural-pose-stair-pause': '4a30d929daedb364987cc4f9f0bc987a6a4f6e3399aae4d7408f11743add40c0',
    'pose-asymmetric-standing': 'f0ff5682d0843844cd3f72cd11e6788a899af4a0b7476324b676472111b8edfc',
    'pose-elbow-knee-supported': 'a977b04b744b86e525adcc7ad33f5807b6139b473326246a4eef74e833980c62',
    'pose-free-hand-brace': 'a29eefbdabbf3bf756867b55ae86cea11297d8fa9e0373a43d697ff910fbf64a',
    'pose-palm-rest-up': 'dec2899cd2d0169fec54b02fe472d614f5df4a8a2ce89543c303c9608252425b',
    'pose-rail-staggered': 'ef8d0a72e192d71f6d6e052fd42973acd61f985ec930242f2937d223fe13420c',
    'pose-seated-side-offset': '8aeeb949ff11601c6b55353540abbc332e140b8f51c0c04db133d62c2debd0cc',
    'precision-motion-shutter-crisp-reference': '4e1e2a4ca03af62106bd84a2b570c41aca78f9b92b55b5ea8a46cc0f1d6213ca',
    'precision-motion-shutter-fine-trace-reference': '81e98176c251f794dfdbeadf2c042fa6d01c1367377615bdabf50ca788189bc1',
}
BODY_CONTRACT_DIGESTS = {
    'natural-action-stop-on-support': 'ec2544d5ae9bedfd2d848e3f53ce7d927429acc6c5305afd997d3f6a3903c44d',
    'action-basket-lift': '517e959bd8cb3547fbfb287168d534058377fa6e5bb715fff9b6702c242cd510',
    'action-book-return': '01f17b490356e54e9d004c4e9df35072366e5249f789d39c152c2da823021c66',
    'action-button-unfinished': 'b6f5a1af3e0f33c04da5bac2afba932421ba8c5593f4db4db374bbb30de59560',
    'action-clay-press': '749b70a9796e8033d0d168966349d0fe7c6ff42752f9f31302a6de92db5d8b79',
    'action-cup-lift-early': 'ffc243a84fa001be67629d5a6af11d28eab819f981f54df58b5fa3ac28db99a3',
    'action-door-turn-pause': '8576a5e27ed626f8b511b140ee0a8f72ba3fd5e4a25d8f4a14997fb040f0a097',
    'action-half-rise-seat': 'c8784c2164ae93a18c32a82c04a77599fd6e58e3109c96f23f24f9a3bccfa2e9',
    'action-handoff-held-item': '8500db4c86b2c21688dcc46f1e467c14751b44bacc7c57740201891aed77644b',
    'action-handoff-receive-before-release': 'ddd1aa0a9ef9610bbb46fed6a9ed20bca19c839538482051c2b2bbfe81901e04',
    'action-map-fold': '9db666f113f0d8379dd20778345e7db4653966539094a75298e434c3b24bb057',
    'action-receiver-precontact': 'd19912be1c24e6404016b0d6f07e137e0b1f496b08360b1640a060a65a751b06',
    'action-repair-align': '5992b53a970828ecaa4abe3814e0f1b60d09578c028098239382eac7d7d0a9ed',
    'action-sketch-mark': '4cf8a6bc9dd166974be9af6dfda3852003464c05dd3446a7a5426f52184dae61',
    'action-step-stop-turn': '1d5751e59c8223c796510f8189d07a347487f93d45fd7de54f531a7ce1c01a2e',
    'action-ticket-present': 'a6bb1aaf4e8ccb6d0f615e714b89ef6f390c7a0c3314c9f898da94681ad62a54',
    'action-umbrella-close': 'cfd4ac2ae0f455fdd31ad13c8587c6dfe0be45611f7956c989d4a1a49547cf41',
    'action-umbrella-fasten-strap': '8fca90c066a299f3e71ca54b3aba5f296f2c2c4d1e3143f794106a7c16c56efe',
    'bms-action-brake-forward': '29400ffdbe398effc7692c97d95c3f123fbfc441ad814ff13c4f60fb537b0d37',
    'bms-action-hair-tuck': '795ce6bd924c9e87d8cd30a2bd88d275999c204398b872ab48e643638e054646',
    'bms-action-heel-entry': '4cecc17353ec717c81454b3cd6d0c55f26a7998ac8f90bffce3d4bae4d3baeb8',
    'bms-action-page-turn-first-contact': '276863097f02e4199aa2d4b6915f4f09c765f25487e6ef423390bbf345f197ec',
    'bms-action-pivot-on-ball': '521dfef9d5ca85f87fb00d7bb4fffb526ea4dd294706d6527f35b635579ee00d',
    'bms-action-push-up-side-lie': 'cf1ae199de88e2c989e2e0cb7d416036418e1e9e8994766d1b3e3cbb3c1f47eb',
    'bms-action-recover-one-knee': '78c3325f65c9df211bba90289bc83cf0a4057d92fb0574f85b3197c85f732fa7',
    'bms-action-rise-from-squat': '416983cd0c0cf5c6dec930de6884b2145e238773209981ea4e625aa0dd19d95a',
    'bms-action-sleeve-adjust': '94a693a536fd74b8a38efb89377fcea81b7e9c181478a38df8b9f44e07e5d333',
    'bms-balance-left-palm-support': 'ccef81350ea6d7045d0b02abcdc4f97a4bd7e9e07b5988950cced7408ba5a08e',
    'bms-balance-midline': '8bdaac9b7e6dbbc1a1ee5c8c13d3a77acd34ade36c6395f592cfd38fcca17df3',
    'bms-balance-rear-weight': '53fece2e93c8d334c2e1604bc2400507b785613d61f280079888f0e83f1a93e6',
    'bms-footwork-front-toe-touch': '9851c4fd5b04bd22f283e9be9407401bdf2a3c9a3d09be4c66dd080961d6d458',
    'bms-footwork-side-glide': '3e0ba8433afa5e0b856027d008acc686c4540f8d91ac567178116cea12863888',
    'bms-footwork-step-up-support': '81faa3905ef20233f845fe7fb2b3ca705709a8bf63d0710fb2dc8f6a8df9d19d',
    'bms-hand-palm-open': 'edb8f63979d77d61d6fede55d612dfc5b875f8ea2f9055d203c11ceede98c88a',
    'bms-hand-small-stop': '3777bbaff04da7fa724abb19dcc01a34d2b2cfcf6262787d595cbd20c83bcfff',
    'bms-hand-wrist-touch': 'bab5e81f8c5212708f1c6a4330857671b9b2b5462054ab16489d3d8ca9864dca',
    'bms-head-tilt-right': '46a6da4732531809645649bb4280994590d30c3ba288f3eeceb59b6522af7df5',
    'bms-head-tuck-extend': 'df5d38464bcdb65b671eaacaabf91936e93f72c999e36dc7c8ed7fc4df724be9',
    'bms-orientation-fold-forward': '81ed404501ce384a3d560eb9a0d05d36894a7bc1d5b5c1e65655300ba35b917b',
    'bms-orientation-left-rib-turn': '44d5e3e31e673091d34efb5bb22cf2b00130fd5f84aeed5c2e3e14e51ba8c738',
    'bms-orientation-one-shoulder-lower': 'aa88f36c15773cc0fa3d2433caa245593dfd55c2ee90c1d4dbf62841975a57cc',
    'bms-pose-both-knees-heel-seat': '2a7f9d5d2a62cae4a2e60d331baa50a7fd4d7e7c48b2f4a5c24f51072a4c64f5',
    'bms-pose-deep-squat-heels': 'b9f58086200b4d78215457aee76153de3feeb96c08efc581015f25ad9e4d4fea',
    'bms-pose-floor-cross-legged': '0db66f87e81e38cb067127525af7da58b434e6730a39ffd354f5e886cb1b89e3',
    'bms-pose-prone-forearm': '8e9350b8dff6a58847b654cc43290ab55b6cb4a9c9caff7cb65adab637180fc6',
    'bms-pose-seat-planted-feet': 'e0e1c30959143ea2bc6b93cfc42360b52761a431c9b8fda2c1caeeaa7f8de683',
    'bms-pose-side-lie-stacked': '564a4a83483c0ac9d6c3374191987d43f8f47d6f4ef028a933e4211847fb6107',
    'bms-pose-side-seat-one-palm': 'a9e985f32a4123c9371115513b78a3611ffe5aacedf45a6573b129bb091b3031',
    'bms-pose-single-knee': '3b03fd8f429a81c0f541c2427b5537507c9b9cff6a1eda67b44aba3d580d38c3',
    'bms-pose-stand-front-split': '963f2b9c6648bae029a302fb0ef08ccac71d3cc8bdda9e25ed540e93f3f75104',
    'bms-pose-stand-square': '9df4bfdaf2b3bfcd1402a0484e3d803972db27c9e9908aab5fc97db8e9a1b092',
    'bms-pose-supine-bent-knees': '8c9d5672e7003fd4b06b7931866952a94a5e15f2286862a483582e2353d6b356',
    'body-interact-accept-forearm-balance': '2539db731aee7c71d451bd0853802f1616d4eff921643b7b97d9eebe066bd75c',
    'body-interact-close-stop-room': 'd9ac4baec8c94321faf06646937a2f8c3adc631638340bdd65117b4c2ac1965e',
    'body-interact-give-back-space': 'fdea9ed70f514c5c0c44db7dbf89013daf88f8b60516f1166b928fbf505f3636',
    'body-interact-greet-lowered-elbow': '5078c59287ee39eae0f2cb1582477a3605f1a335a4766268cd3172f1cf2f5432',
    'body-interact-handoff-clear': '0f858a8f3590a96a615a6189625bd2e1cc54c1bd4049d31a91ffaa5f9a0f5bbc',
    'body-interact-handoff-contact': 'fbd0d165c51a2afa89468a7b3a80651331c6dc02f410782367583abbed03c2f6',
    'body-interact-handoff-hover': 'b05b0877df22ec751179d397974e4fd77e9dc3710e6c04825c40d6395e7597d0',
    'body-interact-handoff-release': '60ced6934946deaeee5841e06bbe4b119840a540761d8e0b302e6ebdb8898ce3',
    'body-interact-offer-forearm-gap': 'd6a0851f5bfa6dacc1f3a2d5be3d72f26700ac3849b615befa05f74151ceee64',
    'body-interact-offer-on-surface': 'ad3514647f3b1d2e633350b7c9894af4ee89b8c653794fcac2fe3d70a441b78a',
    'body-interact-prop-lift-one-edge': 'd4d6504facec16d128694d70de37a4ec4cbf7d972e0a626b27e7911587c81eb9',
    'body-interact-prop-reach-open-gap': '03d1b36aecd8957db7bf3e532153bb42be257221be8887e7ce72f2af10d5160e',
    'body-interact-prop-release-on-surface': '75e4ca36182bdd390f45e66eec2b61f20e19cde170cda10e130e5d8361787de9',
    'body-interact-prop-slide-with-base': '69e76f826e6ac02f53ce72d47a8925741c22c24c81d490e80423026192935f72',
    'body-interact-reply-small-palm': '95ba5c3a9a54e6fefc287cefaaf9e528a22517e17047495a518518c13108f0c2',
    'body-interact-steady-near-edges': 'd865ac0935c8b1133b296184499ddc9a66e0aff3a6a6e127eaf48331fbeb97db',
    'body-interact-step-side-offset': 'a30f8ce36942119efc081f08105f0ecedf5f585469577e3c452b9c4a3a9be97f',
    'body-interact-support-forearm-rest': '2363f7f730cc2e9abc1dbcf17d7038e9c65753029022b985843a68121bf09b46',
    'body-interact-support-near-separate': '5b4e1a496f9b554109604747041015ab06af454730c42595c0ef48f389f8753d',
    'body-interact-support-palm-brace': '7f488d7e948c75a96ea611181ae54d26717da085a9aaf44edb6015c4741add66',
    'body-interact-support-seat-edge': '99786c9f16498162c7d84f2133e5004ea6b778873e9ec92639a88724171bc967',
    'body-interact-wait-sideways': 'b5cb5c12b2c4c76d8bdd2db31253886871348b140c2ce7d675fa1bb2a516c7c7',
    'body-mech-jar-grip': '86094710d67102a1a11824184dc5093bd45488a287325809b8f65190994b6541',
    'body-mech-jar-twist': '7d4d72a46d848ff65c142e84ae45e7bb151dfc9b82d659dc56643492ac69e139',
    'body-mech-lift-clear': '0171b0f9ecbb635d374c514f7a3470a603bd92621a4ec78c18fbe65dba92baa0',
    'body-mech-lift-support': '07b8d590ef929a26aecbc450989bc04e2d514926cfdfffe6465ed0d94d89cf04',
    'body-mech-luggage-lift': 'aa6343bc9653425a3d17d63321e59904ca97758eb756f3cb6f9771093bcf6529',
    'body-mech-luggage-tension': 'deba2930dfa83ed6f5cf8166235ecbf440a288b5eea015c7e0d73a0a25e34563',
    'dynamic-pose-cycle': 'a2c7304ca28845851506c47050704e3698dd02c1ffebce0d7c8484632e0bf02f',
    'dynamic-pose-dribble': 'ac77468bc348c2d28d6d6a1cba449ac5d4c11c4e2b616a3f5ad8281bf0ad5ada',
    'dynamic-pose-jump': '644df4ab728ceaf2bf58e277c15750cde5d74d00a20a56884d53db0ab9350186',
    'dynamic-pose-run': 'f54f8fccf19be8a8448eff174eec62abed90eef9a8ee4067fa5b3f3f0af275d6',
    'dynamic-pose-shoot': 'f8d13a633d2791adf1877528db1b6916d1c733fb8fd9cd9c4ea57511f57b1fb4',
    'dynamic-pose-stretch': 'ef796ac749bb3a0366ddaec78a79e7fb10f69904628bd6c426b98aa55115b860',
    'interaction-asymmetric-handoff': 'eccb14361ab468df10663cf40e9e4e62c0ccb16c4dfc7d705742b66c15119c0f',
    'interaction-move-aside': '269abe13bef7e4396801fa04b085d7c144c4f1e170ea74bed0afd4a2f0e9d4fa',
    'interaction-open-shoulder-conversation': 'da1e75e244c05d1ba33c5ead1a2e7f81803a5e435d67eeb272ea717dad6871fa',
    'interaction-read-different-pages': '583631347f771251e21b14cf3ed1949b80313363f7845d9ed8300c205626cd96',
    'interaction-respond-not-mirror': '3c6c740ca4226373cfaef9c2e714553f08082c535505af617ab088a785b91e1b',
    'interaction-shared-rail-two-contacts': 'cd6a7a33351b2ec7cf156dab4f5bab61251ace148e9ffbbc7becbd95565e1d45',
    'mature-contact-fingertip-lower-lip': 'e663658f1d7d3ea873c1e7128675e2eb82bf6e87b6612d139c138b0af8eb525a',
    'mature-pose-languid-poised': '7b6dcb3c3c3c35174108010763248f7151ca34cf35ee23fef6fae82e9ec0c234',
    'natural-action-attention-return': 'f89de000873ffc9247d0b11146557ec37847c84a22c99ea0728f56fd5363dc76',
    'natural-head-eyes-before-turn': '5393507f1c6c5a402996c2e5535b5705572022d4e64df4b4e2b3966cc15e4d4c',
    'natural-head-return-front': 'dda9ba1a09a2a7528798e372890af44cb3060544c1ee3772ed401e21fce37f77',
    'natural-head-turn': '89a08d3660c2ed208baa1f792ceae8fa2c83d63b7208e07db043943a5f1995db',
    'natural-pose-stair-pause': 'e52035b82f3e031f63ac822bf3e23091b88c886678f7825d8dbe6dabab8d99f0',
    'pose-asymmetric-standing': '0ece025796eaef503c554949723c1fdcf14441729f89c43441900ebda846751f',
    'pose-elbow-knee-supported': '1449db8635d68e2f16b5eff40fdea316c4644200e684fad5cddf322f36392dc3',
    'pose-free-hand-brace': '26cfb58e80345a3210e26f4da3da866910293053739afeaa6a8454ce431846b4',
    'pose-palm-rest-up': 'fb8af8a9c5466f14af6b139f984a362f75c23a8df36af2b20b191c67c7ae7792',
    'pose-rail-staggered': '539e5005f53268587dc8c50cd566a6ec2f417cb2bf500c562b66eaef69ae1356',
    'pose-seated-side-offset': '9c4ece371433ded9b064f5b3ff9d889ce898f53ef9976ecf35e26754cc909d54',
    'precision-motion-shutter-crisp-reference': '45caa82e8773feac2991a8b5acd313376c35a8a6a89dc7c21cc1163971b4a298',
    'precision-motion-shutter-fine-trace-reference': '583cd634aa378758209edd620973cb25b9ce6962b75cbe947e556a6e51515aad',
}


@lru_cache(maxsize=1)
def _reviewed_records():
    from .assets import load_asset_catalog
    return {a["id"]:a for a in load_asset_catalog()["assets"] if
            a["id"] in BODY_ASSET_FACTS and contract_digest(a)==BODY_CONTRACT_DIGESTS.get(a["id"])}


def _template_match(template, value, env):
    """Match the whole actual value, collecting only bounded placeholder data."""
    if type(template)!=type(value):
        return False
    if type(template) is str:
        parts=[];slots=[]
        for literal,slot,_,_ in Formatter().parse(template):
            parts.append(re.escape(literal))
            if not slot:continue
            if slot in env:parts.append(re.escape(env[slot]))
            elif slot in slots:parts.append(f"(?P={slot})")
            else:
                slots.append(slot);parts.append(f"(?P<{slot}>[^{{}}\r\n]{{1,256}}?)")
        match=re.fullmatch("".join(parts),value)
        if match is None:return False
        env.update(match.groupdict());return True
    if type(template) is list:
        return len(template)==len(value) and all(_template_match(a,b,env) for a,b in zip(template,value))
    if type(template) is dict:
        return template.keys()==value.keys() and all(_template_match(v,value[k],env) for k,v in template.items())
    return template==value


def reviewed_body_values(attr, value):
    """Exact reviewed mechanisms or fully matched bound values only."""
    for identity,record in _reviewed_records().items():
        if record["target"].rsplit(".",1)[-1]!=attr:continue
        context={}
        candidate=value
        if attr=="interaction" and isinstance(value,dict) and isinstance(record["value"],dict):
            # The asset writer preserves old, unrelated gaze targets. Do not
            # discard the exact reviewed relation witness merely for those.
            permitted=set(record["value"])|{"gaze_targets"}
            if set(value)<=permitted and set(record["value"])<=set(value):
                candidate={k:value[k] for k in record["value"]}
        if not _template_match(record["value"],candidate,context):continue
        if identity=="natural-head-turn":
            if context.get("side_label") not in ("左","右"):continue
            if context.get("extent_label") not in ("侧面小幅转动，停在不到正侧面的斜角","后方转过小半圈"):continue
            context["side"]={"左":"left","右":"right"}[context["side_label"]]
        if identity=="body-interact-prop-reach-open-gap":
            if context.get("side_label") not in ("左","右"):continue
            context["side"]={"左":"left","右":"right"}[context["side_label"]]
        yield identity,context


def body_value_facts(attr,value):
    facts=set()
    for identity,env in reviewed_body_values(attr,value):
        facts.update(BODY_ASSET_FACTS[identity])
        if identity=="natural-head-turn":
            facts.add(("body","head_"+env["side"]))
    return facts



# Exact reviewed silhouette/essential foot action classification. No source-ID
# assumption, false "current pose" from a method name, or unknown motion guess.
_BODY_SILHOUETTES = {
    "pose-seated-side-offset": "seated", "pose-elbow-knee-supported":"seated",
    "bms-pose-both-knees-heel-seat":"low","bms-pose-deep-squat-heels":"low",
    "bms-pose-floor-cross-legged":"seated","bms-pose-seat-planted-feet":"seated",
    "bms-pose-side-seat-one-palm":"seated","bms-pose-single-knee":"low",
    "bms-pose-prone-forearm":"lying","bms-pose-side-lie-stacked":"lying","bms-pose-supine-bent-knees":"lying",
    "dynamic-pose-run":"stride", "dynamic-pose-jump":"jump", "dynamic-pose-stretch":"stretch",
    "dynamic-pose-cycle":"foot",
    "action-half-rise-seat":"foot","action-step-stop-turn":"foot","bms-action-heel-entry":"stride",
    "bms-action-pivot-on-ball":"foot","bms-action-brake-forward":"foot",
    "bms-action-rise-from-squat":"foot", "bms-action-recover-one-knee":"foot",
    "natural-action-stop-on-support":"foot",
    "bms-footwork-front-toe-touch":"foot","bms-footwork-side-glide":"foot","bms-footwork-step-up-support":"foot",
}

def body_silhouette_facts(attr,value):
    result=set()
    for identity,_ in reviewed_body_values(attr,value):
        if identity in _BODY_SILHOUETTES:
            result.add(_BODY_SILHOUETTES[identity])
            if identity in ("dynamic-pose-run","bms-action-heel-entry"):
                # A specified step/contact pattern is not generic walking.
                result.add("foot")
    return result

def _ancestors(key):
    values={key};queue=[key]
    while queue:
        for parent in BODY_PARENTS.get(("body",queue.pop()),()):
            if parent not in values:values.add(parent);queue.append(parent)
    return values


def body_opposites(key):
    """Only proved mutually exclusive still states; no transition assumptions."""
    ancestors=_ancestors(key)
    pairs=(
        ("standing","seated"),("standing","kneel"),("standing","squat"),
        ("standing","lying"),("standing","airborne"),("seated","lying"),("kneel","lying"),("squat","lying"),
        ("head_left","head_right"),("supine","side_lying"),("supine","prone"),
        ("side_lying","prone"),("single_knee","both_knees"),
    )
    return {right if left in ancestors else left for left,right in pairs
            if left in ancestors or right in ancestors}


def hidden_body_parts(scene, identity, env):
    """Return actual excluded required groups, never infer visibility from tags."""
    from .frame_visibility import motion_part_visible
    missing=[]
    for slot, groups in PARTS.get(identity,{}).items():
        actor=env.get(slot)
        if actor is None:continue
        for group in groups:
            choices=tuple(p.format_map(env) for p in group)
            if not any(motion_part_visible(scene,actor,part) for part in choices):
                missing.append({"actor":actor,"parts":list(choices)})
    return missing


def reviewed_asset_hidden_parts(scene,record,env):
    identity=record["id"]
    if contract_digest(record)!=BODY_CONTRACT_DIGESTS.get(identity):return []
    return hidden_body_parts(scene,identity,env)


def body_visibility_issues(scene):
    """Re-check selected exact source after an arbitrary crop mutation.

    Local actor fields use their path owner, while global relation fields use
    the exact bound participant list only; no role is guessed from prose.
    """
    found=[]
    for path,row in scene.get("fields",{}).items():
        if not isinstance(row,dict) or row.get("status") not in ("specified","inherited","variable"):continue
        source=row.get("source","")
        if not isinstance(source,str) or not source.startswith("asset:"):continue
        identity=source[6:]
        if identity not in PARTS:continue
        attr=path.rsplit(".",1)[-1]
        for matched,env in reviewed_body_values(attr,row.get("value")):
            if matched!=identity:continue
            if path.startswith("subjects.") and len(path.split("."))==3:
                env["subject"]=path.split(".")[1]
            elif path.startswith("character."):env["subject"]="main"
            # Two-person relation matching binds participant IDs in list.
            for missing in hidden_body_parts(scene,identity,env):
                found.append({"severity":"error","code":"BODY_ASSET_VISIBILITY_CONFLICT",
                    "path":"fields."+path,"related_path":"framing",
                    "message":"已选动作的必要可见部位被排除；请调整裁切或另选动作。","asset":identity,**missing})
    return found
