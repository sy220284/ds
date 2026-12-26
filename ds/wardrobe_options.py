"""Synthetic, optional wardrobe choices. No source identities or fixed outfit combinations."""
OPTIONS = []

def _add(identity, name, kinds, values, locations=None):
    row = {'id':identity,'name':name,'kinds':kinds,'values':values,'provenance':'synthetic'}
    if locations: row['locations']=locations
    OPTIONS.append(row)

for key, name, text, kinds in (
    ('denim','牛仔斜纹','牛仔织物：斜向纹路，接缝边缘略浅，弯折形成硬软交替的折脊',['garment','footwear']),
    ('corduroy','灯芯绒','灯芯绒：平行绒条与凹槽分明，转向时绒条明暗变化',['garment','footwear']),
    ('canvas','帆布','帆布：交错粗纱平纹，缝线周围有厚实叠边和短硬折',['garment','footwear']),
    ('seersucker','泡泡纱','泡泡纱：平纹与起皱带交替，细小起伏产生柔和阴影',['garment']),
    ('flannel','法兰绒','法兰绒：短而松的表面绒毛，织纹隐约，折处柔缓',['garment']),
    ('faux-shearling','人造羊羔绒','人造羊羔绒：细小卷绒聚簇，边沿可见绒层厚度',['garment']),
    ('cotton-satin','棉缎','棉缎：细密平滑的缎纹表面，宽而克制的反光带',['garment','footwear']),
    ('shoe-mesh','鞋面网布','鞋面网布：规则透孔与不透明承托层叠合，鞋沿包边连续',['footwear']),
    ('cable-knit','绞花针织','绞花针织：交叉线束浮起，纹路在伸展处展开，在弯曲处相互压缩',['garment','hosiery']),
    ('knit-jacquard','提花针织','提花针织：图案由不同色线圈构成，边缘随针圈呈阶梯，不是织锦浮纬',['garment','hosiery']),
):
    _add('fabric-'+key,name,kinds,{'material':text})

for key, name, dimension, text in (
    ('heart','心形领','collar','领缘呈浅心形弧线，前中心平顺衔接'),
    ('petal','花瓣领','collar','小片圆瓣沿领口相邻铺开，接缝可见'),
    ('one-shoulder','单肩领','collar','单肩斜向领线与单侧肩部承托形成明确结构'),
    ('stand','小立领','collar','窄小立领沿颈根立起，前口留出活动余量'),
    ('puff','泡泡袖','sleeve','袖山褶量外鼓，袖口收束形成短圆体积'),
    ('lantern','灯笼袖','sleeve','袖身宽松外鼓，袖口集中收束，肘处形成缓褶'),
    ('flutter','荷叶飞袖','sleeve','袖片轻薄外展，弧形边缘形成自然波折'),
    ('high','高腰线','waist','腰线位于自然腰上方，由接缝明确标定'),
    ('wrap','裹合腰','waist','前片交叠并由侧腰固定，受力褶向固定点汇聚'),
    ('suspender','背带腰','waist','双肩背带连接腰头，腰部扣合点可见'),
    ('pleated','规则褶裙','skirt','纵向褶线从腰部依次展开，行走时褶幅分离'),
    ('tiered','层接裙','skirt','横向分层接缝与各层微褶对应，体积逐层展开'),
    ('ruffle','荷叶裙边','hem','弧形裙边起伏，卷边厚度一致'),
    ('bias-overlap','斜裁交叠裙','skirt','斜向前片交叠，布纹随身体曲面弯转'),
    ('skort','裤裙结构','skirt','外层裙片包覆独立裤腿，侧面开口可见内层结构'),
    ('mamian','马面裙前片侧褶','skirt','前后裙门为平整片面，两侧褶片展开，腰头连接连续'),
    ('cargo','贴袋口袋','pocket','外贴立体袋与翻盖齐整，袋口折边和车线清楚'),
    ('drawcord','抽绳收束','closure','绳道沿开口贯通，绳端落点与收缩褶对应'),
    ('side-slit','侧开衩','hem','侧缝下段开放，边缘有连续折边和内层阴影'),
    ('front-slit','前开衩','hem','前中心开口沿缝线展开，行走时两侧片面分离'),
):
    prefix = {'collar':'collar','sleeve':'sleeve','waist':'waist'}.get(dimension,'detail')
    _add(prefix+'-'+key,name,['garment'],{'construction':{dimension:text}})

for key,name,text in (
    ('canvas-sneaker','帆布运动鞋','低帮帆布鞋：鞋面分片、系带孔和包胶底边清楚'),
    ('mary-jane','玛丽珍鞋','玛丽珍鞋：圆润鞋头，脚背横带连接侧面扣环'),
    ('single-strap','一字带鞋','一字带鞋：前掌单条横带，踝带贴合并连接扣件'),
    ('ballet-flat','芭蕾平底鞋','芭蕾平底鞋：浅鞋口与低平鞋底，鞋面柔软贴合'),
    ('sandal','搭带凉鞋','凉鞋：搭带与鞋底的连接点可见，趾部适量留空'),
    ('sport','运动鞋','运动鞋：鞋面网区与支撑片分区，鞋底有清晰分层'),
    ('hiking','徒步鞋','徒步鞋：厚实鞋头围片、系带钩和深沟底纹可见'),
    ('ankle-boot','短靴','短靴：靴筒至踝上，接缝和鞋底沿边连续'),
): _add('shoe-'+key,name,['footwear'],{'construction':{'shoe_type':text}})
for key,name,text in (
    ('invisible','隐形袜','袜口低于鞋口，仅在露出位置出现薄边'),
    ('ankle','短袜','袜口至脚踝附近，边口罗纹贴合'),
    ('crew','中筒袜','袜筒至小腿下段，袜口形成轻微接触阴影'),
    ('knee','及膝袜','袜口位于膝下，筒身随小腿外形平滑延伸'),
    ('over-knee','过膝袜','袜口位于膝上，弯膝处留有可见伸展褶'),
): _add('sock-'+key,name,['hosiery'],{'construction':{'sock_length':text}})
for key,name,dim,text in (
    ('toe-round','圆鞋头','toe','鞋头前缘平缓圆弧，趾部留有体积'),
    ('toe-square','方鞋头','toe','鞋头前缘略方，转角圆钝'),
    ('sole-rubber','橡胶底边','sole','橡胶底边哑面，浅沟纹在侧面连续'),
    ('lace','交叉系带','fastening','双侧鞋眼交叉穿带，结头与松紧方向合理'),
    ('buckle','侧扣','fastening','搭带穿过侧扣，孔眼与扣针接触明确'),
    ('shaft-mid','中筒靴筒','shaft','靴筒至小腿中段，踝部保留自然弯折余量'),
): _add('shoe-detail-'+key,name,['footwear'],{'construction':{dim:text}})
for key,name,values,locations in (
    ('ear-clip','耳夹',{'label':'小型耳夹','shape':'贴耳的短弧','attachment':'夹持耳垂外缘','contact':'耳垂与夹口接触处有细小阴影'},['left_ear','right_ear','both_ears']),
    ('ear-drop','垂坠耳饰',{'label':'短链垂坠耳饰','shape':'细链连接小片坠件','attachment':'耳针固定于耳垂','contact':'链条由固定点自然垂落'},['left_ear','right_ear','both_ears']),
    ('watch','手表',{'label':'手表','shape':'小圆表盘与窄表带','attachment':'表带绕腕扣合','contact':'表带贴腕，边缘有接触阴影'},['left_wrist','right_wrist']),
    ('hair-bow','发饰蝴蝶结',{'label':'发饰蝴蝶结','shape':'双侧布环与短飘尾','attachment':'发夹固定于发束','contact':'布结压在发束上，发丝不穿透'},['hair_left','hair_right','hair_back']),
    ('hair-pin','长发簪',{'label':'细长发簪','shape':'细杆带小型端饰','attachment':'簪杆穿过盘发的固定区','contact':'簪杆在发束中遮挡连续'},['hair_back','hair_left','hair_right']),
    ('brooch','胸针',{'label':'小型胸针','shape':'扁平几何片','attachment':'针扣固定衣料','contact':'衣料承托处略下垂'},['chest']),
    ('necklace','细链项链',{'label':'细链项链','shape':'细链中央连接小坠件','attachment':'链条环绕颈后扣合','contact':'链条随颈胸曲面贴合'},['neck']),
): _add('ornament-'+key,name,['accessory'],values,locations)
for key,name,prop,text in (
    ('brushed-silver','拉丝银色','finish','银色表面呈细密定向拉丝，属于表面外观而非基材证明'),
    ('enamel','珐琅涂饰','finish','局部珐琅涂层覆盖底托，边缘可见基材厚度'),
    ('tortoiseshell-pattern','玳瑁纹树脂','material','合成树脂呈琥珀色斑纹，非动物甲壳'),
    ('wood-toggle','角形木扣','material','木制角形扣件保留木纹，形状似角而非角质材料'),
): _add('ornament-material-'+key,name,['accessory'],{prop:text})

# Mature portrait choices: one independently declared item/property; never
# infer an historical era, location, precious-metal color or clothing fabric.
_add('cut-layered-ancient-drape','古风层叠垂坠衣装',['garment'],
     {'cut':'古风层叠衣装的可见内外层边缘错落清楚，衣片顺势自然垂坠，不改变已声明的具体部件轮廓'})
_add('collar-layered-drape','古风叠领：层缘与垂坠',['garment'],
     {'construction':{'collar':'可见叠领的内外领缘层次分明，层缘顺着领肩自然垂坠，交叠有真实遮挡'}})
_add('pattern-border-embroidery','既有边缘局部刺绣',['garment'],
     {'pattern':'入画的既有衣缘保留刺绣线迹与线束起伏，纹样随布面褶曲连续，不独立漂浮'})
_add('fold-response-fine-drape','层叠衣料的繁复垂褶',['garment'],
     {'fold_response':'可见多层衣料的褶量沿叠置和垂坠方向汇聚，细褶与主折分级，内外层边缘不互穿'})
_add('ornament-hair-decorative','精致装饰性发饰',['accessory'],
     {'label':'华丽精致发饰','attachment':'固定区与既有发束可靠衔接',
      'contact':'固定处保留配饰与发束真实遮挡，发丝不穿透固体构件'},
     ['hair_front','hair_left','hair_right','hair_back'])
_add('ornament-material-carved-metal','雕花金属基材',['accessory'],
     {'material':'金属基材上保留精巧雕花，凸起与刻槽各自连续，轮廓不软化成平面花纹'})
_add('ornament-detail-gem-tassel','宝石镶嵌与流苏',['accessory'],
     {'shape':'宝石嵌入可辨托座，流苏从既有固定点分束垂落，连接与遮挡连续'})
_add('ornament-finish-sharp-specular','锐利而克制的金属高光',['accessory'],
     {'finish':'受光金属棱线反射形成细而锐利的高光，凹槽与暗面仍有层次，非整片溢白'})
