"""Conservative model-facing projection of registered numeric method parameters.

The numeric source of truth is never mutated. Qualitative intervals below are
editorial intensity categories, not physical equivalences or technical standards.
Only a caller with independent authorization may soften exact authored values.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from typing import Any, Iterable, Literal, Mapping

from .core.domain_errors import OperationError
from .linked_method_contract import _matches
from .methods import MethodError, load_methods, render_method
from .post_method_contract import REGIONAL, require_post_region
from .semantic_parameter_catalog import NUMERIC_POLICY, RECIPE_FINGERPRINTS


ProjectionStatus = Literal["qualified", "literal_fallback"]


@lru_cache(maxsize=1)
def _methods() -> dict:
    # Private, immutable by convention; public reports copy all definitions.
    return load_methods()


def classify_numeric_parameter(method_id: str, parameter: str,
                               definition: dict | None = None) -> dict:
    method = _methods().get(method_id)
    policy = NUMERIC_POLICY.get(method_id, {}).get(parameter)
    if method and policy:
        current = method["params"].get(parameter)
        raw = json.dumps({"target": method["target"], "definition": current},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        digest = sha256(raw).hexdigest()
        if digest == policy[0] and (definition is None or definition == current):
            return {"status": "registered", "domain": policy[1], "treatment": policy[2],
                    "schema_sha256": digest}
    return {"status": "fallback", "domain": "unknown",
            "treatment": "minimal_numeric_fallback", "reason": "unregistered_or_changed_schema"}


def audit_numeric_parameters() -> dict:
    rows = []
    for identity, method in _methods().items():
        for key, definition in method["params"].items():
            if definition["type"] in {"integer", "number"}:
                rows.append({"method_id": identity, "parameter": key, "target": method["target"],
                             "definition": deepcopy(definition),
                             **classify_numeric_parameter(identity, key, definition)})
    registered = sum(row["status"] == "registered" for row in rows)
    return {"rows": rows, "registered": registered, "unclassified": len(rows)-registered}


def _band(value: float, a: float, b: float, labels: tuple[str, str, str]) -> str:
    return labels[0] if value < a else labels[1] if value < b else labels[2]


def _ev(value: float) -> str:
    """Magnitude only; direction remains in the enclosing role-specific clause."""
    return "极强烈" if abs(value) >= 4 else _band(abs(value), .75, 2, ("轻微", "明显", "强烈"))


def _pct(value: float) -> str:
    return "无覆盖" if value == 0 else "占主导的大范围" if value > 55 else _band(value, 15, 45, ("小范围", "局部可见", "较大范围"))


def _strength(value: float) -> str:
    return "不施加" if value == 0 else _band(value, 20, 60, ("轻微", "适度", "强烈"))


def _count(value: int) -> str:
    # Exact Chinese cardinal, not rounding. Current audited values are small.
    if not 0 <= value <= 99:
        return str(value)
    digits = "零一二三四五六七八九"
    if value < 10:
        return digits[value]
    q, r = divmod(value, 10)
    return (digits[q] if q > 1 else "") + "十" + (digits[r] if r else "")


def _soft(v: float) -> str:
    return _band(v, .1, .8, ("短暂", "可辨的一段", "较长时段"))


def _edge(v: float) -> str:
    return _band(v, 8, 20, ("狭窄", "适度宽", "宽幅"))


def _angle(v: float) -> str:
    return _band(v, 25, 60, ("靠近正面", "明显斜侧", "接近侧面"))


def _high(v: float) -> str:
    return _band(v, 20, 40, ("略高于", "高于", "明显高于"))


def _levels(v: float) -> str:
    return _band(v, 33, 66, ("偏暗", "中等", "偏亮"))


def _material(v: float) -> str:
    return _band(v, 1, 4, ("细微", "清楚", "明显"))


# Each entry is tied to an audited method, with role-sensitive formatting for
# every numeric parameter. Non-numeric slots are preserved unmodified.
_RECIPES: dict[str, tuple[str, dict[str, Any]]] = {
    "atl-05-c808a8a8d8cf": (
        "伦勃朗光：主灯置于{key_side}，{azimuth_deg}并{elevation_deg}双眼。鼻影与影侧颊部暗面相接，在远侧眼下留{triangle_pct}亮三角；其余影侧不补平。",
        {"azimuth_deg": _angle, "elevation_deg": _high, "triangle_pct": lambda v: _band(v, 22, 40, ("细小的", "清楚的小", "相对宽的"))}),
    "atl-05-6abebc6447ca": (
        "侧光分割：主灯位于{key_side}，{azimuth_deg}；同一受光层影侧较亮侧{shadow_drop_ev}退暗，亮暗在鼻梁、折面或柱面中央分界，{split_edge}，暗侧不被平填光抹平。",
        {"azimuth_deg": _angle, "shadow_drop_ev": _ev}),
    "atl-05-8da5252e6c84": (
        "逆光轮廓：背灯位于主体后方偏{back_side}，{back_angle_deg}。沿发丝、斜肩或物件边沿形成{edge_width}，正面补光比缘光{front_fill_ev}偏弱；亮边不连成大块溢白。",
        {"back_angle_deg": lambda v: _band(v, 130, 160, ("侧后方", "斜后方", "接近正后方")), "front_fill_ev": _ev}),
    "atl-05-64180b8145da": (
        "正面柔光：主光从相机一侧正面照向主体，{off_axis_deg}镜头轴，{height_deg}主体关注区；主体处可见{source_span_deg}的扩散面。主体表面的反光表现：{catchlight}；朝光面与转折处保留浅而宽的明暗过渡。",
        {"off_axis_deg": lambda v: _band(v, 8, 20, ("几乎贴合", "小幅偏离", "明显偏离")), "height_deg": _high, "source_span_deg": lambda v: _band(v, 25, 50, ("较窄", "较宽", "宽大"))}),
    "atl-05-1d520a8d7878": (
        "蝴蝶光：{light_shape}置于脸正中线上方，{elevation_deg}。鼻尖正下方留下{nose_shadow_pct}对称鼻影；下方反射补光比主光{fill_drop_ev}偏弱，仅提下巴阴影，两边颧骨仍对称显形。",
        {"elevation_deg": _high, "nose_shadow_pct": lambda v: _band(v, 25, 45, ("极短的", "短而清楚的", "较长的")), "fill_drop_ev": _ev}),
    "atl-05-4d25c7c404fb": (
        "低位实景光：可见的{visible_fixture}位于{source_side}，灯芯{below_subject_cm}低于主要照亮的脸或物体中心；亮斑从那里向上打，{falloff_profile}；鼻下、下巴或折边的投影跟随低位灯。",
        {"below_subject_cm": lambda v: _band(v, 20, 60, ("略", "明显", "大幅"))}),
    "atl-05-8ef63f2feb17": (
        "硬光投影：{source_span_deg}的表观小光源照到遮光物上；阴影投在{receiving_surface}，{cast_direction}，其长度{length_ratio}。投影边缘清楚，承影面纹理继续透出。",
        {"source_span_deg": lambda v: _band(v, 2, 5, ("极小", "很小", "较小")), "length_ratio": lambda v: "短于遮光物高度" if v < .85 else "接近遮光物高度" if v < 1.2 else "长于遮光物高度"}),
    "atl-05-e732d82bc90e": (
        "负补光：保持主光不变，在主体{blocked_side}放置{panel_width_cm}、{panel_distance_cm}的哑黑旗，挡掉该侧的环境反射，让同一材质两侧形成{target_drop_ev}亮度差。黑旗不露入画，不增加新高光。",
        {"panel_width_cm": lambda v: _band(v, 50, 100, ("较窄", "较宽", "宽大")), "panel_distance_cm": lambda v: _band(v, 30, 70, ("靠近主体", "离主体适中", "离主体较远")), "target_drop_ev": _ev}),
    "atl-05-e7e9ee49d08d": (
        "剪影：曝光优先顾及背景，背景比主体正面{background_delta_ev}偏亮，正面细节{shadow_detail}。把能读懂主体的{key_outline}置于明亮背景，轮廓内部不出现与背光不符的亮面。",
        {"background_delta_ev": _ev}),
    "atl-24-45661931616b": (
        "主补光关系：以{region}作亮度对照，主光侧比暗侧{separation}更亮；从{fill_from}给暗侧回填，保留{shadow_detail}，不额外画出一条补光硬影。",
        {"separation": _ev}),
    "atl-24-834333d32ac5": (
        "反射补光：{surface}仅明显影响{hit_zone}，暗部{lift}提亮，亮度和色偏向远端逐渐消失；{protect}保留原本色相。",
        {"lift": _ev}),
    "atl-24-cd2c94e41883": (
        "{caster}；{spread_direction}，投影物离受影面越来越远，影边由{contact_softness}过渡逐渐扩大为{distant_softness}过渡。影子沿同一光向变化，不整条等宽模糊。",
        {"contact_softness": _edge, "distant_softness": _edge}),
    "atl-23-805cfd83f42f": (
        "保留{subject}的正面光形与正常曝光；针对{hotspot}，{approach}，{reduce_ev}压低该背景亮点；不把主体的正面光一并压暗。",
        {"reduce_ev": _ev}),
    "atl-06-d3ccce0b5d3d": (
        "低饱和配色：主要环境色{scene_sat_limit_pct}，{exception_hue}作为例外，仅限{accent_area_pct}。主体与背景{separation}，不要统一压成无方向的灰雾。",
        {"scene_sat_limit_pct": lambda v: _band(v, 18, 40, ("极低饱和", "低饱和", "受控饱和")), "accent_area_pct": _pct}),
    "atl-06-5f3b9a77454d": (
        "冷暖对照：{warm_hue}主要留给{warm_position}，形成{warm_pct}暖色区；其外由{cool_hue}控制。相接处让照明、阴影或材质过渡说得通，重点附近不叠两个同时最亮的色块。",
        {"warm_pct": _pct}),
    "atl-06-ae49eeb600de": (
        "局部点色：大面积维持{base_hues}；{accent_hue}只在{accent_placement}形成{accent_area_pct}色点，收掉无关物件同色反光。先看到局部色点，再回到附近主体。",
        {"accent_area_pct": _pct}),
    "atl-06-13c4de06fe02": (
        "单色层次：保持{hue}单一色相，以暗部{dark_pct}、中调{mid_pct}、亮部{light_pct}三档相对明度拆开前景、主体与留白；改变深浅和色节，不添第二个抢眼色相。",
        {"dark_pct": _levels, "mid_pct": _levels, "light_pct": _levels}),
    "atl-06-b5a77a947e00": (
        "黑白明度：去掉可见色相，用暗区{black_pct}、主体{subject_pct}、亮区{white_pct}三档灰度区分{structure}，主角暗部和高光都保留必要过渡。",
        {"black_pct": _levels, "subject_pct": _levels, "white_pct": _levels}),
    "atl-06-8da9c16389c7": (
        "同时对比：两个邻接区域各放一块同样的{shared_patch}，各占{patch_area_pct}，大小、受光、材质一致。一块由{surround_a}环绕，另一块由{surround_b}环绕；色感差异依靠邻色，不更改测试块本身色值。",
        {"patch_area_pct": _pct}),
    "atl-07-118e4d7e0c71": (
        "皮肤透光：仅在{region}出现{edge_width_mm}透亮边缘，光从{light_side}的后方进入，亮区{translucent_tint}；保留毛孔、轮廓及其余皮肤光色，不把整张脸涂红。",
        {"edge_width_mm": _material}),
    "atl-07-2d8e9bd44287": (
        "透明玻璃：{thickness_mm}玻璃边沿保留{edge_tint}，透过玻璃辨认{background_detail}，且{refraction}；保留厚度变化的边缘及少量表面反射，中段不乳白化。",
        {"thickness_mm": lambda v: _band(v, 3, 9, ("薄", "有可辨厚度的", "厚"))}),
    "atl-07-414ec40d6fac": (
        "风化木纹：{surface_tone}木料纹理{grain_axis}，沟槽起伏{groove_depth_mm}；{weathering}与棱角、缝隙或受力位置对应。掠光照出细阴影，木纹沿木材连续走，不以均匀噪点冒充老化。",
        {"groove_depth_mm": _material}),
    "atl-07-51d9431de0bc": (
        "薄纱叠层：布面由{layer_count}层薄纱叠出，各层边线{stagger_cm}错开；单层呈{one_layer_transmission_pct}表现，重叠越多越能看出色密与轮廓变化。从{backlit_edge}打透光，纱纹若隐若现，底色不被纯白盖掉。",
        {"layer_count": _count, "stagger_cm": _material, "one_layer_transmission_pct": lambda v: _band(v, 35, 65, ("较弱透光", "中等透光", "高透光"))}),
    "atl-07-6f80759c986f": (
        "丝缎光泽：底色{fabric_color}，褶线{fold_flow}。主光{light_incidence_deg}布面，在转向光源的褶面形成{highlight_band}，背光褶底保留深而有色的底，不出现漆皮般满面白浆高光。",
        {"light_incidence_deg": lambda v: _band(v, 30, 65, ("近正向照射", "斜向照射", "近掠射"))}),
    "atl-07-7b1087dae1ae": (
        "针织绒感：{knit_pitch_mm}针目重复，{knit_direction}；{pile_mm}短绒在{key_side}掠光及轮廓处有细小亮毛，针目缝隙保留漫暗纹，细绒不糊成棉团。",
        {"knit_pitch_mm": lambda v: _band(v, 2, 5, ("细密", "清楚", "粗疏")), "pile_mm": _material}),
    "atl-07-8573f1f98cd8": (
        "湿润皮革：{wet_region}形成{wet_area_pct}湿润区，湿区变深并出现{highlight}；未湿区可辨{grain_type}，湿区不糊掉缝线折痕，避免塑料感。",
        {"wet_area_pct": _pct}),
    "atl-10-3282b86b994b": (
        "慢门柔化：机位保持静止，在{shutter}慢门期间把{flow}叠成{trail}，参照{fixed}边缘不跟着流动。",
        {"shutter": _soft}),
    "atl-10-3d74d23ceef5": (
        "旋转慢门：{anchor}稳定为旋转中心，在{shutter}慢门期间沿{direction}{roll}绕光轴扫动，使画边运动线形成切向圆弧。",
        {"shutter": _soft, "roll": lambda v: _band(v, 8, 25, ("小幅", "明显", "大幅"))}),
    "atl-10-41f985967b2d": (
        "静中有动：{fixed}稳定在原处，以{shutter}慢门重叠从{direction}掠过的{moving}；重影不堵住静态主体。",
        {"shutter": _soft}),
    "atl-10-8f93374b2b40": (
        "长曝光光轨：固定取景，在{shutter}曝光内累积{emitters}在{path}形成的连续亮线；{landmark}保持直立和锐利。",
        {"shutter": _soft}),
    "atl-10-9da784553e1d": (
        "高速凝固：以{speed}快门冻结{phase}在{zone}；{tip}应有锐利独立轮廓而非拖尾。",
        {"speed": lambda v: _band(v, 800, 2400, ("较快", "高速", "极高速"))}),
    "atl-10-9ffa86958298": (
        "频闪分解：单画面累计{count}个{moving_part}清晰位置，以{gap}时间间隔等距采样；{fixed}在整段曝光中不位移。",
        {"count": _count, "gap": lambda v: _band(v, 60, 180, ("紧密", "适中", "较疏"))}),
    "atl-10-ba97a56853b5": (
        "后帘同步：在{shutter}慢门中记录{subject}沿{direction}的余迹，临近曝光结束的一次闪光锁住{end_anchor}；光尾位于最终位置后方。",
        {"shutter": _soft}),
    "atl-10-fea310b59005": (
        "横向追拍：用{speed}快门随{subject}沿{direction}转动取景，{anchor}保持相对清楚，背景被拉成与运动一致的横向条带。",
        {"speed": lambda v: _band(v, 40, 100, ("偏慢", "适度偏慢", "较快"))}),
    "atl-15-51dd05a9d11a": (
        "随动与滞后：躯干处于{motion}，{element}相对附着点的运动方向{angle}滞后，形成自然弧线；附着处贴合身体，末端受重力回落。",
        {"angle": lambda v: _band(v, 12, 30, ("轻微", "可辨地", "明显"))}),
    "atl-15-8f455264550e": (
        "预备动作：定格在{intent}的一瞬，重心相对自然站姿{lower}下沉；支撑脚已发力而主动作未完成，视线先确认{gaze}，另一侧手臂保留平衡空间。",
        {"lower": lambda v: _band(v, 6, 13, ("稍", "适度", "明显"))}),
    "atl-15-cb4cb8001760": (
        "对立式站姿：{support}{load}承重，另一脚轻触地面并松开膝盖；肩线与骨盆{twist}反向错转，头颈自然回正。",
        {"load": lambda v: _band(v, 65, 82, ("略多", "主要", "几乎独自")), "twist": lambda v: _band(v, 9, 23, ("轻微", "可辨地", "明显"))}),
    "atl-21-03525b87cb96": (
        "屈膝半蹲：两脚掌接地，{squat_depth}，躯干{torso_pitch_deg}以平衡重心；{knees}。{rest_hand}，双肩不随膝盖抬起。",
        {"torso_pitch_deg": lambda v: _band(v, 12, 26, ("稍向前倾", "自然前倾", "明显前倾"))}),
    "atl-21-160fed5e154c": (
        "单侧倚墙分脚：{wall_contact}作为侧面接触，{front_foot}{offset_cm}向前错开、膝盖放松；主要重量仍由另一脚与贴墙接触共同承担。手部只取轻微落点，{hand_rest}；保留腋下小空隙，双肩不全摊在墙上。",
        {"offset_cm": lambda v: _band(v, 12, 30, ("稍", "自然地", "明显"))}),
    "atl-21-65080a47f582": (
        "椅背承托的深坐：臀部{seat_offset_cm}坐面后缘，{back_contact}得到靠背承托；{feet}。{forearm}，颈部不前顶，肩线放松但身体不塌进靠背。",
        {"seat_offset_cm": lambda v: _band(v, 4, 11, ("紧邻", "略离", "明显离开"))}),
    "atl-21-7c38139f1f50": (
        "高低台阶停站：静立在存在{rise_cm}高差的两级台阶，{upper_foot}完整落在上一级，另一脚留在下一级；{load_mode}。{torso}，高低脚分别压在真实踏面上。",
        {"rise_cm": lambda v: _band(v, 12, 23, ("较低的", "清楚的", "较大的"))}),
    "atl-21-7d6f14ef8165": (
        "地面折腿侧坐：{fold_side}，支撑掌心{palm_offset_cm}臀部；主要重量仍压在臀侧和折起的腿上。{upper_body}，{free_hand}；受压衣料表现与地面的接触。",
        {"palm_offset_cm": lambda v: _band(v, 16, 32, ("近贴", "适度离开", "较远地撑离"))}),
    "atl-21-ad5e11d6c7f6": (
        "台阶错层坐姿：坐骨落在台阶外侧平面，抬高{raised_knee}并让该脚踩在较高踏面，与另一脚形成{foot_height_cm}高差；低处腿{lower_leg}。{hand_rest}，高低两侧衣摆沿大腿形成不同折线。",
        {"foot_height_cm": lambda v: _band(v, 13, 25, ("较小的", "可辨的", "较大的"))}),
    "atl-21-ed273f18e9e6": (
        "手入衣袋的放松站姿：两脚内缘{foot_span_cm}分开，{hip_shift}；{pocket_mode}。手在袋口使衣料随指尖轻凹，前臂斜线不平贴躯干，双肩不因插袋而齐耸。",
        {"foot_span_cm": lambda v: _band(v, 12, 24, ("稍", "自然地", "明显"))}),
    "atl-21-efafee3c58cf": (
        "椅缘斜坐：坐骨压在椅面前段，骨盆从椅正前方{angle_deg}转向侧面；{forward_foot}略向前，另一鞋底留在膝下踩稳。{rest}，{upper_body}；两膝走势跟随骨盆，不让衣摆浮离椅面。",
        {"angle_deg": lambda v: _band(v, 20, 36, ("小幅", "明显地", "较大幅度"))}),
    "atl-17-314529bdb61a": (
        "表情错拍：{trigger}之后两个不同反应阶段同框：当前主体{own_stage}；同伴{partner_actor}（{partner}）{partner_stage}。两人{stage_shift}错开，眉峰、眼睑、嘴角依各自阶段呈现，注意力仍由同一件事触发。",
        {"stage_shift": lambda v: _band(v, .2, .6, ("瞬息", "短暂", "清楚地"))}),
    "atl-17-593af56a534d": (
        "眼先头后：目光已经移开而头尚未转到位。相对上一刻，头{head_yaw}往{direction}转，视轴已{eye_yaw}转向同侧，瞳孔明确落在{target}，肩线保持原朝向。",
        {"head_yaw": lambda v: _band(v, 10, 25, ("略", "小幅", "明显")), "eye_yaw": lambda v: _band(v, 10, 25, ("略", "小幅", "明显"))}),
    "atl-17-e21e03f2006b": (
        "笑意消退：嘴角只保留{residue}的原笑意，{release_side}；{eye_change}。面颊逐渐松开，下颌不绷紧。",
        {"residue": lambda v: _band(v, 20, 50, ("极淡", "少量", "明显残余"))}),
    "atl-24-41addcea8244": (
        "眼神光：两眼各由同一{shape}在{position}形成主光斑，{footprint}；顺着眼球弧度和眼睑自然遮挡。{secondary}，不画成等亮星点。",
        {"footprint":lambda v: _band(v,12,25,("细小点状","小而清晰，保留虹膜纹理","较宽但仍保留虹膜纹理")),
         "secondary":lambda v: "不添加次光斑" if v==0 else "仅保留"+_count(v)+"个明显更弱的次光斑"}),
    "atl-20-06bff2374ae9": (
        "双重曝光：{base}作为第一眼可认的主图，叠入{overlay}为第二层；第二层视觉权重{strength}，{mask}，并且{blend}。第二层不在关键外缘制造重复主体轮廓。",
        {"strength": lambda v: _band(v, 20, 45, ("极轻", "次要但可辨", "较明显"))}),
    "atl-20-0d8dc5c6e0fb": (
        "曝光融合：以同机位基准曝光为主，{highlight_region}取{highlight_ev}减曝的较暗帧保留高光，{shadow_region}取{shadow_ev}增曝的较亮帧恢复细节。融合带{feather}，运动对象只留基准帧一次。高光暗部仍有真实亮差，不平均拉平。",
        {"highlight_ev": _ev, "shadow_ev": _ev, "feather": _edge}),
    "atl-20-9a2668c6bb56": (
        "局部加深减淡：仅{lift_region}作{lift_ev}提亮，{shade_region}作{shade_ev}压暗；遮罩过渡{feather}，保留原有光向、孔纹和中间色，其余区域维持基准明暗。",
        {"lift_ev": _ev, "shade_ev": _ev, "feather": _edge}),
    "ds-aesthetic-black-white-points": (
        "黑白场：黑位落在{black}，白位落在{white}；主体中间调{mid_pct}。两端之间保留连续过渡，不用剪切式死黑和爆白代替光比。",
        {"mid_pct": _levels}),
    "ds-aesthetic-colour-treatment": (
        "整体调色与物色保护：采用{treatment}，调色幅度{strength_pct}；优先保护{protect}，不同材质的反光透光差异仍随光向变化，不用统一色罩覆盖全幅。",
        {"strength_pct": _strength}),
    "ds-aesthetic-tonal-scale": (
        "九段影调定位：整体采用{scale}服务{subject}；暗部细节{shadow_detail}，黑场亮场都有明确边界，不把反差当曝光错误。",
        {"shadow_detail": lambda v: "不可见" if v == 0 else _band(v, 3, 7, ("少量可见", "部分可辨", "充分可见"))}),
    "ds-impact-cold-warm-collision": (
        "冷暖区域对撞：以{cold}和{warm}形成两组明确色区，暖色区{warm_pct}；交界沿{boundary}发生，保留交界混合色及物色，不当作左右两半滤镜。",
        {"warm_pct": _pct}),
    "ds-impact-one-anomaly": (
        "单一超现实异常：保持{normal}，仅让{anomaly}偏离日常，正常视觉信息占{normal_pct}；用{evidence}把异常留在同一物理画面，其他物件、人物和光向不随机变异。",
        {"normal_pct": lambda v: _band(v, 50, 80, ("相当范围", "主要部分", "绝大部分"))}),
    "ds-impact-single-source-chamber": (
        "单光源密室揭示：唯一主光来自{source}，主要亮区只占{lit_pct}，集中揭示{focus}；暗部隐约交代{boundary}，不补无来源的均匀环境光，不切成无关光斑。",
        {"lit_pct": _pct}),
    "ds-impact-volumetric-cathedral": (
        "体积光与空气尺度：来自{source}的方向光穿过{medium}，呈{density_pct}浓度，在{receiver}留下连续亮路及落点；光束外保留较清空气和暗部层次，不以全幅白雾覆盖空间。",
        {"density_pct": lambda v: _band(v, 15, 45, ("轻薄", "可辨", "浓厚"))}),
    "ds-post-film-edge-leak": (
        "局部成像漏光：{region}，色倾向{tint}，由画边{width_pct}侵入，{strength}。只在非主体空隙施加柔和渐退的不规则曝光痕迹，不增加现场灯具、光位或反光；面部、眼睛、关键手势及必保轮廓不覆盖，空隙不足则收缩。",
        {"width_pct": _edge}),
    "ds-post-local-colour-mist": (
        "局部彩雾叠景：{region}，色倾向{tint}，{veil_pct}覆盖，{density}。雾色从所选空隙向外渐退，仅为成像观感，不新增物理烟雾、灯具或染色光；保持脸部肤色、双眼及关键接触细节清楚，未指定区域不染色。",
        {"veil_pct": _pct}),
    "ds-post-retro-edge-falloff": (
        "复古成像边缘衰减：{falloff}，由画边向内的{band_pct}渐变带，{color_shift}。边界平滑而非硬圆框；必保主体及关键物证即使在画边也不压黑，局部色偏不改肤色和物体本色。颗粒、晕光、漏光独立，不自动叠加。",
        {"band_pct": _edge}),
}


def recommendation_replay_parameters(identity: str, witness: dict, *, bundle: bool = False) -> dict:
    """Complete witness remains displayed; replay preserves numeric default provenance."""
    values=deepcopy(witness["parameters"])
    recipe=_RECIPES.get(identity)
    if not recipe:
        return values
    method=_methods().get(identity)
    if not method:
        return values
    origins=witness.get("sources",{})
    explicit={key:value for key,value in values.items()
              if not (key in recipe[1] and origins.get(key)=="catalog_default"
                      and classify_numeric_parameter(identity,key)["treatment"] in {"qualified_term","verbal_exact_count"}
                      and value==method["params"][key]["default"])}
    try:
        replay=render_method(identity,explicit,bundle=bundle)
    except MethodError:
        return values
    return explicit if replay["parameters"]==values else values


def _fallback(instruction: str, parameters: dict, reason: str, trace: list | None = None) -> dict:
    return {"status": "literal_fallback", "instruction": instruction, "parameters": deepcopy(parameters),
            "reason": reason, "trace": [{**row, "action": "retain_exact"} for row in (trace or [])]}


def project_registered_method(rendered: dict, *, source_instruction: str,
                              soft_parameters: Iterable[str] = (),
                              parameter_sources: Mapping[str, str] | None = None) -> dict:
    """Project only complete, exact registered method evidence. Never rewrite raw prose."""
    identity = rendered.get("id")
    values = rendered.get("parameters")
    if not isinstance(identity, str) or not isinstance(values, dict):
        return _fallback(source_instruction, {}, "missing_method_evidence")
    recipe = _RECIPES.get(identity)
    try:
        canonical = render_method(identity, values)
    except MethodError:
        return _fallback(source_instruction, values, "invalid_method_evidence")
    if source_instruction != canonical["instruction"] or any(
        canonical.get(key) != rendered.get(key) for key in ("target", "parameters", "instruction", "writes")
    ):
        return _fallback(source_instruction, values, "not_exact_method_evidence")
    method = _methods()[identity]
    trace = [{"parameter": key, "value": value,
              "definition": deepcopy(method["params"][key]),
              **classify_numeric_parameter(identity, key)}
             for key, value in values.items()
             if method["params"][key]["type"] in {"integer", "number"}]
    if not recipe or not trace:
        return _fallback(source_instruction, values, "no_qualified_recipe", trace)
    current_digest = sha256(json.dumps(method, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    if current_digest != RECIPE_FINGERPRINTS.get(identity):
        return _fallback(source_instruction, values, "changed_method_definition", trace)
    fmt, functions = recipe
    soft = set(soft_parameters)
    # A trusted selection receipt can authorize catalog defaults without
    # manual soft flags. Equality to a default alone is not provenance.
    for key, source in (parameter_sources or {}).items():
        if key not in values:
            continue
        if source in {"catalog_default", "bundle_default"} and values[key] == method["params"][key]["default"]:
            soft.add(key)
        else:
            soft.discard(key)  # explicit, unknown, or inconsistent receipt
    # Same region admission as method apply. A catalog/example region is
    # not author binding, even when its rendered string names a valid region.
    if identity in REGIONAL:
        bound = ({"region": values.get("region")}
                 if (parameter_sources or {}).get("region") == "explicit" else None)
        try:
            require_post_region(canonical, bound)
        except OperationError:
            return _fallback(source_instruction, values, "unbound_region", trace)
    # Zero is exact, not a soft intensity band. Negate the requested effect
    # rather than emit an affirmative treatment followed by "不施加".
    if (identity == "ds-aesthetic-colour-treatment" and values.get("strength_pct") == 0
            and all(row["status"] == "registered" for row in trace)):
        description = (f"整体调色与物色保护：不施加指定的整体调色（{values['treatment']}）；"
                       f"优先保护{values['protect']}，不同材质的反光透光差异仍随光向变化，"
                       "不使用统一色罩覆盖全幅。")
        return {"status": "qualified", "instruction": description, "parameters": deepcopy(values),
                "trace": [{**row, "action": "verbal_exact", "term": "不施加",
                           "parameter_source": (parameter_sources or {}).get(row["parameter"], "source_exact_zero")}
                          for row in trace]}
    if any(row["status"] != "registered" or row["parameter"] not in functions for row in trace):
        return _fallback(source_instruction, values, "hard_or_unqualified_parameter", trace)
    hard={row["parameter"] for row in trace if row["treatment"]!="verbal_exact_count" and row["parameter"] not in soft}
    # A mixed exact/qualitative catchlight has a dedicated exact width role;
    # never force an explicit percentage into an editorial intensity band.
    # Other recipes keep their conservative full-literal fallback.
    if hard and not (identity=="atl-24-41addcea8244" and hard=={"footprint"}):
        return _fallback(source_instruction, values, "hard_or_unqualified_parameter", trace)
    if identity == "atl-06-d3ccce0b5d3d" and values.get("accent_area_pct") == 0:
        return _fallback(source_instruction, values, "zero_accent_preserved", trace)
    if identity == "atl-17-593af56a534d" and values.get("head_yaw") == 0:
        return _fallback(source_instruction, values, "zero_head_rotation_preserved", trace)
    if identity == "atl-05-64180b8145da" and values.get("height_deg") == 0:
        return _fallback(source_instruction, values, "zero_light_height_preserved", trace)
    if identity in {"atl-06-13c4de06fe02", "atl-06-b5a77a947e00"}:
        keys = ("dark_pct", "mid_pct", "light_pct") if identity.startswith("atl-06-13") else ("black_pct", "subject_pct", "white_pct")
        if len({_levels(values[k]) for k in keys}) != 3:
            return _fallback(source_instruction, values, "indistinct_tonal_bands", trace)
    if identity=="atl-24-cd2c94e41883" and (values["contact_softness"]>=values["distant_softness"]
            or _edge(values["contact_softness"])==_edge(values["distant_softness"])):
        return _fallback(source_instruction,values,"indistinct_shadow_edge_progression",trace)
    converted = {key: functions[key](value) if key in functions else value for key, value in values.items()}
    if identity=="atl-24-41addcea8244" and "footprint" in hard:
        converted["footprint"]=f"宽约虹膜直径的{values['footprint']}%"
    description = fmt.format(**converted)
    return {"status": "qualified", "instruction": description, "parameters": deepcopy(values),
            "trace": [{**row, "action": "retain_exact" if row["parameter"] in hard else "verbal_exact" if row["treatment"] == "verbal_exact_count" else "qualified",
                       "term": converted[row["parameter"]],
                       "parameter_source": (parameter_sources or {}).get(row["parameter"], "caller_authorized" if row["parameter"] in soft else "exact_cardinality")} for row in trace]}


def project_registered_field(entry: dict, *, expected_target: str,
                             soft_parameters: Iterable[str] = (),
                             parameter_sources: Mapping[str, str] | None = None) -> dict:
    """Accept only one explicit method provenance and one full canonical clause."""
    value = entry.get("value")
    text = value if isinstance(value, str) else value.get("description", "") if isinstance(value, dict) else ""
    if not isinstance(text, str):
        text = ""
    source = entry.get("source")
    if not isinstance(source, str) or not source.startswith("method:") or entry.get("status") not in {"specified", "inherited", "variable"}:
        return _fallback(text, {}, "missing_method_provenance")
    identity = source.removeprefix("method:")
    method = _methods().get(identity)
    target_parts = expected_target.split(".")
    target = ("subjects.{subject}." + target_parts[-1]
              if len(target_parts) == 3 and target_parts[0] == "subjects" else expected_target)
    if method is None or method["target"] != target:
        return _fallback(text, {}, "unknown_method_or_wrong_target")
    matches, complete = _matches(identity, text, parameters=True)
    if not complete or len(matches) != 1 or matches[0][:2] != (0, len(text)):
        return _fallback(text, {}, "ambiguous_or_noncanonical_method_text")
    rendered = render_method(identity, matches[0][2])
    locked = entry.get("locked")
    sources = ({key: "locked" if source in {"catalog_default", "bundle_default"} else source
                for key, source in (parameter_sources or {}).items()}
               if locked else parameter_sources)
    return project_registered_method(rendered, source_instruction=text,
                                     soft_parameters=() if locked else soft_parameters,
                                     parameter_sources=sources)
