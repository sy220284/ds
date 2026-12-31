"""Reviewed domain propositions, separate from search labels and prose.

Only whole literal phrases, actual typed values and exact reviewed catalog
values establish facts. A catalog title, an unbound reference and an arbitrary
substring are never evidence. Directional implication is not equivalence.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
import hashlib
import re
from .author_facts import scoped_clauses, field_text
from .gaze_semantics import gaze_landing_terms, CLOSED_EYELID_TERMS
from .wardrobe_vocabulary import ATTIRE_TERMS, MATERIAL_TERMS, ATTIRE_PARENTS, MATERIAL_ASSET_FACTS, look_witnesses
from .appearance_vocabulary import APPEARANCE_TERMS, APPEARANCE_PARENTS, APPEARANCE_ASSET_FACTS, APPEARANCE_REVIEW_AXES
from .body_vocabulary import (BODY_FIELDS,BODY_TERMS,BODY_PARENTS,BODY_ASSET_FACTS,
    BODY_REVIEWED_DIGESTS,body_value_facts,body_opposites,body_visibility_issues)
from .wardrobe_precision_vocabulary import (PRECISION_TERMS, PRECISION_PARENTS, PRECISION_AXES, PRECISION_LABELS,
    PRECISION_ASSET_FACTS, PRECISION_ASSET_DIGESTS, palette_color_facts, look_asset_witnesses, precision_carrier_issues,
    literal_palette_color, qualified_garment_color)
from .mouth_vocabulary import MOUTH_TERMS,MOUTH_PARENTS,MOUTH_ASSET_FACTS,typed_mouth_facts
from .performance_vocabulary import PERFORMANCE_TERMS,PERFORMANCE_PARENTS,PERFORMANCE_FACTS
from .global_vocabulary import GLOBAL_TERMS,GLOBAL_PARENTS,GLOBAL_LABELS,GLOBAL_FIELD_AXES,GLOBAL_ASSET_FACTS,GLOBAL_ASSET_DIGESTS,GLOBAL_EXCLUSIVE,global_typed_facts,r15_scene_exclusions

# Canonical keys use the destination field family, not the discovery category.
# Keep separate concepts for hair length, hairstyle and hair color; overlapping
# qualities can coexist. Parent edges are directional.
_TERMS = {
 'hair': {'ponytail':('马尾','马尾辫'), 'high_ponytail':('高马尾','高束马尾','高束长马尾'), 'low_ponytail':('低马尾','低束马尾'),
          'long':('长发','长头发','长直发','长卷发','披肩长发'),'short':('短发','短头发','齐下巴短发','短直发'),
          'buzz':('寸头','短寸','贴头短寸'),'loose':('散发','披散头发','披肩散发'),'bun':('发髻','盘起发髻'),'round_bun':('丸子头',),'braid':('编发','辫子','三股编','三股辫')},
 'hair_color': {'blue':('蓝发','蓝色头发','蓝色发色'),'cobalt':('钴蓝发','钴蓝染发','钴蓝色头发'),'red':('红发','红色头发','红色发色'),'wine_red':('酒红发','深酒红染发','酒红色头发'),'brown':('棕发','棕色头发','棕色发色'),'chestnut':('栗色发','栗棕发','暖栗色发'),'ash_brown':('灰棕发','冷灰棕发'),'black':('黑发','黑色头发','黑色发色','墨黑发'),'silver':('银灰发','银灰色头发'),'silver_white':('银白发','银白色头发','银白发色')},
 'time_of_day': {'morning':('早晨',),'morning_period':('上午',),'early_morning':('清晨',),'dawn':('黎明',),'midday':('中午',),'solar_noon':('正午',),'afternoon':('午后','下午'),'dusk':('黄昏','傍晚'),'night':('夜晚','夜间'),'late_night':('深夜','午夜')},
 'weather': {'overcast':('阴天','阴云天气'),'rain':('下雨','降雨','正在下雨'),'rainy_weather':('雨天',),'snow':('下雪','降雪','正在下雪'),'after_rain':('雨后','刚停雨','刚下过雨'),'clear':('晴天','晴朗天气')},
 'atmosphere': {'fog':('雾','雾气','有雾'),'thin_mist':('薄雾','轻雾','低位薄雾'),'dry_haze':('干霭','轻干霭')},
 'eyelids': {'closed':CLOSED_EYELID_TERMS,'open':('睁眼','双眼睁开','自然睁眼','眼睛睁大','双眼睁大','睁开双眼','睁开眼睛'),'half_open':('半睁','半睁眼','微眯','松弛半睁'),'blinking':('眨眼','眨眼瞬间')},
 'gaze_expression': {'soft':('柔和眼神','眼神柔和','柔和停留'),'focused':('专注眼神','眼神专注','目光集中','稳定专注'),'relaxed':('放松眼神','目光放松','轻微出神'),'sharp':('锐利眼神','眼神锐利','眼神锐利有神','双眼锐利有神','锐利有神的眼神','目光凌厉')},
 'gaze': {'camera':('看镜头','看向镜头','看相机','看向相机','注视镜头','直视镜头','对视镜头','注视成像镜头','看向成像镜头'),'offscreen_left':('看向画外左侧','望向画外左侧'),'offscreen_right':('看向画外右侧','望向画外右侧')},
}
_PARENTS = {
 ('hair','high_ponytail'):('ponytail',),('hair','low_ponytail'):('ponytail',),('hair','buzz'):('short',),('hair','round_bun'):('bun',),
 ('hair_color','cobalt'):('blue',),('hair_color','wine_red'):('red',),('hair_color','chestnut'):('brown',),('hair_color','ash_brown'):('brown',),
 ('time_of_day','early_morning'):('morning',),('time_of_day','dawn'):('morning',),('weather','rain'):('rainy_weather',),('time_of_day','solar_noon'):('midday',),('time_of_day','late_night'):('night',),
 ('atmosphere','thin_mist'):('fog',),
}
# Target-directed gaze variants share one bounded vocabulary. Explicit
# offscreen and ordinary relative directions are not collapsed together.
for _gaze_key,_phrases in gaze_landing_terms().items():
    _TERMS["gaze"][_gaze_key] = tuple(dict.fromkeys((*_TERMS["gaze"].get(_gaze_key,()),*_phrases)))
_TERMS.update(attire=ATTIRE_TERMS,garment_material=MATERIAL_TERMS)
_TERMS.update(APPEARANCE_TERMS)
_TERMS.update(MOUTH_TERMS)
_TERMS.update(PERFORMANCE_TERMS)
_TERMS.update(BODY_TERMS)
for _axis,_terms in PRECISION_TERMS.items():
    _TERMS[_axis]={**_TERMS.get(_axis,{}),**_terms}
_TERMS.update(GLOBAL_TERMS)
_PARENTS.update(GLOBAL_PARENTS)
_PARENTS.update(MOUTH_PARENTS)
_PARENTS.update(PERFORMANCE_PARENTS)
_PARENTS.update(BODY_PARENTS)
_PARENTS.update(APPEARANCE_PARENTS)
_PARENTS.update(ATTIRE_PARENTS)
_PARENTS.update(PRECISION_PARENTS)
_GLOBAL = {'time_of_day','weather','atmosphere','style',*GLOBAL_FIELD_AXES}
_FIELD_AXIS = {'hair_style':'hair','hair':'hair','hair_color':'hair_color','eyelids':'eyelids','gaze':'gaze','time_of_day':'time_of_day','weather':'weather','atmosphere':'atmosphere'}
_FIELD_AXIS.update(clothing="attire",ornament="attire",clothing_detail="attire",garment_material="garment_material")
_FIELD_AXIS.update({k:k for k in APPEARANCE_REVIEW_AXES})
_FIELD_AXIS["hair_topology"]="hair"
_FIELD_AXIS.update(mouth_expression="mouth_expression", expression="expression",gaze_expression="gaze_expression")
_FIELD_AXIS.update({k:k for k in PERFORMANCE_TERMS})
_FIELD_AXIS.update({k:"body" for k in BODY_FIELDS})
_FIELD_AXIS.update(PRECISION_AXES)
_FIELD_AXIS.update(GLOBAL_FIELD_AXES)

def _field_attr(path):
    return path if path in _GLOBAL else path.rsplit(".",1)[-1]
_LABELS = {'发型':'hair','头发':'hair','发色':'hair_color','时段':'time_of_day','天气':'weather','空气':'atmosphere','雾气':'atmosphere','眼睑':'eyelids','视线':'gaze','目光':'gaze','服装':'attire','配饰':'attire','服装材质':'garment_material','服装面料':'garment_material','衣料':'garment_material','脸型':'face_shape','眼型':'eye_shape','眉形':'brow_shape','鼻型':'nose_shape','唇形':'lip_shape','虹膜颜色':'iris_color','肤色':'skin_tone','肤质':'skin_finish','皮肤质感':'skin_finish','身体比例':'body_proportion','体型':'body_proportion','身材':'body_proportion','嘴部状态':'mouth_expression','口部状态':'mouth_expression','笑容':'mouth_expression','神情':'expression','表情':'expression','眼神':'gaze_expression','生理':'physiology','生理状态':'physiology','眉态':'brow_expression','动态眉':'brow_expression','面颊':'cheek_expression','下颌':'jaw_expression'}

_LABELS.update({k:'body' for k in ('动作','姿势','姿态','身体重心','手势','脚步','头颈','头部朝向')})
_LABELS.update(PRECISION_LABELS)
_LABELS.update(GLOBAL_LABELS)
_NEG = ('不要佩戴','不佩戴','禁止佩戴','不要戴','不戴','不要穿','禁止穿','不穿','不采用','不使用','不要','禁止','不得','不许','避免','排除','勿','别','不')
_NEG_LABEL = ('排除项','排除','负面提示')
_OWNER = re.compile(r'^(?:(?:一位|一个|一名)?(?:女生|女性|女子|男生|男性|男子|人物|主体))(?:正在)?')
_ALIAS = {phrase:(axis,key) for axis,terms in _TERMS.items() for key,phrases in terms.items() for phrase in phrases}
assert len(_ALIAS)==sum(len(v) for terms in _TERMS.values() for v in terms.values())

# Reviewed by actual rendered value. None/empty means the asset is a local
# detail or conditional composition, and does not establish a whole-actor fact.
# Cross-reference IDs bind only the exact registered content, not its title.
_ASSET_FACTS = {
 'hair-detail-temple-fine-strands':(), 'hair-detail-root-whorl':(), 'mature-hair-distinct-strands':(),
 'hair-style-long-center-straight':(('hair','long'),('hair','loose')),
 'hair-style-low-braided-knot':(('hair','bun'),('hair','braid')),
 'hair-style-soft-high-ponytail':(('hair','long'),('hair','high_ponytail')),
 'hair-style-long-loose-waves':(('hair','long'),('hair','loose')),
 'hair-style-collarbone-curved':(), 'hair-style-curtain-fringe':(('hair','long'),),
 'hair-style-short-textured':(('hair','short'),),'hair-style-chin-blunt':(('hair','short'),),
 'hair-style-shoulder-tight-curls':(), 'hair-style-shaved-close':(('hair','buzz'),),
 'hair-style-coily-low-puff':(), 'mature-hair-dense-loose-flow':(('hair','long'),('hair','loose')),
 'hair-color-warm-chestnut':(('hair_color','chestnut'),),'hair-color-natural-ink':(('hair_color','black'),),
 'hair-color-ash-brown':(('hair_color','ash_brown'),),'hair-color-subtle-copper-strands':(('hair_color','brown'),),
 'hair-color-natural-silver':(('hair_color','silver'),),'hair-color-cobalt':(('hair_color','cobalt'),),
 'hair-color-wine-red':(('hair_color','wine_red'),),'hair-color-silver-white':(('hair_color','silver_white'),),
 'scene-time-early-morning':(('time_of_day','early_morning'),),'scene-time-midday':(('time_of_day','solar_noon'),),
 'scene-time-dusk-transition':(), 'scene-weather-clear-stable':(),
 'scene-weather-overcast':(('weather','overcast'),),'scene-weather-after-rain':(('weather','after_rain'),),
 'scene-air-clean-contrast':(), 'scene-air-dry-distance-haze':(('atmosphere','dry_haze'),),'scene-air-low-thin-mist':(('atmosphere','thin_mist'),),
 # These typed state/target values use their direct schema witness, not prose.
 'eyelid-motion-natural-open':(), 'eyelid-motion-attentive-lift':(), 'eyelid-motion-soft-half':(), 'eyelid-motion-light-squint':(),
 'eyelid-motion-gentle-closed':(), 'eyelid-motion-blink-falling':(), 'eyelid-motion-uneven-open':(), 'eyelid-motion-lower-subtle-lift':(),
 'gaze-camera':(), 'gaze-off-camera-left':(), 'gaze-screen-below-lens':(), 'gaze-reflected-object':(), 'gaze-track-named-prop':(),
 'gaze-look-partner':(), 'gaze-own-fingertip':(), 'natural-gaze-distant-scene':(), 'natural-gaze-camera-return':(),
 'natural-gaze-held-object':(), 'natural-gaze-near-object':(), 'natural-gaze-offscreen-pause':(),
}

_ASSET_FACTS.update({identity:tuple(('garment_material',x) for x in keys) for identity,keys in MATERIAL_ASSET_FACTS.items()})
_ASSET_FACTS.update(APPEARANCE_ASSET_FACTS)
_ASSET_FACTS.update(MOUTH_ASSET_FACTS)
_ASSET_FACTS.update(PERFORMANCE_FACTS)
_ASSET_FACTS.update({x:() for x in ("gaze-tone-warm","gaze-tone-assured","gaze-tone-curious","gaze-tone-relaxed","mature-gaze-sharp-alert")})
_ASSET_FACTS.update(BODY_ASSET_FACTS)
_ASSET_FACTS.update(PRECISION_ASSET_FACTS)
_ASSET_FACTS.update(GLOBAL_ASSET_FACTS)

# Frozen semantic witness content; future changed entries need re-review.
_REVIEWED_ASSET_DIGESTS = {
    "jaw-motion-drop": "5f6c90eaec63219fcdb23d98ef0d1aee13b82c25e0482e4409a19f0c571dea01",
    "cheek-motion-lift": "69aaf074f450ee00f942bb2d1f1d581465c5c46a253f62f0dd4057bf8079a37f",
    "brow-motion-tail-up": "e51a5323e9e5cbc8b3c939169d1229ff4464cd0fc5ce341af4f620da563423ba",
    "jaw-motion-brace": "ee414098e7a8b8fd671b69c57ec3500fbfa60047e803fca6059a512d47a65574",
    "jaw-motion-tuck": "16aeb048ff7134b4b1e5f6e91c4e9f0dfa7b2d3c4ebbc28d843399f900f0507e",
    "cheek-motion-puff": "11b0520ff222eb719f179c10da3c112da479a1f8afbd191a6a05e618fab4f77f",
    "brow-motion-even-raise": "2a84f2d939d343bfea589ee821ebd43df7d981d848758182240121e3ff6fb191",
    "brow-motion-inner-in": "1bfc94208720675580af6c547057c366e592c214280ffe541304e3f96bf9d8e4",
    "brow-motion-inner-up": "09a575bd5ce8f610e04120b0fec77eca521b919a8c106ca73a01589efe617369",
    "brow-motion-natural-rest": "9024e0d1fab5f47312664a2d2c3cebce8e8003c8fbed7b812292dc042293fd80",
    "cheek-motion-resting": "ba8fa6b7509150c2bd86cab4335c580dadea004e884af7b6090eaacf82cf1870",
    "phys-tremor-fingertip-edge": "34e17538cae5c8ca0a14116231915ad86b49906d482c9161645c00d6025f6232",
    "phys-pupil-wide": "52408a99b94993e93a17fc627c61fe77a661bcfa834b02bd3fb8e561faaa2374",
    "phys-redness-inner-corner": "3662f9bd57a53f237243a62e419423242f4d05b43d9296651c632b7824d6dc2f",
    "emotion-appreciative": "b90d3446687651b2aa46c4192babc0095f29ecec9d8df39848cd17829dd56bd5",
    "emotion-assured": "3f25aab41d6079ed904f14914aba0efc2cff8f9c6de80abeb70f5f74f43a7e5d",
    "emotion-backlight-squint": "c5306634053b4e62302c7fa04afeb765851d23cf06d2018c4c16a2b9f8cbf26d",
    "emotion-beat-anticipation-answer": "6c0283ec7bccd2e618d280bb1e3c1f1d22f155c065e9c0069339e5498fb88716",
    "emotion-beat-anticipation-first": "3f1828d0d7ff49643ee60f69cab6f0cdcedf2a99893b873077a19e912253f05a",
    "emotion-beat-sadness-contained": "1096b52987dd85878ce707fa7ab82978684fc4005b3f0123fb14129dee6b44d2",
    "emotion-beat-sadness-resolve": "a9e888b5f45de53a5c643860ed2c46fafe0d6ae3d2ad6cabcc9598f1ea21b227",
    "emotion-beat-smile-downcast": "a18080b775107353491dd69d5fc68f3deb49068d20964eb6ddc9b7351155f192",
    "emotion-beat-smile-subsiding": "42d0d797f3329004ba4d81f8b30f3dc509813fedc047b0fb33f4a66a3e7072e5",
    "emotion-beat-surprise-question": "58bc01277346c7be060eecf3d1db0415ac9388f4a2d1cd344a78caa80fce1325",
    "emotion-beat-surprise-understand": "4f3c59c4a8ae9909c05649657ed0a1f41a5c411807f0e7af5a343166356949c8",
    "emotion-bitter-smile": "9b3afcbaa209491f48566abd8ab0929955aa8a7289cd099bd544d862d2d4f2ea",
    "emotion-coax-playful-face": "ebe6bbd500453f2b7854447854d8b047df43cf3bd84118abbe0c41183aee9100",
    "emotion-coax-protest": "0d6fc508f8b1425fe7d04ac981b8973e7395de915ebb7f595e96bb13fc716a08",
    "emotion-coax-smile-under": "18e52c66b33fd7189fa9cf92d1d61e6ee18b7783ebfe0bb71ed2057483f4793a",
    "emotion-curious": "846f21b132dbba06ec6eb04fa1420e4aca0e602e003588587f7cc47dd75be414",
    "emotion-deliberate-poker": "3ace8c161bd1e72a6ef094dad118c83d650d1568d2e5c81a9377e22d643c1a68",
    "emotion-delighted": "3403d60ad9a1c6d4c17ed8a53eb63fd767bd3c84f0cb61892fb7184908b753b5",
    "emotion-evaluating-neutral": "4bfd9465131ef1a9ad8f8a1a5308b942622edcbae714eee6ba9228c215cc26d0",
    "emotion-focused-neutral": "23b2f13270ecb4058fea544de5a10f50b84313ca6c2ab05793a98a9e48eba3ef",
    "emotion-gentle": "bff0bdcc9c9127ff4fa8c836edfdc465d8b4fe1ec1f9721c2b41456de381617d",
    "emotion-guarded-sadness": "6f0416bfb438b662802aef9d204237b9dd3c62cb44d59f1512d70cec5a383f81",
    "emotion-held-disapproval": "4a93149718a3db7ca202613a46006421f30552e22d8533eea25d5b601fb17633",
    "emotion-hesitant-answers": "ba471b8919231330de0074a07cea26c6456497ef2192a39c71ef3ae9340761da",
    "emotion-hesitant-gaze-returns": "ea6b9f334f5cb049add6a2be91d08979a5dbbb5e6e3faa0e39b8c28a55f19d6a",
    "emotion-hesitant-jaw-softens": "8463af41648bd4e586e14030115c180b77163a2cdbf869b9ea5ffa6976bf3c52",
    "emotion-hesitant-restraint-remains": "9fcbabe6df99eeb2ff6a9f9d188dfbb3570b63368135196e2ad0c52f66db7aed",
    "emotion-laugh-fades": "305a24e8e4d33c3bd25a5352e7320bc39ce32d1b47a332f9c461287821735d5f",
    "emotion-listening-neutral": "5cfda23d5a4826477722b530d07439d2f3e50f18c9644654c2d24787059fd41d",
    "emotion-neutral-wait": "5bedae372aa79ef9991ea208868aa494ac4592b4dbf170d169d100a36217c374",
    "emotion-playful": "506b6834d69a73bbaea0e196d8ada9ef30c8990fc0402c70d2bd92f55901c274",
    "emotion-pleasant-surprise": "11789ea89684351ee64a732647faf012d334cd688b8087212303fa9080da7190",
    "emotion-relieved": "02a0f76d7a976c23a88d2d0c928eaf8115961c3f655550c0d6f713850ed7b2fc",
    "emotion-reserved-doubt": "cadeed20d209417f1287f327fd770430fd3916ad944bec0f77978cac1a7f2285",
    "emotion-reserved-warmth": "5f126b6156e8db43bcaa83ae1b29f135354a772ff1b64b46b0c8f4c1170340fd",
    "emotion-resting-neutral": "a18bafc5fcc0383110ce168ec7ac82f99be179258a0affbecb0d0ad0ba99c239",
    "emotion-satisfied": "fc74f1567d3bb13cc3ffbf9d0258702169df6adbefede0859a5acad9e16584e8",
    "emotion-shy-attention-recedes": "f06c625b5e1d5cb12028769d54c2745b89ed73c0c03ca65fd70a96bd3f1840c1",
    "emotion-shy-caught-off-guard": "3b04631e5cdcf069689a9fd40f3383f028bdb9b47ee8c4ebfa13f0b1666b3564",
    "emotion-shy-holds-lips": "f19847132d77dd89887c95c4550b00e5379fb21b958e49f559280d608429a864",
    "emotion-shy-one-cheek": "6ba2a7ce4a057ff3981218524088874f7dfb4f8910e7d712df955fbe8af37ae3",
    "emotion-social-bright-joy": "64b328fb0403c4d25cd9e21ce6b399075a4c0cb8d8e56f1dddeaefd25ba1444c",
    "emotion-social-caught-laughing": "b7efad4674da1e655645a4f1500951cbd2220be707c6c5efa4fcb4f3dddb47d1",
    "emotion-social-encouragement": "83cf0a3865547690f49b1a96e26b5f557c1e18ccdb9d2f075f1067a27317088d",
    "emotion-social-feigned-calm": "da2daf0f5f1814f924f6e66f9bf21e98f555c034275bbed0a19a3aac5de84376",
    "emotion-social-indifferent": "2c1f7c107a14ebebc55660453a36a3fb4d74776435825575585ae8ed30403bf1",
    "emotion-social-ingratiating": "7190df5dba30d91c6c7d144d9d9b0f7c2e8598e238a50b114638b439fc82710a",
    "emotion-social-playful-victory": "7c6579e74426aeab29aa996d12b47c22cc4eb8c5b6b54e9c9fae07896859e5e3",
    "emotion-social-polite-refusal": "1f2977b85b009f76c66f3962508823662807b15e1e1d71cf5910d42990dbd67a",
    "emotion-social-shy-praise": "4058daa95d5040d1d6766cb34fd9428bc86c4f3cb82336f61d0e676411771161",
    "emotion-social-teasing": "c3ddecaa55bb76744acb9642d59eb039a65c549e4817283d1b64937061c9ac84",
    "emotion-social-tough-soft": "7dcc552719ecc2354e8655a65305e2fd4e2b8567dd83f777c5998fe24ff58ea7",
    "emotion-social-understanding": "0c48a48ae83b34cfcce7eeb144f0a2f20e56ea3b262304d84b25e74a7e39a5f7",
    "emotion-suppressed-concern": "75371476ac838d5dbf7e29abba58c00be1dac64e8a1431e82dd05ee16089da88",
    "emotion-suppressed-laugh": "0fe295d0d9e5e6968429b93280cb6ecdf1008ba3422556a4575174c6cbf2fd30",
    "emotion-tearful-smile": "f85727dcaf44db06f785efb240df54bb16b966b29eb13ef0f020b00474d06119",
    "emotion-tension-uncoils": "1b182c04e8a4e430fbe0e5598a0e921d7d7c31407d07d928eff967d17c58ef40",
    "emotion-thought-drifts": "a819f68e33f72ff67702f17f6bfbfe7da45c4c3edd3cc1ecfdddd6e769dad639",
    "emotion-tsun-cool-soft-eyes": "e99654b5caedf96cdcc0b7345caf9bd0b2a792dad7c1059489d7475f5f4e34c1",
    "emotion-tsun-jaw-holds-smile": "1a9e75b7d3d9b5f5c407c02d1ce689ab266dea2f5e1c3066bab6833e5ada9ede",
    "emotion-tsun-proud-front": "49102bd94c835ecc50e3f5d465be574090890f14c6ebf6907fd9ce257b39a349",
    "emotion-tsun-smile-escapes": "cf6e35982eeec28d55ed4a56746b5673d27f92423cf22bea27332484f3f2403c",
    "emotion-unspoken": "49c9bf3b8b112cb3cb7f50d07796db51034bcdae51fdf2560420a36f4d77eff1",
    "jaw-motion-soft-rest": "03e1c33793c40ba3c72ae7411b2f3d6d321f474a15b8c12a9893a69effec734f",
    "phys-breath-even-rest": "ed15378b6a4365d3527273e77e3306531a4266ad947ef33975c3813e1f829972",
    "phys-breath-held-throat": "64bf997ea5ac7e2ee51546a103a3c5c5b160c11530bc21bbb7443fde1136e5f7",
    "phys-breath-quiet-inhale": "66d6b3e1fdfc9d263265f84cae8d6dd5815647af94db19ef9a45007bde9d70eb",
    "phys-breath-relief-exhale": "2d3601b28929284aa8838263c0eddd5c940098f24487423dca6a9c153c6bc8ed",
    "phys-breath-run-upper-chest": "cd915b69d23a6bea90ec7971dd93c39f740c1f6e6f303be4069c6d2b7f585b7b",
    "phys-flush-cheek-ear-spread": "1e5f899ba99cf69824fbf512ae9178f9f3d2e97fe7173b6e16f389f6c5bd8d11",
    "phys-flush-cold-nose": "a229eb9ba11fb85f9766122f89ac4d590ceb74cb62a59b93ba735152f1b5feea",
    "phys-flush-ear-tip": "93b799e6152cef37ee701a3797c415266d3c9b80f8e60e3ef09df9d42348ffb9",
    "phys-flush-effort-neck": "9cab4d1f87ba6e7fe67abe0cabbb252880760ce1ad927d3132ab652bfb1e9c18",
    "phys-flush-heat-cheeks": "3ed815016e4b4d21bb655e73d77a99b4d82713f87566eceadfae0dc4e7eddbbf",
    "phys-goosebumps-cold-upper-arm": "d94a95f3ca1e0575d437e4fdd2bc3cb0b797df3f65b8f2aa71488cffd78d354a",
    "phys-goosebumps-upper-back": "b7368f79da05860e425c83df37d0fe22340e10ae1381011f5724d8440fa965ce",
    "phys-goosebumps-wet-forearm": "ac1e8a1407a300934ec5011404a4232f598fe39bee95ee8778f07dd43c63b12d",
    "phys-goosebumps-wind-neck": "ff124975356b35bd32e27fa8daecfdebb73706b34c180e34379411077e53ae59",
    "phys-pallor-cool-knuckles": "11dc5351984f6dae8bf72de58f6698f6955deef4525d21aa633d91ffa2864359",
    "phys-pallor-jaw-fade": "a896528351496c2166c1e817a477daf82e274a2bbaf95e70f7e4839534eee846",
    "phys-pallor-lip-line": "687b4bd7cefb05038fe6dac9b67fca8562e97b49852aea167450e9a32be1cfca",
    "phys-pallor-nose-blanch": "2a3bc1384fe51abf021acccf3340c56900d1efa08e4eaad65c0915331162044a",
    "phys-pupil-bright-small": "38950f55745383989e64c45574ff638d5b3dcfadecf252b5b470ae1c233c6b69",
    "phys-pupil-mid-balanced": "c2934660af24ddce70d5b55f2e1040b99866075e53a6da74f435afc2d47caf16",
    "phys-redness-fatigue-lower-conjunctiva": "2b74e5e83263b01889fe5bfe237f85d4623b90851a81fb0f3ae3f685c9beaed0",
    "phys-redness-wind-outer-edge": "d1d980d2fd821ec023ff80dab67be27a652c961cfff0a2ab9718fa76791af75b",
    "phys-swallow-after-sip": "171527f6c8dd47dcbe69fe22da02bb585d3652b3979e92c108dfb7aacbce0882",
    "phys-swallow-throat-crest": "440b2897d40440ea319dd0c59f23f3872d8a368cd0c22ab6dccc19ca8b27acef",
    "phys-swallow-throat-release": "4bf78023dd31d5cf7fffe1debcad494ae49434071398a2b45f6fbc44375304b7",
    "phys-swallow-tight-jaw": "eb723ab8b18bb3f5cab2fadb1bd09e1464a87da9116cb1ab272cb7c2140fcf6f",
    "phys-sweat-clavicle-damp-hair": "b3da4ce2da63c7ae316f5e7b305f2e8eca07a63a66e2f79249c1f4ba30f61351",
    "phys-sweat-heat-hairline": "cc5fdbf240afaed5b4c24ed3fd3356cf25f95db33414d21c983189842996c46f",
    "phys-sweat-palm-film": "11c32973d690e5a4ea339d79f4f57aed61f5d390af1180e5a4e8d7e534dc41a6",
    "phys-sweat-run-temples": "de498ae38df0507a463689bf39bf2c4baf2cce1d9be7b0152f8acde781390561",
    "phys-sweat-upper-lip": "90447103a5e6eb0f1a434f15c87e6f00750eddb73d2b1f5ccfe8faf99004d977",
    "phys-tear-relief-inner-pool": "d236cd28c6ca8314bd1c0a76c7442bfa640ee2ac4821688dd99d37e17f3af3d9",
    "phys-tear-single-track": "e8ddebd9b94abf08226f831c982fc5cef9092b118d35f1dec9c62e1bd8e7ab45",
    "phys-tear-well-not-fall": "2662f7740936d9b8bcfa6772f86062cde790d9fc7d3c5aaf71e87676f01ec512",
    "phys-tear-wind-waterline": "af852684df03cb5f0dd1c49dd390fa37c613fda2fa858f19cc873bb1e06522fa",
    "phys-tremor-adrenaline-finger": "6b720245c4e9eabefe4bde8dfb2891161616f90670c7878f27e5bf634e37927b",
    "phys-tremor-cold-lower-lip": "c07f0baa56dd711db0e3c614afd3ea3cd4a6aff49e513e4f69199b50c28a390f",
    "phys-under-eye-dry-fine-line": "8c0596b44d00eb86e127c0167ff8759043a045933819f8d2b1cda7a82a292108",
    "phys-under-eye-fatigue-hollow": "10a4cacff8febddac0f0c984fcdc704af2a5dc3c5b1548b6c6bb641f3d1464ed",
    "phys-under-eye-sleep-fold": "aca03c87827bc3473fdd47cb5dc4b9167fc82ee77bd343eb33231b043325b740",
    "phys-under-eye-wake-puff": "551946deb5300febbb2830cb6d3093f30156d0aab052060d350ef75b2878b62e",

    "gaze-tone-assured": "4b2117885d92fd0e09c91947e3701764324d2126d2fef2635e5600d619176207",
    "gaze-tone-curious": "9e943615a9a617497fcf8dbac5545b750e974bdb53317879a820dc9f9da4af7a",
    "gaze-tone-relaxed": "a47ceba90c66353459e8994cfbbf0108d0f9da5194aaa7b33a215ae487fd439e",
    "gaze-tone-warm": "e282ea8077eee3952da4d27ee11c056244255819efb65804712b94d5e672ee09",
    "mature-gaze-sharp-alert": "ef8a936f0ab0478a4e00ad0af80006ac5380eb8c94ec81fde67da4377eea24a9",

    "adult-age-20-29": "92dbd93ae4819db78e6ae5c0041830ee9d7a70c9c11a5138ab952a29e40b068d",
    "adult-age-30-44": "6aa398fbb93a7ca78a8d74b72d2d50527ac5d494ce0cc8edbc93c6db73a8b49c",
    "adult-age-45-64": "d6125adf17a919e7b150e4f85cd15541c146ae7fe6881373e9ab32ce03e54530",
    "adult-age-65-80": "140447549374983ab8585277cf2f1ae029fa37f076bfd21461f8529521090b37",
    "body-broad-soft": "09d84b0b9858456f20187a874f9b7c2607c27564466fd906aa6833b624d1ada7",
    "body-muscular-defined": "77556d47e5ad80ae395602d175d5412e45d7b6bc29c5841be2d9b30bb4d128a0",
    "body-short-compact": "c689a137b070d3f36e24f1833cc533e92adf4fce13dc957d397f9b518c183d49",
    "body-tall-long-limbed": "be5ff28177b7375c2c8c6bd779d1bc76b062c87bdec3cef179e68910368fa811",
    "brow-shape-ascending": "d14105085e7f1a8a80ebb7d3c2b8d70cb714fab43efba88c55ceb742f62d0154",
    "brow-shape-defined-break": "90bd4d07a2909fe6658fff6589e9006f9ecb9435d4444ff4f49266edd2744d74",
    "brow-shape-descending-tail": "eb8b0e76489d668f7c7b6e97436f812251cbb885d13115519a5d7d82721d2806",
    "brow-shape-high-rounded": "fb285247f983d2a8945bdbe971e298a858409d3f44f3231c470ff2c739304615",
    "brow-shape-late-break": "d72e01ba10dd3f5b597698ec3ac4f08bda47928a7a3e3c1132dbdd1f4980748b",
    "brow-shape-low-arch": "4000685c929308166eb313cd89f4b7a75cad55b369ca5272f75857c561d6284a",
    "brow-shape-low-straight": "620e871f305e2c8d5c4a8e4519b9913c5fd289163b99fb86dd231c9418e28a56",
    "brow-shape-two-plane": "c9bb0800a96abbb958741a1247aa1467e24be01be316a1d6eab7a56ebd5b3eb4",
    "eye-shape-arched-top": "d0e4c2604c1114287d32e6aee8307c868c5b02a9ac5d9803adf1648f9a7948e0",
    "eye-shape-balanced-almond": "6c7b0cb0915ca4f211e12cbc9a71436121cc77e156322cf934de8c00abf322a1",
    "eye-shape-curved-lower": "1c1b7a36d38f6e8b72527cf7486debc517acb53ef312c80b00c825c4d1d83e69",
    "eye-shape-elongated-fine-fold": "450c1d0fecc7e914bfe081f4070677271463d936c5ec119890c1ad5643c5fa65",
    "eye-shape-inner-closed-edge": "e5757cbd47d9234e55f34d0e7850c05b3808b6d485b0f5e2828e25480b4e2ac8",
    "eye-shape-inner-wide": "f84be8eafc78b079aea4b2d8d15c19d970824af78390bb8a1f6e04622c3bfbc4",
    "eye-shape-outer-wide": "da25a84e6902c607a277f7e3ecfd8c512ae972e03acbfcb3b8cbbc104b3c886d",
    "eye-shape-rounded-oval": "cc28dd1d29e67ce2bdadf3a621b5c5e9336b11197ce6bfec5017c262110598d1",
    "eyelid-motion-attentive-lift": "c65c121edd8506bd1f9d18a36017457ae72ba3894284b4eee70ea5cb102a2903",
    "eyelid-motion-blink-falling": "ae6d2230c9e434836b3fe51276a92a1ddf7781715894ec32b83ddb505efdee51",
    "eyelid-motion-gentle-closed": "270c9b5a8594b09665d667d4f5f117a653eb4b0862329eb1f7dfba5bf115eba8",
    "eyelid-motion-light-squint": "1cb580030c267487c360d8bf32dc4d329b0316a02206e13a1b427bab4cef7351",
    "eyelid-motion-lower-subtle-lift": "378f30d8fdc324679a8e3d2d2128c8bdf7d73ad6f1291299b07f006eabd34112",
    "eyelid-motion-natural-open": "30326bc0c8729d3cf6128327dfd50685fc1a7be72771c8999d00d4868b0ed5ce",
    "eyelid-motion-soft-half": "7825f532ec9327420e2c9ce42092a55f68095df43eb14200d1127679e4904b80",
    "eyelid-motion-uneven-open": "dc7ddf3930c8728b5e991df4da7e9be498a9a13a3b0c6b77f4cdef88aa24061d",
    "face-broad-jaw": "4cfd635a7f326cbdd28fc3f789278813d8f2ddd9052d8aec46894fbc6e043415",
    "face-defined-cheeks": "17d960839c7e40fce0791ffa51e80aa89081c29325d324c1d4e42952c02b8c90",
    "face-low-cheek-rise": "0e543c1892871c8bd523e4908ba1f215e39b15c51f8b648da02cd7ece5cca515",
    "face-shallow-crease": "629427e33824fa2df1f7dd31b560857aac1bb45a6bde60bcf220cdbe3f39bb56",
    "face-shape-diamond": "7b7d54115938dac49e6b9e702cc18108de1e6eb193019f9fa6c951ccf20f8c1d",
    "face-shape-jaw-wide": "72731294065e9361f825d99717b0335c86f471de7242d83f1a35bff00d1c4de2",
    "face-shape-long-oval": "126e74c8d105f2751c542c75d88d3075b63735ae37f090c90c4511f001a7418a",
    "face-shape-long-rectangular": "f5e8362b8f9e45ba91e17656d345082630532852aebe59949ec69b69ae50b33a",
    "face-shape-oval": "2141d1b81d6c22cb624d8a9058a9052f8eaa957a05af4ba4e88985bb10199599",
    "face-shape-round": "7ae11124107fbe327dcdfb6e143c23bb4d946543a3a8c791ca5371e791f9881e",
    "face-shape-soft-square": "356d26bc916900076b5b351f674a72d516f2fd7ea6be7298f5dbcee872e9f432",
    "face-shape-top-wide-tapered": "5588fd276ad90604aa4399c2993021228a28547c3a7ff25a738fc96ee3d81be2",
    "face-short-round": "f3785f39255a9a508310939ffab6da4c179f4d2e296fff84323d39177095bd51",
    "face-soft-oval": "4076f4fb609c789fdb9a3d18eec048b6f95f8df6ca142ff922b4708f79cc1396",
    "face-straight-bridge": "933016017e1e88b753d43a70597331c6c1f84399da85fec2e46cf4756732843c",
    "finish-dry-matte": "5ad387572d602c1afac766a1e432a76de8ecbbe1e06cd0edadb90b9e9c472381",
    "finish-natural-creasing": "90ecc65fe818f7c5be1ed35ce1e5a6696d98b5d7e87df2abd17d98ebe9c215eb",
    "finish-satin-grain": "1430ebfe98fcf5e45883412fe651829d4512978414514aa8642eed8309be87fa",
    "finish-tiny-moisture": "437c41c658df9eab65fa16098707efabc3140dcb0d36dff83d3d7ab1844f87ec",
    "gaze-camera": "c81a19440e93afe539d4b7b4d114c8e389fc6adb2b97cdec6bf3f73846cefb3d",
    "gaze-look-partner": "fdac118634ad91d875a0e301f27820a0fb88ee05b0c663f2438ab37275fe32fe",
    "gaze-off-camera-left": "22095ec0fa6b873735742c38e836573ed9ddd911962792c0919fe633ade18ce3",
    "gaze-own-fingertip": "fa281d90c06bff9d90a8f2a8c9932d613421e62106bd8ace6b911d49dad7b76e",
    "gaze-reflected-object": "732efe440012adc1c38b9e4ec703c4dac517b71b7afc897477aba501c3143395",
    "gaze-screen-below-lens": "521e3a15532a6e803ba9345de498436ce059c602ef0d96c5a0265c8781e90a16",
    "gaze-track-named-prop": "2d91f11ea6241b8f984a1d03b78d3c34038838f8a692ab65ea47ba9e737db854",
    "hair-color-ash-brown": "e573246c125814e4ca39bc40bcbca43886565d3ef1a2d11d7a6cf84482e110cd",
    "hair-color-cobalt": "938feb2604922bbc4b05b2756904796f4508ea646d45d5c0b8f9f8bf54b25bb3",
    "hair-color-natural-ink": "4871ccaca3b55ca4eef20932fa212cf3aeac16fa2a8f4cae0648bcd8530cd57e",
    "hair-color-natural-silver": "c2b5b0e69c4de88820e52c5cb2e5edb564a916ba7792e464a54bca1cfff16f85",
    "hair-color-silver-white": "c7b80dd13b26e8c26456eaa3122b5be0e69231ca3c6e73fd8fca1cf2709db39a",
    "hair-color-subtle-copper-strands": "3f139d235534409974241c02732879b3f0652ab99133cd8243be740944cf2f77",
    "hair-color-warm-chestnut": "a05dc77a638d4d88d050495012e707c8caa3d5381487e1b5af55a0f86a2c268c",
    "hair-color-wine-red": "dbfa57cb706646b1a67378795e553205fda35844cd6768368a42f626d625098f",
    "hair-detail-root-whorl": "4bbc3500cda0e6db3d102cae676425a4e31941e08d09ebd240a29a671df7c221",
    "hair-detail-temple-fine-strands": "1f04e15cd8d3cbe814fac432f29a2dcd2adde81310df71c7fe465ab852c1d92c",
    "hair-style-chin-blunt": "1c6cfbeef2b30303c20f31457d8385ed48b7c9a3c907119ed2bd1190df37892a",
    "hair-style-coily-low-puff": "cad1a453341e692779b9bba24fa391e8bcc21d9e1f9d6a8bf78cfe9d8bbc60c7",
    "hair-style-collarbone-curved": "4456d67f54b52157e3b4e209f81dd482d3e112312b0377571b2a32cdd805206a",
    "hair-style-curtain-fringe": "719974ce85763b2eecd2c44375c834ec8e6b442a63caaa3791d44a8d4930dad5",
    "hair-style-long-center-straight": "fe30e4125e48dd39cb4d768b9dff75ede800a4ff41f4bff2cf9e26611752938b",
    "hair-style-long-loose-waves": "c9ebda437a667fa583db8502309f677af6c4f682ff1c641275b98f8e2d596d43",
    "hair-style-low-braided-knot": "055ee402ade11453eeb6f13ce14f1b11fd2fa44caa4542eb5514b55c2b95ea44",
    "hair-style-shaved-close": "9d626f13c7d601f91791e2cb83391fddb802026d91ee72636fc27409d959b88f",
    "hair-style-short-textured": "56e1c37557abb4a65647dd0c52d555d2ec43ae6afae973bdba7a5fdc8ed4ab7d",
    "hair-style-shoulder-tight-curls": "e492b8e5e59d4a77fe62faccef036300cb5600790052fa971fa2f170b5d818e6",
    "hair-style-soft-high-ponytail": "be1e3400e93de1def2ce9830a53d43d7afe25a46b90be6a041d181f1d8d18377",
    "iris-amber-brown": "a7323dad96331fd01a7bece7f106a3e5b7ee8693c793dca717bad79ba411fb7b",
    "iris-deep-brown": "a0fe37ef612075a88d3e30b0293bb42ee2cb87dc855d2ae13d9530533a61c61f",
    "iris-slate-blue": "b8c34f396eeb73b8169321354aa2a354d1cdd727028ff35da82ea5bd0706d5d5",
    "iris-smoky-green": "0b4ec13c7ec7078a36940c0058f4ad34f5e99a6e5c3ed3c03fafbb7e9ae57b8a",
    "lip-shape-centered-peaks": "1cc5293f174a72a416e9bb30ec3cdcd663837a4d09cb95e5b374c87056690d86",
    "lip-shape-clear-cupid": "61d5daca4ff09bd04aa1e303e68c4cfe10cf9f3e146be51ae0bd560a472b6813",
    "lip-shape-full-soft-arc": "214e8f2583a0cd834d520884d34cb4f35293dc74c5f087e7e71852997f863426",
    "lip-shape-high-peaks": "7132c61c60d35a67e4c6522fc8e359c731f3367d3178e6a135a471bd79e492b2",
    "lip-shape-minor-asymmetry": "92449ca1b713a78529eaa33b43db9165d2ab42d8fae644d38ae96e310e81a9df",
    "lip-shape-soft-even": "0fdf46fe77f2dee74408b2f55707e065b55642b9cb23d448df986117ed1d48f2",
    "lip-shape-thin-even": "48c6e8cfd3ff69b93918c15e56e33eb2dea2458789c2956421e695a9944ac3c3",
    "lip-shape-wide-spaced-peaks": "92c09677106ecd0d9d98884a143f0c8dda845f67907bd7345a20336bcf1b4342",
    "marks-one-cheek-dimple": "a1be5b11f2add1574fbbcd504eeb370a644322ce628d635d93d75a0adf029da3",
    "mature-hair-dense-loose-flow": "9d9abe8674a5d626d7a5ac856d6c875249024d7d0d8b0022570706245eb6c44e",
    "mature-hair-distinct-strands": "4e314798d361199e137f3207443945b400e7e4997d0a0e4db719cb3db6669a27",
    "mature-skin-pale-natural": "3f45ea8eef22508bdbac3db8d728126b4796e9c1dcab275098e8e635349ed246",
    "mature-skin-real-microtexture": "d56240ea9b71d9ad84a59ef8dee32f322ec8e82ea6aefd8c9dc9cbff9983c999",
    "mouth-motion-corner-down": "7fd27c9c922ef1052ca0de0dcd607f3c49b5c480958d4049c06d99324c43d94f",
    "mouth-motion-level-closed": "383c03f9b30ca00682bbe7a8e4fd34f0fb5ecb16832064ee01dd7b760f54c1d1",
    "mouth-motion-one-corner-flat": "48a438751592da8f83b0abcc9294bf396a44ce2dfc05571660f18a933269cd9f",
    "mouth-motion-part-small": "02047ef79069dce944d6158250443d3338cdcee6d48bdfb656688f28eae61a78",
    "mouth-motion-part-soft-oval": "94106c1b8c0ca8c269da895f8af1ba62185da378cb819d8971474f379c0e7079",
    "mouth-motion-press-light": "96185ed64f4235af5d9f0929ce04a360fd706aca452147dd788a26a80a14d780",
    "mouth-motion-smile-emerging": "4e974fde186bd55249fcc46349370e208c66c8d6b9a1c017206d6d42f0dc7b3a",
    "mouth-motion-smile-fading": "36b057fa39818d35c6669c195a52e6458944ae4086efe9718856f5fe521e7f21",
    "mouth-motion-subtle-closed-smile": "96617b8ed9de49cd54571f6c5714f85182d521fbe21435e3fb05983a3ff5e6ae",
    "mouth-motion-teeth-broad": "1b71def7f30e0e971aae662e5e9819a1fc42258b3d6761bee8ec1dfea0c67350",
    "mouth-motion-teeth-tiny": "b730d060a109075616d0fdcba550c766dd8efdf35e2215ab79cec0ea7d48e9ca",
    "natural-gaze-camera-return": "03625b32c6123861c26392c1f353dd9393702e4a891fb18462a7356bd7868d55",
    "natural-gaze-distant-scene": "3f4e8727138849713634af768633d0acaf6a70c1e528c121b1e3246f16a0802c",
    "natural-gaze-held-object": "38cdc66ad089e1d3130a7bdc3850c585436e01dc400d76bfba4206e148ae8efc",
    "natural-gaze-near-object": "4aa14a2271368aab34b0ee2f32f660f559e16ab7a089e670192d7a830bad1d6f",
    "natural-gaze-offscreen-pause": "558592254da6f71b79c14903677371d456229ae5ed1f797cce6b543d76ca6139",
    "nose-shape-broad-blunt": "d4e22c638bfc33cb2adb3f8d43e6a4f0a83778f898f3914af9ef9a293422b386",
    "nose-shape-defined-narrow": "6772c28fcf0716d8d7bf1d9db0a811e891865b78cfaefcdc596cf82f889f5f6b",
    "nose-shape-long-horizontal": "f452e365dc9e38ad2116038edd1714f8d58fd28086d4d0367a5aa848c02d8ba2",
    "nose-shape-low-bridge-rounded": "34590ac54b08fb409ef2ec4533c2a084c90656b68d05fcecdc85e3eb2ad7408e",
    "nose-shape-short-tapered": "1f71136241aae54ee98f48bfef5028f59dc78e4dcb32cbb52fe25a1e37bcb8b3",
    "nose-shape-soft-concave": "463d16f7adb4601a2782258b3e66183f3c88337efe0aacc29aee4586f614c6e7",
    "nose-shape-soft-convex": "f3f06b1eafb77165a39ffb41f43d3b47b7babe9f5a584d8baa52d81b1677517b",
    "nose-shape-straight-rounded": "9e26e0cf752b923b4637bfdfde69bd809b383fd87bec44d20d610f2ffe1a6f6e",
    "pw-material-bias-crepe": "7f4da11cb74ed24df58ab784e000c2537912df52087132e419670ddc8d57c279",
    "pw-material-brushed-wool": "cbebea0f91f5bbd300dbc2cd5cee278d44001c91edd9e5719f32496833939d05",
    "pw-material-coated-imitation-leather": "9ed09023601fb46ebb38c471a1c0fec3046e2f43df5770bacfbbe2ca414da035",
    "pw-material-cotton-poplin": "01d16600415b7fba95dc6132ce21e15b21447274e7f43733fc7bc8917cc6b2cb",
    "pw-material-cupro-lining": "b1fe44f16960c639591ec6490747abe168b124bd329a5754cde430bf616a5b48",
    "pw-material-directional-velvet": "b0ad202010483f0094e17a68e63d5f39a9e9b97d8728a69e4f0cbf30054c9904",
    "pw-material-doupion-slub-glint": "3301b568338257b5715636d109aa8cbb3e2b4c6992fcc9dec8dd7ed50cd47bb8",
    "pw-material-fine-grain-leather": "aeee1d78edd00eb73981e31e2a33fec352d797ce6c8f05e214aa4b879dc19d40",
    "pw-material-frosted-flex-film": "78c76b098f3e7e76754ba69d2ede78c723da555febd13e1cc1a5e6d9d02e0878",
    "pw-material-jacquard-brocade-body": "13112e46e427cff3060315795f1848d5a2ce42238db14880cbc28cd0f697ebf4",
    "pw-material-lace-on-mesh": "797a8a33f59c50b1d25e817263507804c1186d81e040391e1567e5d797db8e02",
    "pw-material-laminated-shell": "2f29a2b765c448f89021ad0aa941de228f0bb50c98d17329013b8f6a1823e8de",
    "pw-material-linen-slub": "f4944cd04b448113d44d18f01a829d66b14f4c3df8e271cb60628525f619222f",
    "pw-material-lyocell-twill": "63ac932a73be94dce13aa18ff3be89632e548eb62648d33aa8fd7d24d3849bb1",
    "pw-material-metallic-yarn-textile": "ba0a219f6824e242e39ee74ca42404006d17d353573c232792ea321744743cdd",
    "pw-material-organza-shell": "3790c0c026e7b5ab8759aa6827bbc073475a8e8964dbd0078ef9d126c3833f87",
    "pw-material-pearlescent-coated-cloth": "7d995067db1dacc243504ce4307201afe010b342781e0c05425944e6bc473a30",
    "pw-material-polyester-filament": "f1d0669ce3266adc0c7ee2e3ef375ca12cfcd4579f799f9e725be61c6704e521",
    "pw-material-quilted-loft": "26d77900dc20c5895cff90faa8affcbd3988c5342f6d2e4a43d9a3f7f3bbc3c1",
    "pw-material-rib-knit-recovery": "6c07792fd7543e4e6226570c42190424db7bc8c39d6bec8bb854c1aaa84f44d1",
    "pw-material-ripstop-matte": "343669f1ccd882a0831f6ea806ed16141dc00523c19e18489cf98f1a42b18e76",
    "pw-material-silk-satin": "c40dfff4b636bffcff81be6ff4da00fa2061225fbd430843d7064f1acf5aec64",
    "pw-material-spacer-knit": "966a2b7111ba6278a248bf2c5b3b5362e2e20580923114a220dc054539774da3",
    "pw-material-traditional-open-luo": "e392cdca1dfc30f550a477a66ddf56fafaaf0e87927d272dcdbb5c83043449c0",
    "pw-material-translucent-resin-trim": "85c773d0d40c52928a2d9e01daa1d1985a347a7711c4984404cf1113e62a5258",
    "pw-material-worsted-herringbone": "2f2267a8d406cf10a3306d66d39b8bbe5cdcbc6b602cb214412fd4cddd277fc5",
    "scene-air-clean-contrast": "091827b750bc4281e305a01481e3eec53960afe91fa8bb3a62ee940ef6a92241",
    "scene-air-dry-distance-haze": "4a75bd4d8b91b98678951f5427d17577d4a3fc1b9b28650e0f1bada654dc40af",
    "scene-air-low-thin-mist": "4bf5645b35e85f48d79e124a7842e1487828a769fd81ad866059b1a9bb133c07",
    "scene-time-dusk-transition": "b5ac54203c81c1cb7fd7a078360e286895b12f932f0a77f471ed4bf0a43dd109",
    "scene-time-early-morning": "c07133e4bb35c6d585c53a5eca45b79cb21973a7862ebced55e42bc3e57769e8",
    "scene-time-midday": "ee85066bc152786bef4415b56cd77cc30ea375792811a6494d620738003e7a04",
    "scene-weather-after-rain": "9676a5ea2274dc7af9cd1ce96d30df8d2a4376340992222b15ec44feab3a9122",
    "scene-weather-clear-stable": "98ab952bac37b1b8223f600a3f90cca9c89801b30c7fdd2e0d63d0d2faeb454b",
    "scene-weather-overcast": "d92837d4ad312e68a72f75989ef618474d4584a1bef8571fd637a3177d41c12b",
    "static-body-proportion-1": "8e0b2030d22e6dd83e8a3495d4082419c1a5983f5803ce2a04b8150d984b051a",
    "static-body-proportion-2": "78439256ede5cb23d33c0c6f2c3034fedc76048af086dc768a271aec841ea207",
    "static-body-proportion-3": "ff81669c50566fccbf6b194d1922d23342968781553ecca9ff1301ec8ed346f7",
    "static-body-proportion-4": "285d340df5a4ac2aa3db03e2f6673b35c4594d189b8ba2d81db37535a9078d3b",
    "static-brow-detail-1": "82fd2f51a867beff40a0fc84abb2c94bfcfe513960116b03123c189f105828cd",
    "static-brow-detail-2": "d62d7c61a9087231610e646024dbfd8feff037a66b8edc425416ade1608069e7",
    "static-brow-detail-3": "7a3f01d4feb24bbc6efbcfda2bebd302ce5a58c22d26372b61e94822f97b62bb",
    "static-brow-detail-4": "01a2ad51101335546eb0e702c6b5fe06686d7bf74ce659ea1ff9461da0af6d76",
    "static-ear-structure-1": "3750b79a982bebe3d8da1d845482e2d5b5cd60145b909d584c9db9a8a0467a5c",
    "static-ear-structure-2": "6df9f72081784e3377f37527cf7c1b0b30312a683071418a6ef6f1284dfbc98a",
    "static-ear-structure-3": "231667a1927df9749c60a9d9b679c874564eb343836fa3dac7f62b4d343d3657",
    "static-ear-structure-4": "7d60867d1429b875ec2414e252a831ce12de1931c8fb77153eb8ec38831395bb",
    "static-facial-placement-1": "0035e7012a07b243b1c559cef00026f79cc7028cb204a5f87cb5089fcde1b285",
    "static-facial-placement-2": "dcca353dd884480261f14a106502e1a36fa4ec5500e81d83311ac59f10533d15",
    "static-facial-placement-3": "f9dab3bee2e5e3dd9560b22eef11166ff7b5a44214cd5f644d08f04d4e2cdaaf",
    "static-facial-placement-4": "93eaf5645f7c517da1d818ee51aff15b0bf153597c7bbcb16890a0889dba4b7d",
    "static-hair-topology-1": "40a447aa62b8d06f20f5fe59115413d8b81bed9560c9bf0c3e9c45f3d9626eec",
    "static-hair-topology-2": "a1552bb75c009a79a30298ea11ff67ee068f799563c8a3ab58c5767b852f2af0",
    "static-hair-topology-3": "a66a95cb3e10fcc3bb98c7b8ee82f8b0d746fc448313eb7ce1e5df7ba2846cfd",
    "static-hair-topology-4": "aa57d9250d21b4e0d054bdc31e6d986949e8b3f4d1e80ad1ce93608a080a99f0",
    "static-lip-detail-1": "66c9aceba5311264d08b562f285c0f883c55b37bd9150efdebeac37c8d26126c",
    "static-lip-detail-2": "8de751ccdaad688c5ae514a5ae1f54d4e4f50aefc19838028fe7bc74c6ae5c2c",
    "static-lip-detail-3": "25f5c276228fdfef9a4eaea47c9246c8d089b2c70c4f48d00cf90e5a79c71aba",
    "static-lip-detail-4": "1bf1e61f53d261e2f74535fdc3f0bab8ecc9d59c158ced7234742ad8fc6e812f",
    "static-natural-asymmetry-1": "34cd4998bb24eb2e147377fd08c30935971c849e193a416e6d6571640953501d",
    "static-natural-asymmetry-2": "75501a2ab7fa8038f2370f848266b4dd8230b078c5f6900ae21c5bf0b61f2275",
    "static-natural-asymmetry-3": "4e6bb2a3453f03f6fd7046ef6cd053ea71cb77f751f74e5be80c89e1f9eeba26",
    "static-natural-asymmetry-4": "571ccd2fd3cb04d5eecb832d89ea32bbd6052ab9f4dd463a18b1881139be8332",
    "static-nose-detail-1": "6ff50c3de194c5e21bf25323af8cc18953b7ce2ee16f28886ffce13ed3726142",
    "static-nose-detail-2": "efd37c8402623c12b5f21c0b3285c77fe9aed775fff9614edb6e6726ab92bfa4",
    "static-nose-detail-3": "beddd753c245e32620eec43042c7dbd4e850084bea14dc600422752f06fbeea2",
    "static-nose-detail-4": "429478d57845e97dff9ef6728f4edb85e55d54a49d617e377fed04701a867092",
    "static-skin-region-1": "bbb220395d9db634e445ddd62cb57dce4af3f60a4677d350e8efcfb49fbfcd0b",
    "static-skin-region-2": "447817b468f0794d7133f0c2a6070dcbdecea1e2301b48a854d4298379140f06",
    "static-skin-region-3": "6e9652543160f39eacef3d8d288217196fa7b6f011aa53f49adba8c3848c533d",
    "static-skin-region-4": "9c9649900b7e6f8e6698b2ff990c8932cd3484a9bf8581a81b57a1ffbd5add2c",
    "tone-deep-neutral": "96f8c520fe66d715450add059e1045c7a3655d6c7f03fda0f55a5b4233df3896",
    "tone-light-neutral": "f361e2cb3fc7c72f33d46d72eaa650a4343ce093a209f7276b8b30c8aa6d6d3d",
    "tone-light-warm": "d94c89658369d95f1397b7c14f4ebc4966ad6ca0e4cacb2a3a8c73d83ab83c8f",
    "tone-medium-golden": "84ae6d1fadf7b036ca1cfb267a532b5c713afd95179ba737c50730b28329714b",
    "tone-medium-olive": "f5cd4dd2805a8de2ff502f72a3cd7dcd43d6906a08bc4edb4146ce9d716d9f77"
}
_REVIEWED_ASSET_DIGESTS.update(GLOBAL_ASSET_DIGESTS)


_REVIEWED_ASSET_DIGESTS.update(BODY_REVIEWED_DIGESTS)
_REVIEWED_ASSET_DIGESTS.update(PRECISION_ASSET_DIGESTS)

@dataclass(frozen=True)
class Proposition:
    axis: str
    key: str
    owner: str
    positive: bool
    path: str
    witness: str


def _words(text):
    if isinstance(text,str):
        for start,word,question in scoped_clauses(text):
            if not question and word==text[start:start+len(word)]:
                yield word.strip()


def _literal(word, axis=None, negative=False):
    text=word
    if '：' in text or ':' in text:
        label,body=re.split(r'[：:]',text,maxsplit=1)
        if label in _NEG_LABEL:negative=True
        elif label in _LABELS:
            if axis is not None and axis!=_LABELS[label]: return None
            axis=_LABELS[label]
        else:return None
        text=body.strip()
    if axis is None:text=_OWNER.sub('',text)
    text=re.sub(r'^同时(?:还)?','',text)
    explicit_axis=axis is not None
    if axis in (None,"gaze"):
        from .gaze_semantics import literal_gaze_fact, vocabulary_gaze_key
        if gaze := literal_gaze_fact(text):
            return ("gaze", vocabulary_gaze_key(gaze[0]), gaze[1] and not negative)
    if not negative and axis in (None,"expression","mouth_expression"):
        from .mouth_vocabulary import MOUTH_OPEN_ACTIVITY
        if re.fullmatch(MOUTH_OPEN_ACTIVITY,text):
            return ("mouth_expression","open_any",True)
    if text != "不露齿闭唇笑":
        for prefix in _NEG:
            if text.startswith(prefix):negative=True;text=text[len(prefix):];break
    if negative and text.startswith("任何"):text=text[2:]
    # A bounded constructive verb can precede a hairstyle, but not a noun
    # describing the background or another unowned object.
    garment_verb=False
    if text not in _ALIAS:
        text=re.sub(r'^(?:头发)?(?:扎成|梳成)','',text)
        if axis in (None,'attire'):
            text,n=re.subn(r'^(?:(?:耳朵|耳部)(?:佩戴|戴着|戴)|身穿|穿着|穿|佩戴|戴着|戴)','',text,count=1);garment_verb=bool(n)
            if garment_verb and (accessory:=re.fullmatch(r'(?:金色|银色|红色|黑色|白色)?(耳环|耳饰|耳夹|项链|胸针)',text)):
                text=accessory[1]
    fact=_ALIAS.get(text)
    if axis in (None,'palette') and re.fullmatch(r'(?:画面|整体)?保留(?:鲜艳)?(?:红|橙|黄|绿|青|蓝|紫|粉)色',text):
        fact=('palette','chroma')
    if axis=='garment_color' and not fact and (color:=literal_palette_color(text)):fact=('garment_color',color)
    if fact and (axis is None or axis==fact[0] or (axis=='attire' and fact[0]=='garment_color')):
        if fact[0] in ('attire','garment_material') and not (negative or explicit_axis or garment_verb):return None
        return(*fact,not negative)
    return None


# Descriptions nested in a typed subject field already have a candidate
# owner. Reuse the exact domain vocabulary, but do not let an unknown
# clause, represented actor, quotation or modal scope transfer that owner
# to another predicate. A recognized neutral ocular quality is independent
# of target/direction; it must not erase the adjacent target fact.
_DESCRIPTION_AXES = ("gaze", "gaze_expression", "eyelids", "mouth_expression",
                     "brow_expression", "cheek_expression", "jaw_expression", "physiology")


def bound_description_facts(text):
    """Exact local propositions with original witnesses, or no owner proof."""
    if not isinstance(text, str) or not text or len(text) > 12000:
        return ()
    from .gaze_semantics import vocabulary_gaze_key
    from .literal_polarity import literal_polarities

    def polarity_atoms(value):
        # Keep the exact polarity grammar authoritative for e.g. 绝不微笑
        # and complete negative gaze conjunctions. Map its smile fact to
        # the existing mouth proposition rather than a second alias table.
        result = []
        for axis,key,affirmed,witness in literal_polarities(value):
            if axis == "gaze":
                result.append((axis,vocabulary_gaze_key(key),affirmed,witness))
            elif axis == "expression" and (fact := _literal(key,"mouth_expression")):
                result.append((fact[0],fact[1],affirmed,witness))
            else:
                return ()
        return tuple(result)

    if exact := polarity_atoms(text):
        return exact
    result = []
    for start, raw, uncertain in scoped_clauses(text):
        if uncertain or raw != text[start:start+len(raw)]:
            return ()
        word = raw.strip()
        if not word:
            continue
        if exact := polarity_atoms(word):
            result.extend(exact)
            continue
        fact = next((f for axis in _DESCRIPTION_AXES if (f := _literal(word, axis))), None)
        if fact is None:
            # The three ocular nominal heads refer to the same local quality
            # when a complete existing quality adjective follows. "自然" is
            # a neutral local manner, not a target or canonical state.
            nominal = re.fullmatch(r"(?:目光|视线|眼神)(.+)", word)
            if nominal:
                fact = _literal("眼神"+nominal[1], "gaze_expression")
                if fact is None and nominal[1] == "自然":
                    continue
        if fact is None:
            return ()
        result.append((*fact, word))
    return tuple(result)


def gaze_description_conflict(target, description):
    """Identify a proved contradictory endpoint, not a guessed target alias."""
    from .gaze_semantics import canonical_gaze_target, vocabulary_gaze_key, known_gaze_target, concrete_gaze_target
    if not isinstance(target, str):
        return None
    key = vocabulary_gaze_key(canonical_gaze_target(target))
    if key not in _TERMS["gaze"] and not known_gaze_target(canonical_gaze_target(target)):
        return None
    # A directional qualifier can coexist with a concrete endpoint; only
    # opposite signed directions, explicit offscreen vs camera, and direct
    # camera vs a different specific visual surface establish incompatibility.
    left, right = {"left", "offscreen_left"}, {"right", "offscreen_right"}
    up, down = {"上方", "offscreen_up"}, {"下方", "offscreen_down"}
    non_camera = left | right | up | down
    for axis, described, affirmative, witness in bound_description_facts(description):
        if axis != "gaze":
            continue
        if not affirmative and key == described:
            return witness
        if affirmative and (any((key in a and described in b) or (key in b and described in a)
                               for a,b in ((left,right),(up,down),({"camera"},non_camera)))
                            or key=="camera" and concrete_gaze_target(described)
                            or described=="camera" and concrete_gaze_target(key)):
            return witness
    return None


# Decompose an affirmative, bounded wearing predicate, not an arbitrary text
# fragment. Never widen the scope of a qualified negative (e.g. no black
# shirt does NOT mean no shirts, and no knitted top does NOT mean no knit).
_GARMENTS={'衬衫','上衣','裙子','褶裙','层接裙','斜裁交叠裙','裤裙','马面裙','连衣裙','半身裙','长裤','短裤','裤子','外套','夹克','卫衣','T恤','背心','西装','羽绒服','帽子'}
_GARMENT_FORMS={alias:key for key,aliases in ATTIRE_TERMS.items() if key in _GARMENTS for alias in aliases}
_MATERIAL_FORMS={alias:key for key,aliases in MATERIAL_TERMS.items() for alias in aliases}
_COLOR=re.compile(r'(?:白|黑|蓝|红|绿|黄|灰|棕|紫|粉|米白|深蓝|浅蓝|藏青|酒红)(?:色)?')


def _compound_facts(word,axis=None):
    text=word
    if '：' in text or ':' in text:
        label,text=re.split(r'[：:]',text,maxsplit=1)
        if label!='服装' or axis not in (None,'attire'):return ()
        axis='attire';text=text.strip()
    if axis not in (None,'attire'):return ()
    if axis is None:text=_OWNER.sub('',text)
    text=re.sub(r'^同时(?:还)?','',text)
    if any(text.startswith(prefix) for prefix in _NEG):return ()
    text,n=re.subn(r'^(?:身穿|穿着|穿)','',text,count=1)
    if not n and axis!='attire':return ()
    text=re.sub(r'^(?:一件|一条|一顶)','',text,count=1)
    for form,key in sorted(_GARMENT_FORMS.items(),key=lambda e:len(e[0]),reverse=True):
        if not text.endswith(form):continue
        qualifier=text[:-len(form)]
        if not qualifier:continue
        if _COLOR.fullmatch(qualifier):
            color=qualified_garment_color(qualifier)
            return (('attire',key,True),('garment_color',color,True)) if color else (('attire',key,True),)
        if material:=_MATERIAL_FORMS.get(qualifier):return (('attire',key,True),('garment_material',material,True))
    return ()


def _key(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def _asset_digest(row):
    payload=[row['target'],row['value']]
    if row.get('binding_defaults'):
        from .assets import _BIND_ENUMS
        payload.extend([row['bindings'],row['binding_defaults'],
                        {k:_BIND_ENUMS[row['bindings'][k]] for k in row['binding_defaults']}])
    return hashlib.sha256(_key(payload).encode()).hexdigest()


def _reviewed_asset_digests():
    from .assets import load_asset_catalog
    return {r['id']:_asset_digest(r) for r in load_asset_catalog()['assets'] if r['id'] in _ASSET_FACTS}


@lru_cache(maxsize=1)
def _reviewed_values():
    from .assets import load_asset_catalog
    index={}
    for row in load_asset_catalog()['assets']:
        if not (facts:=_ASSET_FACTS.get(row['id'])) or _asset_digest(row)!=_REVIEWED_ASSET_DIGESTS.get(row['id']):continue
        axis=_field_attr(row['target'])
        index.setdefault((axis,_key(row['value'])),set()).update(facts)
        # Finite reviewed optional enum variants are exact values, not prose
        # inference. The default and slot declaration participate in the digest.
        defaults=row.get('binding_defaults',{})
        if defaults and set(defaults)==set(row.get('bindings',{})):
            from itertools import product
            from .assets import _BIND_ENUMS,_subst
            slots=list(defaults)
            domains=[_BIND_ENUMS[row['bindings'][k]] for k in slots]
            for choices in product(*(list(d) for d in domains)):
                env=dict(zip(slots,choices))
                env.update({k+"_label":d[choice] for k,d,choice in zip(slots,domains,choices)})
                value=_subst(row['value'],env,row['id'])
                index.setdefault((axis,_key(value)),set()).update(facts)
        if axis=="physiology":
            for channel,record in row['value']['channels'].items():
                index.setdefault((axis+"."+channel,_key(record)),set()).update(facts)
                # Width/strength/region edits preserve the precise registered
                # visual cue claim as long as the cue itself remains exact.
                index.setdefault((axis+".cue."+channel,_key(record["cue"])),set()).update(facts)
    return index


def _typed_face_facts(attr, value):
    """Canonical physical states, shared by field and local-prose checks."""
    from .local_facial_controls import local_state_facts
    for axis,key in local_state_facts(attr,value):
        yield axis,key,True
    if attr == "gaze_expression" and value.get("attention") in ("soft","focused","relaxed","sharp"):
        yield attr,value["attention"],True
    if attr in ("mouth_expression","expression"):
        for key,affirmed in typed_mouth_facts(value,expression=attr=="expression"):
            yield "mouth_expression",key,affirmed
    state = value.get("state") if attr == "eyelids" else value.get("lids") if attr == "expression" else None
    if isinstance(state,str) and state in ("closed","open","half_open","blinking"):
        yield "eyelids",state,True


def _field_facts(path,row,owner):
    attr=_field_attr(path);axis=_FIELD_AXIS.get(attr)
    if row.get('status') not in ('specified','inherited','variable'):return
    v=row.get('value')
    if path=="palette" and isinstance(v,dict) and "palette_relations" in v:
        from .palette_relations import split_palette_relations
        base,relations=split_palette_relations(v)
        if isinstance(relations,dict) and relations.get("warm_cool_zones") is True:
            yield Proposition("palette","warm_cool",owner,True,path,str(relations))
        # Actual base survives; a former exact prose palette is stored in
        # description when sparse relationships are introduced.
        v=base.get("description") if set(base)=={"description"} else base
    if axis=='body':
        for a,key in sorted(body_value_facts(attr,v)):
            yield Proposition(a,key,owner,True,path,str(v))
    if path in _GLOBAL:
        for a,k in global_typed_facts(path,v):
            yield Proposition(a,k,owner,True,path,str(v))
    if axis is None:return
    if isinstance(v,str):
        for word in _words(v):
            f=_literal(word,None if axis in ("appearance","expression") else axis)
            if f and (axis!="appearance" or f[0] in APPEARANCE_TERMS or f[0] in ("hair","hair_color")) and (axis!="expression" or f[0] in ("mouth_expression","eyelids","gaze","gaze_expression",*PERFORMANCE_TERMS)):
                yield Proposition(f[0],f[1],owner,f[2],path,word)
            for f in _compound_facts(word,axis):yield Proposition(f[0],f[1],owner,f[2],path,word)
        for a,k in sorted(_reviewed_values().get((attr,_key(v)),())):
            yield Proposition(a,k,owner,True,path,v)
    if isinstance(v,dict):
        for a,k,affirmed in _typed_face_facts(attr,v):
            yield Proposition(a,k,owner,affirmed,path,str(v.get("description",k)) if a in ("mouth_expression","eyelids") else str(v))
        if axis=='garment_color':
            for a,k in palette_color_facts(v):
                yield Proposition(a,k,owner,True,path,str(v))
        from .method_appearance_vocabulary import typed_method_appearance_facts
        for a,k in typed_method_appearance_facts(attr,v):
            yield Proposition(a,k,owner,True,path,str(v))
        target=v.get('target') if axis=='gaze' else None
        if isinstance(target,str):
            mapped={'camera:lens':'camera','offscreen:left':'offscreen_left','offscreen:right':'offscreen_right',
                    'offscreen:up':'offscreen_up','offscreen:down':'offscreen_down','画外左侧固定点':'offscreen_left',
                    '左侧':'left','左边':'left','左方':'left','右侧':'right','右边':'right','右方':'right',
                    '镜头':'camera','相机':'camera'}.get(target,target if target in _TERMS['gaze'] else None)
            if mapped:yield Proposition(axis,mapped,owner,True,path,str(v.get('description',target)))
        if axis=="physiology" and isinstance(v.get("channels"),dict):
            for channel,record in v["channels"].items():
                facts=set(_reviewed_values().get((attr+"."+channel,_key(record)),()))
                if isinstance(record,dict) and isinstance(record.get("cue"),str):
                    facts.update(_reviewed_values().get((attr+".cue."+channel,_key(record["cue"])),()))
                for a,k in sorted(facts):yield Proposition(a,k,owner,True,path,str(record))
        else:
            for a,k in sorted(_reviewed_values().get((attr,_key(v)),())):
                yield Proposition(a,k,owner,True,path,str(v.get('description',v)))


def _closure(axis,key):
    result={key};todo=[key]
    while todo:
        for parent in _PARENTS.get((axis,todo.pop()),()):
            if parent not in result:result.add(parent);todo.append(parent)
    return result


def _opposite_fact_keys(axis, key):
    """Only physical opposites, not competing style adjectives or phases."""
    values = _closure(axis,key)
    if axis == "mouth_expression" and "closed" in values:
        return {"teeth","open_any"}
    if axis == "eyelids":
        if key == "closed":
            return {"open","half_open"}
        if key in ("open","half_open"):
            return {"closed"}
    if axis == "skin_finish":
        return {"磨皮"} if key == "未磨皮" else {"未磨皮"} if key == "磨皮" else set()
    return set()


def _typed_description_conflicts(fields, prefixes):
    result = []
    for path,row in fields.items():
        if (not isinstance(row,dict) or row.get("status") not in ("specified","inherited","variable")
                or not any(path.startswith(prefix) for prefix in prefixes)):
            continue
        attr = _field_attr(path)
        if attr not in (*_DESCRIPTION_AXES, "expression") or attr == "gaze":
            continue
        value = row.get("value")
        if not isinstance(value,dict) or "description" not in value:
            continue
        actual = tuple(_typed_face_facts(attr,value))
        if not actual:
            continue
        for axis,key,affirmed,witness in bound_description_facts(value["description"]):
            for a,k,positive in actual:
                if a != axis:
                    continue
                first,second = _closure(a,k),_closure(axis,key)
                conflict = ((positive and not affirmed and key in first)
                            or (affirmed and not positive and k in second)
                            or (positive and affirmed and bool(
                                _opposite_fact_keys(a,k) & second or _opposite_fact_keys(axis,key) & first)))
                if conflict:
                    result.append({"code":"request_conflict","path":path,
                                   "values":[str({k:v for k,v in value.items() if k!="description"}),witness],
                                   "message":"同一主体的结构化状态与描述中明确的可见状态冲突；请统一当前瞬间。"})
                    break
    return result


def vocabulary_conflicts(fields,goal,prefixes,extra=()):
    """Return proved opposite facts, preserving explicit owner and witnesses."""
    description_conflicts = _typed_description_conflicts(fields,prefixes)
    facts=list(extra);unique=len(prefixes)==1
    if unique and isinstance(goal,str) and "也" in goal:
        # The same source partition that admits an exact negative group
        # is used on replay even if a later edit removed its negative field.
        from .intent_planner import _clause_sources, _unique_actor_scope
        from .goal_claims import local_question
        from .author_facts import clause_modality
        from .gaze_semantics import negative_gaze_operands, vocabulary_gaze_key
        sources=_clause_sources(goal)
        owner=prefixes[0]
        owners=[owner.split(".")[1] if owner.startswith("subjects.") else owner]
        for part in sources:
            operands=negative_gaze_operands(part.text)
            if (not operands or local_question(goal,part.offsets[0],part.text)
                    or clause_modality(part.text)
                    or not _unique_actor_scope(sources,part,owners)):
                continue
            facts.extend(Proposition("gaze",vocabulary_gaze_key(target),owner,False,"goal",raw)
                         for raw,_,_,target in operands)
    for path,text,is_negative in (('goal',goal,False),('negative',field_text(fields,'negative'),True)):
        for word in _words(text):
            for key in r15_scene_exclusions(word,typed=is_negative):
                facts.append(Proposition("scene",key,"",False,path,word))
            if (f:=_literal(word,negative=is_negative)) and (unique or f[0] in _GLOBAL):
                owner='' if f[0] in _GLOBAL else prefixes[0]
                facts.append(Proposition(f[0],f[1],owner,f[2],path,word))
            if unique and not is_negative:
                for f in _compound_facts(word):facts.append(Proposition(f[0],f[1],prefixes[0],f[2],path,word))
    # Most create/compile calls have no exact exclusion at all. Do not load
    # the catalog on this path. Check complete typed clauses for local negatives.
    if not any(not f.positive or f.axis in ("mouth_expression","eyelids","body","skin_finish") or f.axis in GLOBAL_EXCLUSIVE for f in facts):
        possible=False
        for path,row in fields.items():
            if not isinstance(row,dict) or row.get('status') not in ('specified','inherited','variable'):continue
            axis=_FIELD_AXIS.get(_field_attr(path));value=row.get('value')
            if path in _GLOBAL and any(a in GLOBAL_EXCLUSIVE for a,_ in global_typed_facts(path,value)):
                possible=True;break
            if axis in ("mouth_expression","expression") and isinstance(value,dict):
                if any(not yes for _,yes in typed_mouth_facts(value,expression=axis=="expression")):
                    possible=True;break
            if axis and isinstance(value,str) and any((f:=_literal(w,None if axis=="expression" else axis)) and not f[2] for w in _words(value)):
                possible=True;break
        if not possible:return description_conflicts
    for path,row in fields.items():
        if not isinstance(row,dict):continue
        owner='' if path in _GLOBAL else next((p for p in prefixes if path.startswith(p)),None)
        if owner is None:continue
        facts.extend(_field_facts(path,row,owner))
    # Physical closure implies teeth cannot be visible and the lip opening
    # is not present. Derive only from an explicit whole mouth declaration.
    facts.extend(Proposition(f.axis,key,f.owner,False,f.path,f.witness)
                 for f in list(facts) if f.positive and f.axis in ('mouth_expression','eyelids','skin_finish')
                 for key in sorted(_opposite_fact_keys(f.axis,f.key), reverse=True))
    facts.extend(Proposition(f.axis,key,f.owner,False,f.path,f.witness)
                 for f in list(facts) if f.positive and f.axis=="body"
                 for key in body_opposites(f.key))
    # For a single physical frame the principal camera pitch and colour
    # mode are exclusive. Body-crop exclusivity is used only with one actor.
    # Do not widen low/high camera position into pitch or infer local color.
    for f in list(facts):
        if not f.positive or (f.axis=="framing" and not unique):continue
        children=_closure(f.axis,f.key)
        for left,right in GLOBAL_EXCLUSIVE.get(f.axis,()):
            if left in children:facts.append(Proposition(f.axis,right,f.owner,False,f.path,f.witness))
            elif right in children:facts.append(Proposition(f.axis,left,f.owner,False,f.path,f.witness))
    positives={}
    for f in facts:
        if f.positive:
            for key in _closure(f.axis,f.key):positives.setdefault((f.owner,f.axis,key),f)
    result=list(description_conflicts);seen=set()
    for f in facts:
        if f.positive:continue
        pos=positives.get((f.owner,f.axis,f.key))
        if pos is None:continue
        path=pos.path if pos.path not in ('goal','negative') else f.owner+f.axis
        item=(path,*sorted((pos.witness,f.witness))) if f.axis in GLOBAL_EXCLUSIVE else (path,pos.witness,f.witness)
        if item in seen:continue
        seen.add(item);result.append({'code':'request_conflict','path':path,'values':[pos.witness,f.witness],
                                     'message':'同一作用域内的明确属性与排除要求冲突（含同义或可证明的上下位关系）。'})
    return result


def vocabulary_scene_issues(scene):
    """Same semantic gate for preview/mutation and strict final validation."""
    from .intent_planner import _owners
    prefixes=['character.' if owner=='character.' else f'subjects.{owner}.' for owner in _owners(scene)]
    extra=[]
    for actor,axis,key,path,witness in (*look_witnesses(scene),*look_asset_witnesses(scene)):
        owner='character.' if actor=='main' and 'character.' in prefixes else f'subjects.{actor}.'
        if owner in prefixes:extra.append(Proposition(axis,key,owner,True,path,witness))
    return [{'severity':'error','code':'GOAL_LITERAL_CONFLICT','path':row['path'] if row['path'].startswith('production.') else 'fields.'+row['path'],
             'related_path':'goal','message':row['message'],'values':row['values']}
            for row in vocabulary_conflicts(scene.get('fields',{}),scene.get('goal',''),prefixes,extra)] + body_visibility_issues(scene) + precision_carrier_issues(scene)
