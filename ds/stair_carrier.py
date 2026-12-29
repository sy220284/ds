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
