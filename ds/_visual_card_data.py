"""Editorial cue summaries only; reference media is never bundled."""

_SINGLE = {"kind": "single_frame", "panel_count": 1, "rows": 1, "columns": 1, "panels": []}
_ATLAS = "atlas-solo-refined-v1"

CARDS = (
    {
        "id": "lighthouse-six-light",
        "title": "灯塔人像：六种可独立选用的光型",
        "source": {"catalog": "light-study-samples", "page": None, "description": "海边灯塔，六格人像光影对照"},
        "layout": {
            "kind": "comparison_panels",
            "panel_count": 6,
            "rows": 3,
            "columns": 2,
            "panels": [
                {"id": "daylight-fill", "cue": "左上：柔和日光使正面两眼与脸颊可读，背景仍有环境细节。"},
                {"id": "doorway-split", "cue": "右上：门侧窄光勾亮靠门一侧的脸与发丝，另一侧退入暗内景。"},
                {"id": "golden-edge", "cue": "左中：逆照亮发缘和肩线，正面仍有低反差的环境反光。"},
                {"id": "dusk-profile", "cue": "右中：亮地平线衬出暗侧脸，额鼻唇下颌连成清楚的外轮廓。"},
                {"id": "slatted-stripes", "cue": "左下：孔隙将光切成亮暗条带，带纹跨过脸并在背景延续。"},
                {"id": "warm-practical", "cue": "右下：画内灯邻近下脸和手，局部暖亮从冷蓝环境中分离。"},
            ],
        },
        "composition_cues": [
            "本张单图只选一种光型；取景让对应的受光部位和明暗边界看得清。",
            "根据当前场景保留人物辨识点和空间线索；用侧脸剪影时保护额、鼻、唇、下颌的外轮廓。",
        ],
        "lighting_cues": [
            "根据选定的光型写出入射方向、影子边缘、明暗分区或入画光源。",
            "有补光仍保留主光方向；侧脸剪影让脸部保持低亮度，背景衬出轮廓。",
        ],
        "locked_axes": {
            "subject_identity": "保留本张已指定的人物外形和发型。",
            "wardrobe_color": "保留已指定的服装和固有色；允许受光后出现合理色偏。",
            "selected_light": "锁定所选光型的光向与可见影调特征。",
        },
        "replaceable_slots": {
            "casting": "角色与服装按当前创作需求选择。",
            "location": "选择能合理提供该光型的场景；例如用单侧门洞形成分割光。",
            "pose": "保留已指定的姿态；若选择侧脸剪影，让脸转到外轮廓清晰的角度。",
            "practical_fixture": "按光型选择对应灯具或投影孔隙，让观众一眼读出光从哪来。",
        },
        "acceptance_cues": [
            "人物和服装辨识点在所选光线下依然可读。",
            "能指出所选光型的具体证据，例如正脸半调、门侧亮面、发肩描边、侧脸外形、条影或下方暖光。",
        ],
        "failure_cues": [
            "只做整体冷暖调色，丢失所选光型的入光方向和影子边缘。",
            "同时套用互斥光型，脸部和环境的亮暗位置不能对应到同一照明关系。",
        ],
    },
    {
        "id": "nested-arches",
        "title": "嵌套拱形与递远节奏",
        "source": {"catalog": _ATLAS, "page": 117, "description": "仰看玻璃顶，弧形钢梁沿中央顶脊层层缩小"},
        "layout": _SINGLE,
        "composition_cues": [
            "从连续跨拱下方仰取，沿顶脊布置贯穿中心的主轴。",
            "留住近拱两侧的对应拱脚和远端最小一跨，尺度逐级递减；灯具只能作点缀。",
        ],
        "lighting_cues": ["玻璃顶为亮底，结构为较暗的清晰轮廓；局部暖灯的高光不要盖过拱线。"],
        "locked_axes": {
            "common_spine": "各拱共享一条投影中轴，成对拱脚在该轴两侧有可比较的高度。",
            "depth_cadence": "近到远逐跨缩小，最小一跨在画内仍可辨认。",
        },
        "replaceable_slots": {
            "structure": "交通站厅、廊道或温室等能提供连续拱跨和明确轴线的空间。",
            "accent_fixture": "灯具、护栏和装饰可替换或删除，只留次要层级。",
        },
        "acceptance_cues": [
            "缩小后仍能沿顶脊从最大拱数到最小拱；相邻轮廓之间有清楚的间隔。",
            "两侧拱脚读起来成对，天光透亮但保有梁与玻璃的边线。",
        ],
        "failure_cues": [
            "末端被截掉或亮玻璃冲掉拱线，只剩大面积屋顶纹理。",
            "近远拱跨看起来一样大或两侧拱脚明显错位，各拱无法共用同一方向。",
        ],
    },
    {
        "id": "circular-frame-horizon",
        "title": "圆形内框与一条水平线",
        "source": {"catalog": _ATLAS, "page": 118, "description": "船舱圆窗内露出海平面，窗外冷光和舱内暖灯并存"},
        "layout": _SINGLE,
        "composition_cues": [
            "让较大的近处圆框围住远处视野；水平线穿过圆的内部，圆外保留前景边料。",
            "不必把圆放在画心；保护圆弧形状和框内上下两个色块的可读间距。",
        ],
        "lighting_cues": ["室内实景灯只勾出边框材质，远景光保留海天的层次；冷暖服务于内外分区。"],
        "locked_axes": {
            "interior_frame": "圆形有明确内外，圆框与远景归于同一个空间的单幅画面。",
            "horizon_relation": "连续的水平线位于可读的圆内部，不贴切点。",
        },
        "replaceable_slots": {
            "foreground_aperture": "船舱窗、圆形建筑开口或其他可辨的圆窗结构。",
            "distance_view": "海天线可以换为地平线或其他真实连续的远景水平分界。",
            "frame_material": "金属和暖灯可改，但近处框的厚度与层差保持。",
        },
        "acceptance_cues": [
            "第一眼读成同一处圆窗向外看，圆内地平线的上下仍各有可见景物。",
            "圆沿与远景不会粘连，近处框材质和远处空气感都可区分。",
        ],
        "failure_cues": [
            "水平线擦过圆的上缘或下缘，圆被误读为与景物无关的装饰。",
            "窗口被处理成另一个分格，前景与远景不再具有可解释的遮挡关系。",
        ],
    },
    {
        "id": "woodland-light-shafts",
        "title": "暗底承托的林间斜光",
        "source": {"catalog": _ATLAS, "page": 124, "description": "溪边人物被树林包围，斜光在暗树间掠过并照亮部分地物"},
        "layout": _SINGLE,
        "composition_cues": [
            "将暗树干组织成有疏有密的侧边层次，给斜向光路留一段可连续辨识的暗底。",
            "让地表受光点与斜向光路相接，主体靠近光路但不堵住最清楚的一段。",
        ],
        "lighting_cues": [
            "用侧逆光与薄空气层显出体积光；亮束有方向、有间隔而不是平均铺白。",
            "同一方向在地物和人物边缘留下呼应，只给暗面保留必要层次。",
        ],
        "locked_axes": {
            "shaft_contrast": "暗底能承托束形，束与束之间仍有深浅差。",
            "light_path": "入射方向、可见光束与地物受光位置能在一幅画中对上。",
        },
        "replaceable_slots": {
            "occluders": "林地树冠可替换为空间中确实存在的挡光结构，开口与束形要对应。",
            "subject": "可以换人物、动物或静物，保持它与光路的关系可读。",
            "ground": "溪流苔石可替换为有暗底并能保留受光接点的地物。",
        },
        "acceptance_cues": [
            "能看到倾斜同向的束、深树影和对应亮斑，前中后景各有层次。",
            "主体轮廓仍能从暗处分开，水面或石面高光没有取代光路。",
        ],
        "failure_cues": [
            "雾把整幅提成均匀浅灰，树干和光束的边界消失。",
            "亮束像悬贴在画面上，走向与树间开口、地面光斑或人物受光不一致。",
        ],
    },
    {
        "id": "warm-light-island",
        "title": "共享小面积暖光，冷环境退后",
        "source": {"catalog": _ATLAS, "page": 97, "description": "雪巷中提灯照亮人物和衣摆，远处街灯退入冷色环境"},
        "layout": _SINGLE,
        "composition_cues": [
            "把同一暖光覆盖的对象组织成一个紧凑阅读组，周围留出更大面积低亮度环境。",
            "远处灯点照顾纵深但不围出第二个同等响亮的暖区。",
        ],
        "lighting_cues": [
            "暖色主要属于局部实际照明而不是全图色调；冷背景保持自己的明度、色相和细节。",
            "多个对象在同一光池里应呈现可追溯到同一主光的亮面与阴影。",
        ],
        "locked_axes": {
            "warm_pool_hierarchy": "局部暖光是最有阅读价值的区域，范围小于冷暗背景。",
            "shared_source": "同一光池内所有被照对象必须能追溯到同一个主光。",
        },
        "replaceable_slots": {
            "subjects": "可换成单人或静物，局部暖光同时联系主体与近处环境。",
            "environment": "站台可换成街口、候车亭、门廊或其他有冷暗外域的地方。",
            "light_fixture": "光源可在画外或画内，仍须说明亮区的来源与边界。",
        },
        "acceptance_cues": [
            "即使忽略人物表情，暖区仍能把目标对象聚为一组。",
            "暖色越过主要对象后逐渐衰减；冷环境仍提供地点线索。",
        ],
        "failure_cues": [
            "整幅被统一染橙，或远景灯亮到出现与主体竞争的暖区。",
            "对象的亮面和阴影各指向不同光源，却被当成同一小片共享暖光。",
        ],
    },
    {
        "id": "side-backlit-steam",
        "title": "暗背景上的侧逆暖汽",
        "source": {"catalog": _ATLAS, "page": 138, "description": "热面在暗木桌上，细汽从碗口升起并渐渐散入暗背景"},
        "layout": _SINGLE,
        "composition_cues": [
            "近处容器交代汽的来处；蒸汽向上有伸展空间，主要段落叠在低亮度背景上。",
            "略俯让口沿和内容物同时可读；餐具或桌纹只承托，不穿过汽的关键边界。",
        ],
        "lighting_cues": [
            "用侧后光照出半透明汽丝，让亮背景错开关键蒸汽段。",
            "容器和桌面保留材质，主光的暖感可以留给桌面，不要把蒸汽涂成实心暖色。",
        ],
        "locked_axes": {
            "vapor_origin": "蒸汽能从热源表面连读到自由空间，离开后逐渐变薄变散。",
            "dark_steam_background": "最需要辨认的汽丝具有与暗底的局部亮度反差。",
        },
        "replaceable_slots": {
            "vessel_and_contents": "面碗可换茶杯、汤盆或其他有可信水汽来源的容器。",
            "supporting_materials": "桌面、器皿和配角道具可换；避开关键汽丝的背景即可。",
        },
        "acceptance_cues": [
            "能沿碗口读到几缕窄汽丝，越向上越疏而仍不遮住容器内容。",
            "汽丝、碗沿高光和背景物彼此可分，汽透明而有丝理。",
        ],
        "failure_cues": [
            "白色烟团遮满碗口，或汽体像从碗背后的墙上或桌上冒出。",
            "亮墙或亮窗落在汽丝后面，汽和背景合并，剩下的是均匀柔光。",
        ],
    },
)


def _spatial_card(card_id, title, page, description, *, composition, light, locks,
                  slots, acceptance, failures):
    return {
        "id": card_id,
        "title": title,
        "source": {"catalog": _ATLAS, "page": page, "description": description},
        "layout": _SINGLE,
        "composition_cues": composition,
        "lighting_cues": light,
        "locked_axes": locks,
        "replaceable_slots": slots,
        "acceptance_cues": acceptance,
        "failure_cues": failures,
    }


CARDS += (
    _spatial_card(
        "foreground-midground-background", "前中后景的交叠", 58,
        "虚化叶尖、清楚的登山者与远雪山，三层同时可见。",
        composition=["画边近物局部挡住中景外缘；主角再挡住远景的一部分。留出读脸或读动作所需的清楚区域。"],
        light=["保持主角和远景的局部反差差异，并让近景遮挡仍有自己的色而不被做成黑边。"],
        locks={"layer_order": "前景→主体→远景有连续的遮挡或清楚的界面，主体提供阅读重点。"},
        slots={"foreground": "草叶、栏杆、帘角等，只侵入画边。",
               "main_subject": "可用单人、动物、静物替换。", "distant_setting": "选择仍可指明地点的背景。"},
        acceptance=["缩略图能同时辨认三层。近物只盖住次要边缘，人物头轮廓和远山不发生粘连。"],
        failures=["近物遮住关键五官或道具；主背景被虚化成纯色，远景层失效。"],
    ),
    _spatial_card(
        "receding-scale-markers", "沿共同支撑面的尺度递减", 59,
        "行者沿同一上升山路，从前景的大身影缩为远处小标记。",
        composition=["选同类、近似实际大小的标记顺着同一路径排列；各自底部要与当地支撑面接触。"],
        light=["保留距离自然带来的对比衰减，但最远标记和所在路径仍需分开。"],
        locks={"shared_depth_axis": "标记共享连续路径或支撑面，投影大小随深度递减。",
               "comparable_scale": "要有共同的尺度参照，不能只靠混放大小不同的对象。"},
        slots={"markers": "可用相近高度的人、立柱、路灯或栅栏。", "path": "山路、步道或桥面都可。"},
        acceptance=["视线能沿路径逐一读出由大到小；即便远端标记很小，也落在同一合理支撑面。"],
        failures=["远端标记悬在路外、尺寸逆跳，或近端大物只是换成另一种尺寸却没有纵深。"],
    ),
    _spatial_card(
        "atmospheric-depth-gradient", "空气透视与逐层减反差", 60,
        "近山仍有深色树纹，几重远山隔雾变浅、变低反差。",
        composition=["将多条不完全平行的山脊轮廓在高度上错开；每层留出独立的边缘或谷间间隙。"],
        light=["由近到远减弱局部反差与边缘细节；远处天光可以暖，但不能给远山重新描硬边。"],
        locks={"depth_readability": "相邻轮廓能从反差与边缘清晰度推断远近。",
               "air_gradient": "雾层浓淡随空间变化，不是对全图统一泛白。"},
        slots={"layered_silhouettes": "远山可换成楼群、林缘、岛屿或临江的岸线。", "air_tint": "色温随场景。"},
        acceptance=["不靠色相也能读出近层最实、远层最软，且还能数出多个深度层。"],
        failures=["每条轮廓同黑同锐，变成剪纸叠层；或全图蒙一层等浓度白雾。"],
    ),
    _spatial_card(
        "occlusion-depth-order", "通过轮廓中断标明遮挡顺序", 61,
        "近处暗松枝遮住浅色坡面和远树，交点能分辨谁在前。",
        composition=["让前景实物真正跨过后方形体，交点上近物轮廓连续、远物轮廓被截断。",
                     "避开只擦边的相切；需要明确三个层次时安排两处可比交点。"],
        light=["前层轮廓和其后方交叉区域保有明度差；不能让抬暗部或雾化把交点吞没。"],
        locks={"contour_continuity": "遮挡者连续、被遮者在交点停下；同一对物体不无故换位。"},
        slots={"occluder": "松枝可换窗棂、管线或棚架。", "occluded": "坡面可换远树、建筑立面或人群。"},
        acceptance=["沿轮廓看能指出哪里线条被真正挡断、哪个对象更靠前。"],
        failures=["前后轮廓沿同一条边粘住；暗枝把整个后层盖掉，交点无法辨认。"],
    ),
    _spatial_card(
        "subject-luminance-separation", "以局部受光把主体从暗底分出来", 62,
        "林间人物面部与外侧发缘被照亮，身后的树群整体偏暗。",
        composition=["先让脸或关键动作落在偏暗的背景块前；保留周边有秩序的明暗，不把亮斑全挤在眼鼻。"],
        light=["依据背景局部明度布光，优先让主体脸面、相邻发缘与环境分开；体积光不是必需。"],
        locks={"local_luminance": "轮廓接界处的主次明度关系可读。",
               "feature_integrity": "需要读出的五官或动作不能被零碎高光打散。"},
        slots={"subject": "可为单个人，或换成轮廓需要读清的物体。", "dark_backdrop": "树群可换深墙体或背阴面。"},
        acceptance=["转为灰度仍看得出主体从暗背景分离，关键五官或动作没有被高光切碎。"],
        failures=["只用鲜亮服色、灰度中人与背景融为一体；或亮斑比眼神、动作更抢眼。"],
    ),
    _spatial_card(
        "receding-s-curve", "连续弯曲路径把视线送到远处", 63,
        "明河从画面下方转向数次，向远山谷口逐渐收窄。",
        composition=["画面下方安排较宽的入口；连续弯曲由近向远变窄，远端出路要能追到。",
                     "把两侧地貌作为弯道的支撑，别让裁切或前景反复打断主要路径。"],
        light=["维持路径与邻近地表的局部亮度差；最远段可变软，但不能在关键转折前消失。"],
        locks={"route_continuity": "视线可从近端顺过多个转折走到远端。",
               "path_taper": "宽度和相邻环境的空间尺度共同指向远方。"},
        slots={"route": "可用河道、盘山路、蜿蜒田埂或长廊。", "terminus": "可选可读的远端出口或定向地标。"},
        acceptance=["手指能沿一条连续动线从画底追到远端，近处大弯与远处小弯的层级可读。"],
        failures=["画边反复截断同一动线，宽度无缘由地增减，或出现多条无法选定的主路径。"],
    ),
    _spatial_card(
        "continuous-texture-gradient", "同一面纹理从粗间隔压到细密", 142,
        "广场砖缝近处疏大有表面细节，远处密成细线，通向远建筑。",
        composition=["用同一连续平面贯通画底和远处基座；重复纹理由近到远逐行压缩。"],
        light=["让近处接缝和表面起伏可见，远处保留纹理整体层次；亮区不能截成无信息条带。"],
        locks={"same_plane": "前后纹理归入同一平面和同一透视。",
               "monotonic_density": "重复单元投影尺寸与间隔向远处应连续缩小。"},
        slots={"ground_material": "可用条石、砖面、木板铺地或等间距栽种形成同类图案。",
               "far_anchor": "远端可以是低调建筑、路沿，或纹理自然收束点。"},
        acceptance=["一眼看出纹理间隔连续变化，近处看得见重复单位，远处压成细节带。"],
        failures=["同一尺寸贴图贯穿近远，或中间出现突变的纹理尺度和透视方向。"],
    ),
    _spatial_card(
        "ground-contact-shadow", "用贴地与离地的阴影区分受力", 154,
        "前鞋贴石路，后鞋抬跟，后跟与地面之间留出可见距离。",
        composition=["给实际接缝留足画面面积；若有抬起部位，让其与地面间的空隙清楚可见。"],
        light=["最紧的接触暗部贴在真实接触点；离地部位允许投影分离。各投影按同一主光方向解释。"],
        locks={"touch_point": "支撑点与接触暗部一致，不能把离地处做成接触。",
               "shadow_coherence": "主投影与接触阴影支持同一落地状态，不因加暗而打架。"},
        slots={"supported_object": "鞋可换轮子、家具腿或器物底部。", "ground": "换任何可见接触面的材质。"},
        acceptance=["盖住上半身也能从鞋底、空隙及影子辨出哪一处承重、哪一处抬起。"],
        failures=["两只鞋都像悬空，或人为一条黑描边让抬起后跟也看似贴地。"],
    ),
    _spatial_card(
        "small-subject-vast-setting", "大环境中保留一个小主体的方向", 143,
        "山雾和坡面占主要面积，一名远行者靠山径与雾的交界可辨。",
        composition=["让地貌占据画面的主要空间，把单个小主体落在路径或可辨的方向线附近；不要靠放大主体解读。"],
        light=["用主体与相邻雾或地表的局部差别保住轮廓；其余大区域保有原本的环境层次。"],
        locks={"landscape_dominance": "主体占比小，环境仍承担主要构图和情绪。",
               "direction_readability": "主体轮廓或相连路径能给出其朝向或行进方向。"},
        slots={"environment": "雾峰可换雪原、旷滩、峡湾或高架结构。", "subject": "可换单个行者、动物或交通工具。"},
        acceptance=["缩小仍能找到主体和去向，先感知空间规模，再读到它正在做什么。"],
        failures=["人太大变成环境肖像，或小到与岩石、树影混在一起；路径没有任何方向信息。"],
    ),
    _spatial_card(
        "near-prop-distant-setting", "不同高度留出近物与远景上下文", 83,
        "低处长椅与箱子完整可读，后方水面和站台，画面上部另有钟面锚点。",
        composition=["以低位近物触发阅读，后景从它上方和侧面露出。必要时加一个高位标记平衡低位近物。",
                     "高位标记不必处在最远处；它的空间层次与它的画面高度分开布置。"],
        light=["近物保留表面细节和体积，远景亮点保留环境层次但不可压过近物。"],
        locks={"near_and_far_legibility": "近物与远处地点线索能同时辨认；不挤在同一个投影位置。",
               "height_separation": "可见锚点在垂直方向错开，近物不会遮满远景观察窗。"},
        slots={"near_prop": "行李箱可换车票、伞或其他同场景物件。",
               "distant_setting": "站台可换旅店入口、码头或车站窗外。",
               "upper_anchor": "钟可换路牌，高位标记不是必填，但若保留需留出独立轮廓。"},
        acceptance=["低处近物、后景地点和可选上部标记互不糊在一起，都能指出自己在讲什么。"],
        failures=["近物挡住后方地点，或上部标记与远物粘边；把画面位置高误当成真实距离远。"],
    ),
)

# Single-frame relationships with observable checks; no new scene objects
# are introduced by browsing a card.
CARDS += (
    _spatial_card(
        "station-wide-portrait", "保住全身的广角环境肖像", 8,
        "站台两侧的边线延伸到人物身后，鞋下留有地面。",
        composition=["以人物为第一落点，借两侧既有边线交代地点。全身从头顶到鞋底完整入画。"],
        light=["让人物和紧邻背景的明暗错开，避免远端亮口抢走视线。"],
        locks={"body_clearance": "脚底接触面和头顶有余量。", "depth": "边线指向主体附近并避开脸。"},
        slots={"setting": "可用已有长廊、道路或站台。"},
        acceptance=["缩小仍能辨认动作和通道走向，脚下保留连续地面。"],
        failures=["只为容纳背景而缩小人物，或让广角边缘拉长头脸。"],
    ),
    _spatial_card(
        "vertical-overhead", "正上方垂直取景", 24,
        "视轴朝向地面，头肩遮住部分躯干。",
        composition=["先定位头肩的投影，再检查手脚在俯视方向上的遮挡。"],
        light=["用地面受光差异和接触影区分身体与支撑面。"],
        locks={"axis": "镜头垂直向下，远近独立选择。"},
        slots={"support": "任何已声明的水平支撑面。"},
        acceptance=["地面铺开，遮挡顺序能解释头肩与下肢的投影。"],
        failures=["改成远处斜俯，或者维持平视时的腿长与眼神。"],
    ),
    _spatial_card(
        "cast-shadow-band", "硬光投影落点", 39,
        "窗缝把光切成明暗条带，阴影贴合面部起伏。",
        composition=["先指定需要读清的部位，再移动光带边界避开它。"],
        light=["以已有缝隙遮挡定向硬光，亮带落在受光面，暗处保留材质。"],
        locks={"shadow_source": "遮挡物、入射方向和影边能相互解释。"},
        slots={"occluder": "用场景中已有的百叶、栏杆或窗框。"},
        acceptance=["沿面部或衣料起伏能读到光带形变。"],
        failures=["等宽条纹像贴纸一样跨过人物与背景。"],
    ),
    _spatial_card(
        "foreground-focus", "近物清晰与人物虚化", 67,
        "前景手持物边缘清楚，人物在后景虚化。",
        composition=["让近物避开眼部轮廓，保留手指与物件的接触点。"],
        light=["高光限于材质受光边，不让脸与物件同时争夺最高反差。"],
        locks={"focus_plane": "焦点留给前景物件，后方脸部可辨但柔化。"},
        slots={"object": "只选择已声明并有接触关系的近物。"},
        acceptance=["首先能辨认前景纹理，再读到人物。"],
        failures=["人眼锐利而物件边缘失焦，或前景遮住整个表情。"],
    ),
    _spatial_card(
        "profile-clearance", "侧脸轮廓与鼻尖净空", 311,
        "侧脸前方留出干净的天空，鼻唇轮廓清楚。",
        composition=["检查鼻尖、睫毛和下巴与画框及背景线的最小间隙。"],
        light=["以局部明暗差分开侧脸，不必整圈勾亮。"],
        locks={"profile": "主要侧脸轮廓与背景结构不相切。"},
        slots={"background": "已有的整块墙面、天空或暗底。"},
        acceptance=["缩小后依旧能从轮廓辨认人物朝向。"],
        failures=["水平线穿过鼻尖或下巴贴住画边。"],
    ),
)
