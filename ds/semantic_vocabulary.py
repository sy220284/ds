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
from .wardrobe_vocabulary import ATTIRE_TERMS, MATERIAL_TERMS, ATTIRE_PARENTS, MATERIAL_ASSET_FACTS, look_witnesses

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
 'eyelids': {'closed':('闭眼','闭目','合眼','双眼紧闭','双眼闭合','眼睛闭合','轻闭眼睑','闭上双眼'),'open':('睁眼','双眼睁开','自然睁眼'),'half_open':('半睁','半睁眼','微眯','松弛半睁'),'blinking':('眨眼','眨眼瞬间')},
 'gaze': {'camera':('看镜头','看向镜头','看相机','看向相机','注视镜头','直视镜头','对视镜头','注视成像镜头','看向成像镜头'),'offscreen_left':('看向画外左侧','望向画外左侧'),'offscreen_right':('看向画外右侧','望向画外右侧')},
}
_PARENTS = {
 ('hair','high_ponytail'):('ponytail',),('hair','low_ponytail'):('ponytail',),('hair','buzz'):('short',),('hair','round_bun'):('bun',),
 ('hair_color','cobalt'):('blue',),('hair_color','wine_red'):('red',),('hair_color','chestnut'):('brown',),('hair_color','ash_brown'):('brown',),
 ('time_of_day','early_morning'):('morning',),('time_of_day','dawn'):('morning',),('weather','rain'):('rainy_weather',),('time_of_day','solar_noon'):('midday',),('time_of_day','late_night'):('night',),
 ('atmosphere','thin_mist'):('fog',),
}
_TERMS.update(attire=ATTIRE_TERMS,garment_material=MATERIAL_TERMS)
_PARENTS.update(ATTIRE_PARENTS)
_GLOBAL = {'time_of_day','weather','atmosphere'}
_FIELD_AXIS = {'hair_style':'hair','hair':'hair','hair_color':'hair_color','eyelids':'eyelids','gaze':'gaze','time_of_day':'time_of_day','weather':'weather','atmosphere':'atmosphere'}
_FIELD_AXIS.update(clothing="attire",ornament="attire",clothing_detail="attire",garment_material="garment_material")
_LABELS = {'发型':'hair','头发':'hair','发色':'hair_color','时段':'time_of_day','天气':'weather','空气':'atmosphere','雾气':'atmosphere','眼睑':'eyelids','视线':'gaze','目光':'gaze','服装':'attire','配饰':'attire','服装材质':'garment_material','服装面料':'garment_material','衣料':'garment_material'}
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

# Frozen semantic witness content; future changed entries need re-review.
_REVIEWED_ASSET_DIGESTS = {
    "eyelid-motion-attentive-lift": "c65c121edd8506bd1f9d18a36017457ae72ba3894284b4eee70ea5cb102a2903",
    "eyelid-motion-blink-falling": "ae6d2230c9e434836b3fe51276a92a1ddf7781715894ec32b83ddb505efdee51",
    "eyelid-motion-gentle-closed": "270c9b5a8594b09665d667d4f5f117a653eb4b0862329eb1f7dfba5bf115eba8",
    "eyelid-motion-light-squint": "1cb580030c267487c360d8bf32dc4d329b0316a02206e13a1b427bab4cef7351",
    "eyelid-motion-lower-subtle-lift": "378f30d8fdc324679a8e3d2d2128c8bdf7d73ad6f1291299b07f006eabd34112",
    "eyelid-motion-natural-open": "30326bc0c8729d3cf6128327dfd50685fc1a7be72771c8999d00d4868b0ed5ce",
    "eyelid-motion-soft-half": "7825f532ec9327420e2c9ce42092a55f68095df43eb14200d1127679e4904b80",
    "eyelid-motion-uneven-open": "7d718493ebbd6e09d414e4145b76a2f597761a3846172becb8d56e92ebc754d4",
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
    "mature-hair-dense-loose-flow": "9d9abe8674a5d626d7a5ac856d6c875249024d7d0d8b0022570706245eb6c44e",
    "mature-hair-distinct-strands": "4e314798d361199e137f3207443945b400e7e4997d0a0e4db719cb3db6669a27",
    "natural-gaze-camera-return": "03625b32c6123861c26392c1f353dd9393702e4a891fb18462a7356bd7868d55",
    "natural-gaze-distant-scene": "3f4e8727138849713634af768633d0acaf6a70c1e528c121b1e3246f16a0802c",
    "natural-gaze-held-object": "38cdc66ad089e1d3130a7bdc3850c585436e01dc400d76bfba4206e148ae8efc",
    "natural-gaze-near-object": "4aa14a2271368aab34b0ee2f32f660f559e16ab7a089e670192d7a830bad1d6f",
    "natural-gaze-offscreen-pause": "558592254da6f71b79c14903677371d456229ae5ed1f797cce6b543d76ca6139",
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
    "scene-weather-overcast": "d92837d4ad312e68a72f75989ef618474d4584a1bef8571fd637a3177d41c12b"
}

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
    explicit_axis=axis is not None
    for prefix in _NEG:
        if text.startswith(prefix):negative=True;text=text[len(prefix):];break
    if negative and text.startswith("任何"):text=text[2:]
    # A bounded constructive verb can precede a hairstyle, but not a noun
    # describing the background or another unowned object.
    garment_verb=False
    if text not in _ALIAS:
        text=re.sub(r'^(?:头发)?(?:扎成|梳成)','',text)
        if axis in (None,'attire'):
            text,n=re.subn(r'^(?:身穿|穿着|穿|佩戴|戴着|戴)','',text,count=1);garment_verb=bool(n)
    fact=_ALIAS.get(text)
    if fact and (axis is None or axis==fact[0]):
        if fact[0] in ('attire','garment_material') and not (negative or explicit_axis or garment_verb):return None
        return(*fact,not negative)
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
    if any(text.startswith(prefix) for prefix in _NEG):return ()
    text,n=re.subn(r'^(?:身穿|穿着|穿)','',text,count=1)
    if not n and axis!='attire':return ()
    text=re.sub(r'^(?:一件|一条|一顶)','',text,count=1)
    for form,key in sorted(_GARMENT_FORMS.items(),key=lambda e:len(e[0]),reverse=True):
        if not text.endswith(form):continue
        qualifier=text[:-len(form)]
        if not qualifier:continue
        if _COLOR.fullmatch(qualifier):return (('attire',key,True),)
        if material:=_MATERIAL_FORMS.get(qualifier):return (('attire',key,True),('garment_material',material,True))
    return ()


def _key(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def _asset_digest(row):
    return hashlib.sha256(_key([row['target'],row['value']]).encode()).hexdigest()


def _reviewed_asset_digests():
    from .assets import load_asset_catalog
    return {r['id']:_asset_digest(r) for r in load_asset_catalog()['assets'] if r['id'] in _ASSET_FACTS}


@lru_cache(maxsize=1)
def _reviewed_values():
    from .assets import load_asset_catalog
    index={}
    for row in load_asset_catalog()['assets']:
        if not (facts:=_ASSET_FACTS.get(row['id'])) or _asset_digest(row)!=_REVIEWED_ASSET_DIGESTS.get(row['id']):continue
        axis=row['target'].rsplit('.',1)[-1]
        index.setdefault((axis,_key(row['value'])),set()).update(facts)
    return index


def _field_facts(path,row,owner):
    attr=path.rsplit('.',1)[-1];axis=_FIELD_AXIS.get(attr)
    if axis is None or row.get('status') not in ('specified','inherited','variable'):return
    v=row.get('value')
    if isinstance(v,str):
        for word in _words(v):
            if f:=_literal(word,axis):yield Proposition(f[0],f[1],owner,f[2],path,word)
            for f in _compound_facts(word,axis):yield Proposition(f[0],f[1],owner,f[2],path,word)
        for a,k in sorted(_reviewed_values().get((attr,_key(v)),())):
            yield Proposition(a,k,owner,True,path,v)
    if isinstance(v,dict):
        state=v.get('state') if axis=='eyelids' else None
        if isinstance(state,str) and state in ('closed','open','half_open','blinking'):
            yield Proposition(axis,state,owner,True,path,str(v.get('description',state)))
        target=v.get('target') if axis=='gaze' else None
        if isinstance(target,str):
            mapped={'camera:lens':'camera','offscreen:left':'offscreen_left','offscreen:right':'offscreen_right','画外左侧固定点':'offscreen_left'}.get(target)
            if mapped:yield Proposition(axis,mapped,owner,True,path,str(v.get('description',target)))
        for a,k in sorted(_reviewed_values().get((attr,_key(v)),())):
            yield Proposition(a,k,owner,True,path,str(v.get('description',v)))


def _closure(axis,key):
    result={key};todo=[key]
    while todo:
        for parent in _PARENTS.get((axis,todo.pop()),()):
            if parent not in result:result.add(parent);todo.append(parent)
    return result


def vocabulary_conflicts(fields,goal,prefixes,extra=()):
    """Return proved opposite facts, preserving explicit owner and witnesses."""
    facts=list(extra);unique=len(prefixes)==1
    for path,text,is_negative in (('goal',goal,False),('negative',field_text(fields,'negative'),True)):
        for word in _words(text):
            if (f:=_literal(word,negative=is_negative)) and (unique or f[0] in _GLOBAL):
                owner='' if f[0] in _GLOBAL else prefixes[0]
                facts.append(Proposition(f[0],f[1],owner,f[2],path,word))
            if unique and not is_negative:
                for f in _compound_facts(word):facts.append(Proposition(f[0],f[1],prefixes[0],f[2],path,word))
    # Most create/compile calls have no exact exclusion at all. Do not load
    # the catalog on this path. Check complete typed clauses for local negatives.
    if not any(not f.positive for f in facts):
        possible=False
        for path,row in fields.items():
            if not isinstance(row,dict) or row.get('status') not in ('specified','inherited','variable'):continue
            axis=_FIELD_AXIS.get(path.rsplit('.',1)[-1]);value=row.get('value')
            if axis and isinstance(value,str) and any((f:=_literal(w,axis)) and not f[2] for w in _words(value)):
                possible=True;break
        if not possible:return []
    for path,row in fields.items():
        if not isinstance(row,dict):continue
        owner='' if path in _GLOBAL else next((p for p in prefixes if path.startswith(p)),None)
        if owner is None:continue
        facts.extend(_field_facts(path,row,owner))
    positives={}
    for f in facts:
        if f.positive:
            for key in _closure(f.axis,f.key):positives.setdefault((f.owner,f.axis,key),f)
    result=[];seen=set()
    for f in facts:
        if f.positive:continue
        pos=positives.get((f.owner,f.axis,f.key))
        if pos is None:continue
        path=pos.path if pos.path not in ('goal','negative') else f.owner+f.axis
        item=(path,pos.witness,f.witness)
        if item in seen:continue
        seen.add(item);result.append({'code':'request_conflict','path':path,'values':[pos.witness,f.witness],
                                     'message':'同一作用域内的明确属性与排除要求冲突（含同义或可证明的上下位关系）。'})
    return result


def vocabulary_scene_issues(scene):
    """Same semantic gate for preview/mutation and strict final validation."""
    from .intent_planner import _owners
    prefixes=['character.' if owner=='character.' else f'subjects.{owner}.' for owner in _owners(scene)]
    extra=[]
    for actor,axis,key,path,witness in look_witnesses(scene):
        owner='character.' if actor=='main' and 'character.' in prefixes else f'subjects.{actor}.'
        if owner in prefixes:extra.append(Proposition(axis,key,owner,True,path,witness))
    return [{'severity':'error','code':'GOAL_LITERAL_CONFLICT','path':row['path'] if row['path'].startswith('production.') else 'fields.'+row['path'],
             'related_path':'goal','message':row['message'],'values':row['values']}
            for row in vocabulary_conflicts(scene.get('fields',{}),scene.get('goal',''),prefixes,extra)]
