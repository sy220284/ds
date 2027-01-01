import json, pathlib, tempfile, unittest, struct
from pilot_review import inspect_manifest, blind_pairs, summarize_judgments, ratio_error, geometry_observation

def png(path, w=941, h=1672):
    # A real PNG header is enough for size inspection, not image validity.
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+struct.pack('>I',13)+b'IHDR'+struct.pack('>II',w,h)+b'\x08\x02\x00\x00\x00')

class TestPilotReview(unittest.TestCase):
    def test_size(self):
        self.assertLess(ratio_error(941,1672,'9:16'),.001)
        self.assertGreater(ratio_error(981,1602,'9:16'),.05)
    def test_manifest_includes_failed_and_bad_ratio(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td);png(p/'a.png');png(p/'b.png',981,1602)
            records=[{'arm':'baseline','rep':1,'path':'a.png','status':'generated','prompt':'baseline'},
                     {'arm':'ds','rep':1,'path':'b.png','status':'generated','prompt':'ds'},
                     {'arm':'baseline','rep':2,'path':None,'status':'failed','error':'quota','prompt':'baseline'},
                     {'arm':'ds','rep':2,'path':None,'status':'failed','error':'quota','prompt':'ds'}]
            (p/'manifest.json').write_text(json.dumps({'briefs':[{'id':'X','category':'portrait','aspect_ratio':'9:16','brief':'same', 'samples':records}]}))
            rows=inspect_manifest(p/'manifest.json')
            self.assertEqual(len(rows),4)
            self.assertEqual([r['ratio_pass'] for r in rows],[True,False,None,None])
            pairs,key=blind_pairs(rows,seed=17)
            self.assertEqual(len(pairs),1)
            self.assertEqual(set(pairs[0]),{'id','brief','aspect_ratio','left','right'})
            self.assertNotIn('arm',str(pairs))
            self.assertEqual(len(key),1)
            records.pop()
            (p/'manifest.json').write_text(json.dumps({'briefs':[{'id':'X','category':'portrait','aspect_ratio':'9:16','brief':'same','samples':records}]}))
            with self.assertRaisesRegex(ValueError,'slots'):
                inspect_manifest(p/'manifest.json')
    def test_independent_briefs_not_images(self):
        key={'P1':{'brief_id':'X','category':'portrait','ds_side':'left'},
             'P2':{'brief_id':'X','category':'portrait','ds_side':'right'},
             'P3':{'brief_id':'Y','category':'product','ds_side':'left'}}
        j={'P1':'left','P2':'right','P3':'right'}
        result=summarize_judgments(key,j)
        self.assertEqual(result['wins'],2)
        self.assertEqual(result['losses'],1)
        self.assertEqual(result['briefs'],2)
        self.assertEqual(result['brief_weighted_win_rate'],.5)
    def test_geometry_measurement_is_observation_not_rank(self):
        v=geometry_observation([.2,.2,.4,.6],[.22,.19,.4,.62])
        self.assertAlmostEqual(v['height_error'],.02)
        self.assertAlmostEqual(v['center_dx'],.02)
        self.assertTrue(v['within_initial_tolerance'])
        self.assertIsNone(geometry_observation(None,[.2,.2,.4,.6]))
        self.assertFalse(geometry_observation([.2,.2,.4,.6],[.05,.08,.55,.85])['within_initial_tolerance'])
    def test_missing_judgment_is_not_tie(self):
        result=summarize_judgments({'P1':{'brief_id':'X','category':'portrait','ds_side':'left'}},{})
        self.assertEqual(result['unreviewed'],1)
        self.assertIsNone(result['brief_weighted_win_rate'])
if __name__=='__main__':unittest.main()
