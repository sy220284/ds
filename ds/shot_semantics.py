"""Finite canonical classes for explicit current-shot declarations.

These exact aliases share the catalog and final goal guards' vocabulary.
They are not searched as substrings of descriptions or used to infer framing.
"""

TYPED_SHOTS = {
    "full_body": "full", "full-body": "full", "全身": "full", "全身人像": "full",
    "half_body": "half", "half-body": "half", "waist_up": "half", "半身": "half", "半身人像": "half", "上半身": "half",
    "three_quarter": "three_quarter", "three-quarter": "three_quarter", "七分身": "three_quarter", "膝上景": "three_quarter",
    "headshot": "head", "face_close_up": "head", "头肩近景": "head", "面部特写": "head", "脸部特写": "head",
}
