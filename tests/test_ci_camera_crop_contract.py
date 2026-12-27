"""Complementary numeric witness and independent, shared crop labels."""
import unittest
from ds.catalog_semantic_guards import _shot_facts
from ds.methods import render_method

class SharedCropFacts(unittest.TestCase):
    def test_equivalent_head_shoulder_aliases_do_not_add_a_face_crop(self):
        row={"status":"specified","value":{"shot":"头肩近景","description":"头肩特写；头肩近景"}}
        shots, _, _ = _shot_facts(row)
        self.assertEqual(set(shots),{"head_shoulders"})

    def test_head_shoulder_and_face_are_distinct(self):
        shots, _, _ = _shot_facts({"status":"specified","value":"头肩近景；面部特写"})
        self.assertEqual(set(shots),{"head_shoulders","head"})

    def test_registered_near_view_resolves_its_actual_visible_range(self):
        for variant, expected in (("头肩近景","head_shoulders"),("脸部特写","head"),("脸和一侧肩部","head")):
            with self.subTest(variant=variant):
                out=render_method("atl-02-d75a4d2a92ee",{"crop_variant":variant})
                row={"status":"specified","source":"method:atl-02-d75a4d2a92ee","value":out["instruction"]}
                shots, _, registered = _shot_facts(row)
                self.assertTrue(registered)
                self.assertEqual(set(shots),{expected})
