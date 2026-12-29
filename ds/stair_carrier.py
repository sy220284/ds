"""Finite physical stair nouns shared by location, framing and light design.

A curved stair is a carrier for an arc, not proof of paired rails, a full
spiral, an aperture, or a particular material. A straight stair remains a
support surface. Consumers still require affirmative, physical source scope.
"""
CURVED_STAIRS = ("螺旋楼梯", "弧形楼梯", "旋转楼梯", "螺旋石阶", "旋转石阶", "弧形石阶", "旋梯")
CURVED_STAIR_PATTERN = "|".join(CURVED_STAIRS)
STAIR_PATTERN = CURVED_STAIR_PATTERN + "|楼梯|台阶|石阶"
STAIR_SUPPORT_PATTERN = r"(?:" + STAIR_PATTERN + r")(?:上|的梯段)"


def affirmative_stair(text, pattern=STAIR_PATTERN):
    # Imported lazily: the author domain consumes the same noun grammar.
    from .author_facts import scoped_matches
    return any(hit.state == "affirmed" for hit in scoped_matches(text, pattern, physical_owner=True))


def near_stair_camera_compatible(fields, *, allow_automatic=False):
    """Eligibility for the above-head oblique stair design, not all stairs.

    Low/torso/eye-relative height and downward optical rotation are independent
    and may coexist in a brief; that combination is not the specific higher
    stair-tread view. Do not infer a physical height from a numeric pitch or
    from an absolute height whose support/elevation is unknown.
    """
    from .optics import is_oblique_downward, numeric_pitch
    from .shot_semantics import camera_height
    angle = fields.get("camera.angle", {})
    value = angle.get("value") if angle.get("status") in ("specified","inherited","variable") else None
    height = camera_height(value)
    if isinstance(height,str) and height in ("低","腰","胸","眼","略低于腰","略高于眼"):
        return False
    return (is_oblique_downward(fields)
            or allow_automatic and value is None and numeric_pitch(fields) is None)
