"""Exact, reviewed wardrobe option witnesses for the shared fact registry.

Construction details are not automatically garment identities. An exact
registered shoe, garment or accessory must be present on its actual owner.
Color/finish descriptions do not prove a material substrate.
"""
from functools import lru_cache
import hashlib
import json

# Canonical names are stable fact keys; aliases are bounded complete clauses.
ATTIRE_TERMS = {
 '配饰':('配饰','装饰性配饰','饰品'),'发饰':('发饰','头饰','头发配饰'),'耳饰':('耳饰','耳部配饰','耳环'),
 '耳夹':('耳夹','小型耳夹'),'垂坠耳饰':('垂坠耳饰','短链垂坠耳饰'),'手表':('手表','腕表'),
 '蝴蝶结发饰':('蝴蝶结发饰','发饰蝴蝶结','发用蝴蝶结'),'发簪':('发簪','长发簪','细长发簪'),
 '胸针':('胸针','小型胸针'),'项链':('项链','细链项链'),'鞋':('鞋','鞋子','鞋类'),
 '帆布鞋':('帆布鞋','帆布运动鞋','低帮帆布鞋'),'玛丽珍鞋':('玛丽珍鞋',),'一字带鞋':('一字带鞋',),
 '芭蕾平底鞋':('芭蕾平底鞋',),'凉鞋':('凉鞋','搭带凉鞋'),'平底鞋':('平底鞋',),'运动鞋':('运动鞋',),
 '徒步鞋':('徒步鞋',),'靴子':('靴子','靴'),'短靴':('短靴','踝靴'),'中筒靴':('中筒靴','中筒靴筒'),
 '袜子':('袜子','袜','袜类'),'隐形袜':('隐形袜',),'短袜':('短袜','踝袜'),'中筒袜':('中筒袜',),'长袜':('长袜',),
 '及膝袜':('及膝袜','膝下袜'),'过膝袜':('过膝袜','膝上袜'),
 '裙子':('裙','裙子','裙装'),'褶裙':('褶裙','规则褶裙','百褶裙'),'层接裙':('层接裙','分层裙'),
 '荷叶裙边':('荷叶裙边',),'斜裁交叠裙':('斜裁交叠裙',),'裤裙':('裤裙','裤裙结构'),'马面裙':('马面裙','马面裙前片侧褶'),
 '心形领':('心形领',),'花瓣领':('花瓣领',),'单肩领':('单肩领',),'小立领':('小立领','立领'),
 '泡泡袖':('泡泡袖',),'灯笼袖':('灯笼袖',),'飞袖':('荷叶飞袖','飞袖'),'高腰线':('高腰线','高腰'),
 '裹合腰':('裹合腰',),'背带腰':('背带腰','背带结构'),'贴袋':('贴袋口袋','贴袋'),'抽绳':('抽绳收束','抽绳'),
 '侧开衩':('侧开衩',),'前开衩':('前开衩',),'圆鞋头':('圆鞋头',),'方鞋头':('方鞋头',),
 '橡胶鞋底':('橡胶鞋底','橡胶底边'),'系带':('交叉系带','鞋带'),'侧扣':('侧扣',),
 '古风层叠衣装':('古风层叠垂坠衣装','古风层叠衣装'),'叠领':('叠领','古风叠领'),
 '刺绣':('刺绣','边缘刺绣','局部刺绣'),'流苏':('流苏',),'宝石':('宝石','宝石镶嵌'),
 '层叠褶量':('层叠衣料的繁复垂褶','层叠褶量'),'雕花金属':('雕花金属基材','雕花金属'),
 '木扣':('木扣','角形木扣'),'玳瑁纹树脂':('玳瑁纹树脂',),'珐琅涂饰':('珐琅涂饰',),'拉丝银色':('拉丝银色',),
 '锐利金属高光':('锐利而克制的金属高光',),
 '衬衫':('衬衫',),'上衣':('上衣',),'长裤':('长裤',),'短裤':('短裤',),'裤子':('裤子','裤装'),
 '外套':('外套',),'夹克':('夹克',),'卫衣':('卫衣',),'T恤':('T恤','短袖T恤'),'背心':('背心',),
 '西装':('西装',),'羽绒服':('羽绒服',),'帽子':('帽子','帽饰'),'连衣裙':('连衣裙',),'半身裙':('半身裙',),
}
MATERIAL_TERMS = {x:(x,) for x in ('针织','亚麻','丝缎','毛呢','防撕裂织物','欧根纱','绉织物','蚕丝','再生纤维','合成纤维','保暖填充','棉','天鹅绒','蕾丝','传统丝织','传统织锦','天然皮革','合成革','金属丝','珠光','树脂','牛仔','灯芯绒','帆布','泡泡纱','法兰绒','人造羊羔绒','棉缎','网布','羊毛','皮革','磨砂薄膜','复合层','金属','木材','橡胶')}
MATERIAL_TERMS.update({'针织':('针织','针织面料','罗纹针织','绞花针织','提花针织','针织材质'),'棉':('棉','棉质','棉面料','棉布'),'蚕丝':('蚕丝','真丝','真丝面料'),'合成革':('合成革','人造革','仿皮革'),'羊毛':('羊毛','羊毛面料'),'天然皮革':('天然皮革','真皮'),'牛仔':('牛仔','牛仔布','牛仔斜纹'),'网布':('网布','鞋面网布')})
ATTIRE_PARENTS={('attire',child):tuple(parents) for child,parents in {
 '发饰':('配饰',),'耳饰':('配饰',),'耳夹':('耳饰',),'垂坠耳饰':('耳饰',),'手表':('配饰',),'蝴蝶结发饰':('发饰',),'发簪':('发饰',),'胸针':('配饰',),'项链':('配饰',),
 '帆布鞋':('鞋',),'玛丽珍鞋':('鞋',),'一字带鞋':('鞋',),'芭蕾平底鞋':('平底鞋',),'平底鞋':('鞋',),'凉鞋':('鞋',),'运动鞋':('鞋',),'徒步鞋':('鞋',),'靴子':('鞋',),'短靴':('靴子',),'中筒靴':('靴子',),
 '隐形袜':('袜子',),'短袜':('袜子',),'中筒袜':('袜子',),'长袜':('袜子',),'及膝袜':('长袜',),'过膝袜':('长袜',),
 '褶裙':('裙子',),'层接裙':('裙子',),'荷叶裙边':('裙子',),'斜裁交叠裙':('裙子',),'裤裙':('裙子',),'马面裙':('裙子',),'连衣裙':('裙子',),'半身裙':('裙子',),'长裤':('裤子',),'短裤':('裤子',),'夹克':('外套',),'羽绒服':('外套',),'衬衫':('上衣',),'T恤':('上衣',),'背心':('上衣',),
}.items()}
ATTIRE_PARENTS.update({('garment_material','棉缎'):('棉',),('garment_material','天然皮革'):('皮革',)})

# Explicit review of every option, based on the actual values emitted below.
# The semantically relevant leaf is checked, not the display name or ID alone.
_OPTION_FACTS = {
 'fabric-denim':(('garment_material','牛仔'),),'fabric-corduroy':(('garment_material','灯芯绒'),),'fabric-canvas':(('garment_material','帆布'),),'fabric-seersucker':(('garment_material','泡泡纱'),),'fabric-flannel':(('garment_material','法兰绒'),),'fabric-faux-shearling':(('garment_material','人造羊羔绒'),),'fabric-cotton-satin':(('garment_material','棉缎'),),'fabric-shoe-mesh':(('garment_material','网布'),),'fabric-cable-knit':(('garment_material','针织'),),'fabric-knit-jacquard':(('garment_material','针织'),),
 'collar-heart':(('attire','心形领'),),'collar-petal':(('attire','花瓣领'),),'collar-one-shoulder':(('attire','单肩领'),),'collar-stand':(('attire','小立领'),),
 'sleeve-puff':(('attire','泡泡袖'),),'sleeve-lantern':(('attire','灯笼袖'),),'sleeve-flutter':(('attire','飞袖'),),
 'waist-high':(('attire','高腰线'),),'waist-wrap':(('attire','裹合腰'),),'waist-suspender':(('attire','背带腰'),),
 'detail-pleated':(('attire','褶裙'),),'detail-tiered':(('attire','层接裙'),),'detail-ruffle':(('attire','荷叶裙边'),),'detail-bias-overlap':(('attire','斜裁交叠裙'),),'detail-skort':(('attire','裤裙'),),'detail-mamian':(('attire','马面裙'),),'detail-cargo':(('attire','贴袋'),),'detail-drawcord':(('attire','抽绳'),),'detail-side-slit':(('attire','侧开衩'),),'detail-front-slit':(('attire','前开衩'),),
 'shoe-canvas-sneaker':(('attire','帆布鞋'),),'shoe-mary-jane':(('attire','玛丽珍鞋'),),'shoe-single-strap':(('attire','一字带鞋'),),'shoe-ballet-flat':(('attire','芭蕾平底鞋'),),'shoe-sandal':(('attire','凉鞋'),),'shoe-sport':(('attire','运动鞋'),),'shoe-hiking':(('attire','徒步鞋'),),'shoe-ankle-boot':(('attire','短靴'),),
 'sock-invisible':(('attire','隐形袜'),),'sock-ankle':(('attire','短袜'),),'sock-crew':(('attire','中筒袜'),),'sock-knee':(('attire','及膝袜'),),'sock-over-knee':(('attire','过膝袜'),),
 'shoe-detail-toe-round':(('attire','圆鞋头'),),'shoe-detail-toe-square':(('attire','方鞋头'),),'shoe-detail-sole-rubber':(('attire','橡胶鞋底'),),'shoe-detail-lace':(('attire','系带'),),'shoe-detail-buckle':(('attire','侧扣'),),'shoe-detail-shaft-mid':(('attire','中筒靴'),),
 'ornament-ear-clip':(('attire','耳夹'),),'ornament-ear-drop':(('attire','垂坠耳饰'),),'ornament-watch':(('attire','手表'),),'ornament-hair-bow':(('attire','蝴蝶结发饰'),),'ornament-hair-pin':(('attire','发簪'),),'ornament-brooch':(('attire','胸针'),),'ornament-necklace':(('attire','项链'),),
 'ornament-material-brushed-silver':(('attire','拉丝银色'),),'ornament-material-enamel':(('attire','珐琅涂饰'),),'ornament-material-tortoiseshell-pattern':(('attire','玳瑁纹树脂'),),'ornament-material-wood-toggle':(('attire','木扣'),),
 'cut-layered-ancient-drape':(('attire','古风层叠衣装'),),'collar-layered-drape':(('attire','叠领'),),'pattern-border-embroidery':(('attire','刺绣'),),'fold-response-fine-drape':(('attire','层叠褶量'),),
 'ornament-hair-decorative':(('attire','发饰'),),'ornament-material-carved-metal':(('attire','雕花金属'),),'ornament-detail-gem-tassel':(('attire','宝石'),('attire','流苏')),'ornament-finish-sharp-specular':(('attire','锐利金属高光'),),
}
# Explicitly reviewed material asset values; local modifiers which do not
# assert substrate are described only by the established property.
MATERIAL_ASSET_FACTS={
 'pw-material-linen-slub':('亚麻',),'pw-material-silk-satin':('丝缎','蚕丝'),'pw-material-brushed-wool':('毛呢','羊毛'),
 'pw-material-ripstop-matte':('防撕裂织物',),'pw-material-organza-shell':('欧根纱',),'pw-material-bias-crepe':('绉织物',),
 'pw-material-doupion-slub-glint':('蚕丝',),'pw-material-lyocell-twill':('再生纤维',),'pw-material-polyester-filament':('合成纤维',),
 'pw-material-quilted-loft':('保暖填充',),'pw-material-cotton-poplin':('棉',),'pw-material-worsted-herringbone':('毛呢','羊毛'),
 'pw-material-rib-knit-recovery':('针织',),'pw-material-spacer-knit':('针织',),'pw-material-directional-velvet':('天鹅绒',),
 'pw-material-lace-on-mesh':('蕾丝','网布'),'pw-material-traditional-open-luo':('传统丝织',),'pw-material-jacquard-brocade-body':('传统织锦',),
 'pw-material-fine-grain-leather':('天然皮革',),'pw-material-coated-imitation-leather':('合成革',),'pw-material-metallic-yarn-textile':('金属丝',),
 'pw-material-pearlescent-coated-cloth':('珠光',),'pw-material-frosted-flex-film':('磨砂薄膜',),'pw-material-translucent-resin-trim':('树脂',),
 'pw-material-laminated-shell':('复合层',),'pw-material-cupro-lining':('再生纤维',),
}


def _digest(row):
    return hashlib.sha256(json.dumps([row['kinds'],row['values']],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def reviewed_option_digests():
    from .wardrobe_options import OPTIONS
    return {row['id']:_digest(row) for row in OPTIONS if row['id'] in _OPTION_FACTS}

@lru_cache(maxsize=1)
def _options():
    from .wardrobe_options import OPTIONS
    return tuple(row for row in OPTIONS if row['id'] in _OPTION_FACTS and _digest(row)==_REVIEWED_OPTION_DIGESTS.get(row['id']))


def _contains(actual,expected):
    if isinstance(expected,dict):return isinstance(actual,dict) and all(k in actual and _contains(actual[k],v) for k,v in expected.items())
    return type(actual) is type(expected) and actual==expected


def _object(v):return v if isinstance(v,dict) else {}


def look_witnesses(scene):
    """(actor, property, canonical key, exact path, source witness)."""
    subjects=_object(_object(_object(scene.get('production')).get('look')).get('subjects'))
    for actor,look in subjects.items():
        if not isinstance(look,dict):continue
        for collection in ('garments','accessories'):
            for item in look.get(collection,[]) if isinstance(look.get(collection),list) else ():
                if not isinstance(item,dict) or item.get('state')=='absent':continue
                kind='accessory' if collection=='accessories' else item.get('kind','garment')
                path=f'production.look.subjects.{actor}.{collection}.{item.get("id", "?")}'
                if kind=='accessory' and item.get('state','present')=='present':
                    yield actor,'attire','配饰',path,str(item.get('label','已声明配饰'))
                    loc=item.get('location','')
                    if isinstance(loc,str) and loc.startswith('hair_'):yield actor,'attire','发饰',path,str(item.get('label','已声明发饰'))
                    if loc in ('both_ears','left_ear','right_ear'):yield actor,'attire','耳饰',path,str(item.get('label','已声明耳饰'))
                elif kind=='footwear':yield actor,'attire','鞋',path,'已声明鞋类'
                elif kind=='hosiery':yield actor,'attire','袜子',path,'已声明袜类'
                for row in _options():
                    if kind in row['kinds'] and _contains(item,row['values']):
                        for axis,key in _OPTION_FACTS[row['id']]:yield actor,axis,key,path,row['name']

# Frozen reviewed value/kind identities.
_REVIEWED_OPTION_DIGESTS = {
    "collar-heart": "5073d651c9cb203189092b39c28bd7972f4e88a16c03545ed0b5ada2555b416d",
    "collar-layered-drape": "b484bd4d1e079b9179c431c4df8ce3ee39732b2b3d6258a8a1ad34a3914283fd",
    "collar-one-shoulder": "d6a089fe111c49897772927a87b77e7337818bf8025565530913890cf6993b8d",
    "collar-petal": "de10d1b0437e3fd3618495ff46ccad98ee5523ca975e488f8320263644f98905",
    "collar-stand": "a1b34cd3693bc4c88ddc6a66e78dce3f7b531380e0c745fbc1b60398360bb229",
    "cut-layered-ancient-drape": "619ab2992b11c0bac986c19a085f055fbd2d6a6ecc3f4a392d594977219700ae",
    "detail-bias-overlap": "aa386f66a53298cab6859b99fbae9a7c5fb17a5c48b624b40cfa6613b6ba04f0",
    "detail-cargo": "6ed0d4ba9c982a6d7c51de09031af5e02863979c2753ac48a178b95cf8e4af26",
    "detail-drawcord": "14982f675756ad014069fc7a6bb80a50b74da03335eabbd463a169ae116f01cb",
    "detail-front-slit": "6bb7d328f02555bd8f200eb20963bbf37e0263112144f9b92a5a617e2e5d68ac",
    "detail-mamian": "146c21ee646ac2f763997df0f868790cbdab1be587a42982a0dbdf79c874e092",
    "detail-pleated": "a1a60ee0b3f968c18eae3314f3f045fd5cb9e93f4fad3f1e76f45514bebb8cbe",
    "detail-ruffle": "ae517169d868ecdbbf9533576125e5bdf8f67d98af12abdb16b5192373648bf8",
    "detail-side-slit": "8e33a799e881ba4c48a46e44966502bc63183a0b010a0b3c09e05a15f1355b9d",
    "detail-skort": "7a8ca221d3d9e452e794abeff7036635d81685724c5d88354c0e6b0f5c3613db",
    "detail-tiered": "804b437df4dc0345d1861a2857d69facd215346bea8cf1671b3af5ef581a76c1",
    "fabric-cable-knit": "0a54f9d4b292dda48381a127ccfc8769e6d649c95427fd65840c7866d53c8411",
    "fabric-canvas": "5f49273ef20e9dcbb9f00fa2b8fa1495ccf9d3a5b2fe36c4df5b768ac9cbbca2",
    "fabric-corduroy": "0d169c46bcabbfcf13f761ce770926283cefa23300917ada6ad97dc59a31fed1",
    "fabric-cotton-satin": "ec4688c9b8872c9b3f0cfcf3dd23b4cd11a1dfb61389998d8c052a8be54f44e0",
    "fabric-denim": "5b79287136cdbf1529d7f2512720022adb93491b10ada52fb38eb368c7f137d4",
    "fabric-faux-shearling": "bd637bf31f7fbe77329b9fb4a05ec88f9049cba160e3f26b09e5cc355aaf203c",
    "fabric-flannel": "21eedcd2aa2b3e13594ae679764ac1a6ebeb87cbcb50808f5d1b9a514c452aba",
    "fabric-knit-jacquard": "923891c0c0e9a12aea1d86ff21e2bb0e44f3c853d90101746cb4f1f2d9cdf9b6",
    "fabric-seersucker": "35e10176b7f866b389e722c57e42a9ec298d41227e1af4bf732e2c15bbb9324e",
    "fabric-shoe-mesh": "4b1981157d18c9a65ebbc7516bbc17357e032d28c833ec54a6a0f9e5c346a36e",
    "fold-response-fine-drape": "ff5adc1d44673056b3a0981de1fc9d7429e52ad3c2828c5d09a465ce966fcde1",
    "ornament-brooch": "5ce05b6e439e73f47d4b0b04f80d0753ffdd10343f1c4301ada76c07b5793e00",
    "ornament-detail-gem-tassel": "364edbe9772b4aef12559f17a328c7b17ad9f3de71de54d314f17ba115bfd2da",
    "ornament-ear-clip": "482f1d415c8c021a8f4e85a6e32495a0748922d0be3e4c302633fe49d9f2a264",
    "ornament-ear-drop": "14cdf0ed8f27ef05f9295ecfcddad781c4eeb747b55123fbc95377d9654cdc49",
    "ornament-finish-sharp-specular": "060484e435163bec464f071fc5bf36ba9cd3897dcc41f87236ade11f484f284a",
    "ornament-hair-bow": "28124f311d5fc1e6b402490b9de854e47b16e8975ab951a658a9967bd38fe75b",
    "ornament-hair-decorative": "e138292fae25dc47f0800bb3692e42ae208415452f49c13fdd4a059e9cb0aed0",
    "ornament-hair-pin": "467d4ee7ebee827f32a05f8bde33227127be4f60080277c79576a51de2766f01",
    "ornament-material-brushed-silver": "7ebc11ae8ad8a96e3b026d30430d0f6aa7f79be18f8fbc887d61db9dccf72acc",
    "ornament-material-carved-metal": "6c62ac7a1b38fa599e598928c56d881f36dc95ff8c5b690cb071abe534b31064",
    "ornament-material-enamel": "a4478b5ef23490b4cea9f6ca9a866450b40183fba50a561779fa8615a1b44be5",
    "ornament-material-tortoiseshell-pattern": "aa7ca072071a9d11bf581f8455e0c544738b50ffdfd3566a2e30037794efe5da",
    "ornament-material-wood-toggle": "3d51381211ecf906fb10f8fb0fce86d24a99aaf14955c1afbe7eaf2a05521848",
    "ornament-necklace": "a294ba82dccac3cc4205cff9172d0866b86b3f5868862d3442e411cde13ece6a",
    "ornament-watch": "a30d2182de7dcd0a50ce5f965a9f29d8ac11daa695931e601fdc5202828d7348",
    "pattern-border-embroidery": "f8f191da4a7508227b2778de07fe796a368bdae8ea9a27d2b16453649fd560db",
    "shoe-ankle-boot": "f9c88dc2072769e3bef1c8e70ab51ce92c9418ace6d6cea513d91262cc841ba1",
    "shoe-ballet-flat": "29b5b3e867308c12fba832836439b858bc29e4adbe5327542867cd36bc059d10",
    "shoe-canvas-sneaker": "6744ea7fe8fef872cd1b081360770bfff0a1a83642e83ade1d2019195eeacfcd",
    "shoe-detail-buckle": "08de8eb8fa932fd3d424b4d4c0abf34bc04aeb0271a5c06a9ab74d916d8f1556",
    "shoe-detail-lace": "61a374e6e858201cf86982319e0ddd0ba185ce568b41f6f6fe41a008615a4c36",
    "shoe-detail-shaft-mid": "b908f28755cbab030e5dab490e86280da5ab22a4c8290d8d9982839643ee97d6",
    "shoe-detail-sole-rubber": "30d507cf64bb61802814a2c410911ec2964dcea106bb3cc6516ae3b7e3b0a9cd",
    "shoe-detail-toe-round": "69593ed7d6aa8d472044cece763a9d0ca2b96aaa0520c63916df568ac4a85da6",
    "shoe-detail-toe-square": "6fc050aa8cadef4f301c71fcc1c51eba8a9353c3cadb2d75719996b323ec4f1f",
    "shoe-hiking": "cafdff159f571def4c9e0f04788e891eea82e807ef3156f8213abdd4b9683b66",
    "shoe-mary-jane": "0ec49c2e2ee8174836b1eadd77bbc0ea7cf838047f5a749a3cb00d46801dcf58",
    "shoe-sandal": "306dcbc24f07faf36c5465e5dde88522bcfbf54e7d23d2f0e23aca780e45ce8f",
    "shoe-single-strap": "d2fde8665a06a860420a9fc7acd197e2f79f51fe27ef685c6853f592b64b2bdb",
    "shoe-sport": "06ddee55185f9a977b3f7ef46eab2659e00f640977d4e3b7a94998e4bc61f678",
    "sleeve-flutter": "f7b310f4e6aebaeaecb1245e45824024f2b42cdb2f437fee47c6dd4a5c987680",
    "sleeve-lantern": "97066451cae2489e2bcfabcf49096d8ba22064b5efd95178715b16d2711f156a",
    "sleeve-puff": "836e08406ed5f01177019083f50f52fbd773034a8d80aa849398ae654a06f87f",
    "sock-ankle": "2c877285ab2a479b9135f7d8f7ae396da5b6c5b3bee28a8ea3a72bad9f261adf",
    "sock-crew": "06acece39df8b41ffebab685eb12619a85826f3867b23aa7b94a106351ada73c",
    "sock-invisible": "bff70dcf508f0386e96293bff77ffa866eda040bca3822adb470e2db8d9a4c19",
    "sock-knee": "43b26a3e92363ed3ccfa3de7d1c00b4e4b04e800729a5751f069d08ad5a150ac",
    "sock-over-knee": "372828cbe3df4973654ff46ad715b774d795a42e64b1a3ea6a8e368a18d7ab0b",
    "waist-high": "e691dc33d57152dad7012f90ec50622d02399d1c4545ab278838ec2e8e472959",
    "waist-suspender": "542018de7115016c37eee32ecca820e2bc8368065c4992c6f2ecba43086308a0",
    "waist-wrap": "e8d39e847de49af0aa7e7a2dc1ce69cbd9306946e3d6305e9550ba8cc1940f91"
}
