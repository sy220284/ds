"""Editorial cue summaries only; reference media is never bundled."""

_SINGLE = {"kind": "single_frame", "panel_count": 1, "rows": 1, "columns": 1, "panels": []}
_ATLAS = "atlas-duo-single-refined"

CARDS = (
    {
        "id": "lighthouse-six-light",
        "title": "同角色、六种光的对照组图",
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
            "六张分别成像，按三行两列组版；紧景主体位置和占比保持同一量级。",
            "人物识别点贯穿全组，地标或同一空间的线索支持视觉归属；侧影格优先保护外轮廓。",
        ],
        "lighting_cues": [
            "对照主要看光的入射方向、边缘形态、明暗分区和光源是否入画，不能只换色。",
            "有补光的画面仍保留光向；剪影格把低亮度留给脸内，把最亮处留给背景。",
        ],
        "locked_axes": {
            "cross_panel_identity": "每次应用自行指定角色，六格保持与该角色一致的可辨识外形和发型。",
            "cross_panel_wardrobe": "该组内维持原有穿着及颜色锚点，灯色可以改变其受光表现。",
            "lighting_roles": "六格分别有可辨别的光向、剪影、边缘或投影特点。",
            "comparison_grid": "三行两列，顺序固定，每个位置是一张独立图。",
        },
        "replaceable_slots": {
            "casting": "可换成新角色和服装，换定后整组保持。",
            "location": "可换为有室内外过渡且能支持多种自然和实景光的同一地点。",
            "pose": "正常对照尽量保留同一姿态；为读出剪影可以适度转为侧面。",
            "practical_fixture": "灯具和投影孔隙的造型可改，仍须能读出光由何处来。",
        },
        "acceptance_cues": [
            "遮去地标仍看得出是同一角色、同套衣服；明暗差异不会被换人或换造型冒充。",
            "能逐格指出不同的可见光学证据：正脸半调、门框侧亮、发肩描边、侧脸外形、条影及下方局部暖光。",
        ],
        "failure_cues": [
            "六格只换冷暖滤镜，脸部和背景的亮暗位置及边缘形态没有变化。",
            "共享通栏背景、内框或切图误把单幅当作六格；角色外形或服装在无关格漂移。",
        ],
    },
    {
        "id": "nested-arches",
        "title": "嵌套拱形与递远节奏",
        "source": {"catalog": _ATLAS, "page": 49, "description": "仰看玻璃顶，弧形钢梁沿中央顶脊层层缩小"},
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
        "source": {"catalog": _ATLAS, "page": 50, "description": "船舱圆窗内露出海平面，窗外冷光和舱内暖灯并存"},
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
        "source": {"catalog": _ATLAS, "page": 73, "description": "溪边人物被树林包围，斜光在暗树间掠过并照亮部分地物"},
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
        "source": {"catalog": _ATLAS, "page": 85, "description": "夜间长椅的两个人共享局部暖光，周围环境偏暗冷"},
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
            "subjects": "人数不作模板；可换成单人、物体或多个需被归组的对象。",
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
        "source": {"catalog": _ATLAS, "page": 97, "description": "热面在暗木桌上，细汽从碗口升起并渐渐散入暗背景"},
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
