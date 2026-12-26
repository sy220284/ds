"""Local performance and physiology terms, with content-reviewed witnesses.

These are actual visible claims, not inferred emotions or medical diagnoses.
Transition phrases do not establish a new spatial target or guarantee that a
still image differs from a resting phase.
"""
PERFORMANCE_TERMS = {
    "brow_expression": {
        "raise":("抬眉","眉毛上抬"), "inner_up":("内眉上抬","内眉尖上抬"),
        "inner_in":("皱眉","眉头收拢","内眉收拢"), "tail_up":("挑眉","眉尾抬起"),
        "left_tail_up":("左眉尾抬起","左侧眉尾抬起"),"right_tail_up":("右眉尾抬起","右侧眉尾抬起"),
        "even_raise":("双眉上抬",),"rest":("眉间放松","眉部放松"),
    },
    "cheek_expression":{
        "lift":("面颊上抬","双颊上抬"),"left_lift":("左侧面颊上抬","左脸颊抬起"),
        "puff":("鼓腮","鼓起脸颊"),"rest":("面颊放松","脸颊放松"),
    },
    "jaw_expression":{
        "brace":("咬紧下颌","咬紧牙关","咬肌绷紧"),"drop":("下颌下放","下颌下落"),
        "tuck":("下巴内收","下颌内收"),"rest":("下颌放松","咬肌放松"),
    },
    "physiology":{
        "sweat":("汗珠","汗水","汗液","汗痕","出汗","流汗"),
        "flushing":("皮肤泛红","面部泛红"),"eye_redness":("红血丝","眼白泛红","眼白红血丝"),
        "tear_film":("眼泪","泪水","泪光"),"tear_track":("泪痕","流泪","泪水滑落"),
        "goosebumps":("鸡皮疙瘩","皮肤立毛"),"tremor":("局部颤抖","局部颤动"),
        "pallor":("皮肤泛白",),"under_eye":("眼下状态",),
        "under_eye_dark":("眼下灰褐阴影","黑眼圈"),"under_eye_line":("眼下细纹","下睑细纹"),
    },
}
PERFORMANCE_PARENTS = {
    ("brow_expression","inner_up"):("raise",),("brow_expression","tail_up"):("raise",),
    ("brow_expression","left_tail_up"):("tail_up",),("brow_expression","right_tail_up"):("tail_up",),
    ("brow_expression","even_raise"):("raise",),
    ("cheek_expression","left_lift"):("lift",),
    ("physiology","tear_track"):("tear_film",),
    ("physiology","under_eye_dark"):("under_eye",),
    ("physiology","under_eye_line"):("under_eye",),
}
# Actual individual local descriptions, not names.
_LOCAL={
 "brow-motion-natural-rest":("brow_expression","rest"),
 "brow-motion-inner-up":("brow_expression","inner_up"),
 "brow-motion-inner-in":("brow_expression","inner_in"),
 "brow-motion-left-tail-up":("brow_expression","left_tail_up"),
 "brow-motion-right-inner-up":("brow_expression","inner_up"),
 "brow-motion-even-raise":("brow_expression","even_raise"),
 "brow-motion-released":("brow_expression","rest"),
 "expr-one-brow-lift":("brow_expression","right_tail_up"),
 "cheek-motion-resting":("cheek_expression","rest"),
 "cheek-motion-small-lift":("cheek_expression","lift"),
 "cheek-motion-high-lift":("cheek_expression","lift"),
 "cheek-motion-one-side-lift":("cheek_expression","left_lift"),
 "cheek-motion-slight-puff":("cheek_expression","puff"),
 "cheek-motion-release":("cheek_expression","rest"),
 "jaw-motion-soft-rest":("jaw_expression","rest"),"jaw-motion-slight-drop":("jaw_expression","drop"),
 "jaw-motion-short-brace":("jaw_expression","brace"),"jaw-motion-release-brace":("jaw_expression","rest"),
 "jaw-motion-tiny-tuck":("jaw_expression","tuck"),"jaw-motion-settled":("jaw_expression","rest"),
}
PERFORMANCE_FACTS={k:(v,) for k,v in _LOCAL.items()}
# All 57 compound expression descriptions reviewed. Keys below are additional
# independent facts supported by the actual visible description. Mouth/lid
# typed facts are emitted by their own guards and never inferred from title.
b="brow_expression"; c="cheek_expression"; j="jaw_expression"; m="mouth_expression"; g="gaze_expression"; p="physiology"
_EMOTIONS={
 "gentle":((c,"rest"),),
 "delighted":((c,"lift"),),
 "curious":((b,"inner_up"),),
 "appreciative":((g,"soft"),(b,"raise")),
 "playful":((m,"one_corner"),(b,"tail_up")),
 "relieved":((j,"rest"),),
 "assured":((g,"focused"),),
 "pleasant-surprise":(),
 "satisfied":(),
 "resting-neutral":((b,"rest"),),
 "listening-neutral":((b,"inner_up"),),
 "evaluating-neutral":((b,"inner_in"),),
 "focused-neutral":((g,"focused"),),
 "neutral-wait":((j,"rest"),),
 "reserved-warmth":((c,"lift"),),
 "reserved-doubt":((b,"raise"),),
 "held-disapproval":((c,"rest"),),
 "suppressed-concern":((b,"inner_up"),(b,"inner_in")),
 "guarded-sadness":(),
 "tearful-smile":((p,"tear_film"),(m,"closed_smile")),
 "suppressed-laugh":((c,"puff"),),
 "unspoken":((j,"drop"),),
 "bitter-smile":((m,"one_corner"),),
 "surprise-softens":(),
 "backlight-squint":((b,"inner_in"),),
 "thought-drifts":((g,"relaxed"),),
 "deliberate-poker":((b,"rest"),),
 "laugh-fades":((m,"fading"),),
 "tension-uncoils":((j,"rest"),),
 "coax-soft-ask":((b,"inner_up"),),
 "coax-protest":(),
 "coax-smile-under":((c,"puff"),(m,"closed_smile")),
 "coax-playful-face":(),
 "shy-attention-recedes":((g,"relaxed"),),
 "shy-holds-lips":((j,"tuck"),),
 "shy-one-cheek":((c,"left_lift"),),
 "shy-caught-off-guard":(),
 "tsun-proud-front":((b,"raise"),),
 "tsun-cool-soft-eyes":((g,"relaxed"),),
 "tsun-jaw-holds-smile":((j,"brace"),(m,"one_corner")),
 "tsun-smile-escapes":((m,"one_corner"),),
 "hesitant-answers":(),
 "hesitant-gaze-returns":((g,"focused"),),
 "hesitant-jaw-softens":((j,"rest"),(m,"one_corner")),
 "hesitant-restraint-remains":((b,"rest"),),
 "social-ingratiating":((b,"inner_up"),),
 "social-shy-praise":((c,"lift"),),
 "social-tough-soft":((c,"lift"),),
 "social-teasing":((b,"right_tail_up"),),
 "social-understanding":((g,"focused"),),
 "social-indifferent":(),
 "social-bright-joy":((c,"lift"),),
 "social-playful-victory":((c,"lift"),(b,"tail_up")),
 "social-caught-laughing":((j,"drop"),),
 "social-feigned-calm":((j,"brace"),(b,"rest")),
 "social-polite-refusal":((c,"rest"),),
 "social-encouragement":((b,"even_raise"),(m,"closed_smile")),
 "beat-anticipation-first":((b,"raise"),(c,"rest"),(m,"emerging")),
 "beat-anticipation-answer":((c,"lift"),),
 "beat-surprise-question":((b,"inner_up"),(j,"rest")),
 "beat-surprise-understand":((b,"raise"),(c,"rest")),
 "beat-sadness-contained":((b,"inner_up"),(c,"rest")),
 "beat-sadness-resolve":((j,"rest"),),
 "beat-smile-downcast":((c,"lift"),),
 "beat-smile-subsiding":((m,"fading"),),
}
PERFORMANCE_FACTS.update({"emotion-"+key:tuple(value) for key,value in _EMOTIONS.items()})
# Exact reviewed visible cue types. Never infer bright/dim environment from a
# pupil, emotion from flushing or diagnose fatigue from an eye-area detail.
_PHYS_GROUPS={
 "flushing":("flush-cold-nose","flush-heat-cheeks","flush-effort-neck","flush-cheek-ear-spread","flush-ear-tip"),
 "sweat":("sweat-run-temples","sweat-heat-hairline","sweat-palm-film","sweat-clavicle-damp-hair","sweat-upper-lip"),
 "eye_redness":("redness-wake-eye-corners","redness-fatigue-lower-conjunctiva","redness-wind-outer-edge","redness-inner-corner"),
 "tear_film":("tear-wind-waterline","tear-relief-inner-pool","tear-well-not-fall"),
 "tear_track":("tear-single-track",),
 "tremor":("tremor-cold-lower-lip","tremor-cold-knuckles","tremor-adrenaline-finger","tremor-release-fingertip"),
 "goosebumps":("goosebumps-cold-upper-arm","goosebumps-wind-neck","goosebumps-wet-forearm","goosebumps-upper-back"),
 "pallor":("pallor-lip-line","pallor-cool-knuckles","pallor-nose-blanch","pallor-jaw-fade"),
 "under_eye":("under-eye-wake-puff","under-eye-sleep-fold"),
 "under_eye_dark":("under-eye-fatigue-hollow",),
 "under_eye_line":("under-eye-dry-fine-line",),
 # Breath, swallow, pupil are neutral necessary features. The catalogue
 # declaration/visibility proof is reviewed; no broad affirmative exclusion
 # proposition is emitted for their mere existence.
 None:("breath-run-upper-chest","breath-relief-exhale","breath-quiet-inhale","breath-held-throat","breath-even-rest",
       "swallow-throat-crest","swallow-throat-release","swallow-after-sip","swallow-tight-jaw",
       "pupil-dim-relaxed","pupil-bright-small","pupil-mid-balanced","pupil-backlight-shade"),
}
PHYSIOLOGY_FACTS={"phys-"+identity:((("physiology",key),) if key else ())
                  for key,ids in _PHYS_GROUPS.items() for identity in ids}
PERFORMANCE_FACTS.update(PHYSIOLOGY_FACTS)
