"""A confirmed style binding must not contradict exact authored camera/time facts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest



class StyleAuthorGuardTests(unittest.TestCase):
    def test_exact_registered_tokens_do_not_guess_positional_or_negated_prose(self):
        from ds.optics import explicit_pitch_conflict
        for angle,pitch,conflict in (
            (' 平视 ', -90,True),('机位平视',0,False),('仰拍',0,True),
            ('俯拍',-90,False),('机位顶视',0,True),('垂直仰拍',0,True),
            ('轻微俯拍',-90,True),('低机位',0,False),
            ('避免仰拍，保持原位置',0,False),('不是垂直俯拍',0,False),
            ({'vertical':'平视','horizontal':'斜侧'},-90,True),
        ):
            with self.subTest(angle=angle,pitch=pitch):
                self.assertEqual(explicit_pitch_conflict({'camera.angle':{'status':'specified','value':angle}},pitch),conflict)
        self.assertFalse(explicit_pitch_conflict({'camera.angle':{'status':'unknown','value':None}},-90))
