import unittest
from ds.assets import load_asset_catalog

class ContentPresetRetirement(unittest.TestCase):
    def test_no_prepackaged_content_combinations(self):
        catalog=load_asset_catalog()
        ids={row["id"] for row in catalog["presets"]}
        self.assertFalse({x for x in ids if x.startswith("preset-phys-")})
        self.assertFalse(ids & {"portrait-direct-selfie","portrait-direct-selfie-wide-look",
            "portrait-front-selfie-reflected-phone","portrait-mirror-selfie-visible-phone",
            "portrait-mirror-selfie-cropped-phone","portrait-two-person-handoff"})
        atoms={row["id"] for row in catalog["assets"]}
        self.assertTrue({"angle-selfie-direct-front","frame-selfie-direct-no-phone",
            "phys-pupil-mid-balanced", "frame-handoff-shared-light"} <= atoms)
