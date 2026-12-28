import copy
import math
import unittest
from ds import layout_geometry as lg

FIELDS={'aspect_ratio':{'status':'specified','value':'3:2'}}
KINDS=('rabatment','golden_grid','fifths','dynamic_symmetry','harmonious_triangle','root_three','root_four','root_five')
def control(kind, **kw): return {'geometry':[{'id':'ratios','kind':kind,'box':[.1,.1,.8,.8],**kw}]}
def report(kind, fields=FIELDS, **kw):
    c=control(kind,**kw)
    errors=lg.validate(c,fields)
    if errors: raise AssertionError(errors)
    return lg.guides(c,fields)[0]

class RatioGeometryTests(unittest.TestCase):
    def test_all_are_registered_and_have_finite_paths(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertIn(kind,lg.schema()['kinds'])
                r=report(kind)
                self.assertEqual(r['evidence'],'authored_construction_only')
                self.assertTrue(r['paths'])
                self.assertTrue(lg.format_clauses(control(kind),FIELDS))
                for path in r['paths']:
                    for x,y in path:
                        self.assertTrue(.1-1e-9<=x<=.9+1e-9 and .1-1e-9<=y<=.9+1e-9)
    def test_golden_grid_and_fifths_exact_positions(self):
        for kind,positions in [('golden_grid',[(3-math.sqrt(5))/2,(math.sqrt(5)-1)/2]),('fifths',[.2,.4,.6,.8])]:
            paths=report(kind,axis='x')['paths']
            self.assertEqual(len(paths),len(positions))
            for path,p in zip(paths,positions):
                self.assertAlmostEqual(path[0][0],.1+.8*p)
                self.assertEqual(path[0][0],path[1][0])
    def test_rabatment_makes_short_edge_squares_not_arbitrary_insets(self):
        for ratio,a in [('3:2',1.5),('2:3',2/3),('1:1',1)]:
            r=report('rabatment',fields={'aspect_ratio':{'status':'specified','value':ratio}})
            self.assertEqual(len(r['paths']),1 if a==1 else 2)
            for path in r['paths']:
                self.assertAlmostEqual((path[1][0]-path[0][0])*a,path[2][1]-path[1][1])
    def test_dynamic_reciprocals_are_perpendicular(self):
        paths=report('dynamic_symmetry')['paths']
        self.assertEqual(len(paths),6)
        for index in range(2):
            p,q=paths[index]; dx=(q[0]-p[0])*1.5; dy=q[1]-p[1]
            for a,b in paths[2+index*2:4+index*2]:
                self.assertAlmostEqual(dx*(b[0]-a[0])*1.5+dy*(b[1]-a[1]),0,places=8)
    def test_harmonious_triangle_is_not_golden_triangle(self):
        r=report('harmonious_triangle',diagonal='down')
        self.assertEqual(len(r['paths']),3)
        self.assertNotEqual(r['paths'],report('golden_triangle')['paths'])
    def test_root_n_reciprocal_cells_preserve_physical_ratio(self):
        for n,name in [(3,'root_three'),(4,'root_four'),(5,'root_five')]:
            for orientation in ('landscape','portrait'):
                r=report(name,orientation=orientation)
                p=r['paths'][0]; w=(p[1][0]-p[0][0])*1.5;h=p[2][1]-p[1][1]
                self.assertAlmostEqual(max(w,h)/min(w,h),math.sqrt(n))
                self.assertEqual(len(r['paths']),n)
                child=(w/n,h) if orientation=='landscape' else (w,h/n)
                self.assertAlmostEqual(max(child)/min(child),math.sqrt(n))
    def test_invalid_parameters_rejected(self):
        for kind,kw in [('rabatment',{'edge':'bad'}),('fifths',{'axis':False}),('golden_grid',{'axis':[]}),('dynamic_symmetry',{'reciprocals':0}),('harmonious_triangle',{'diagonal':{}}),('root_three',{'orientation':'auto'}),('root_four',{'divisions':4}),('root_five',{'levels':True})]:
            self.assertTrue(lg.validate(control(kind,**kw),FIELDS),(kind,kw))
    def test_missing_ratio_is_error_and_input_untouched(self):
        for kind in KINDS:
            c=control(kind); old=copy.deepcopy(c)
            self.assertTrue(lg.validate(c,{}))
            report(kind)
            self.assertEqual(c,old)
    def test_no_selection_unchanged(self):
        self.assertEqual(lg.validate({},FIELDS),[])
        self.assertEqual(lg.guides({},FIELDS),[])
        self.assertEqual(lg.format_clauses({},FIELDS),[])

class RatioMethodsTests(unittest.TestCase):
    def test_methods_selectable_and_override_used(self):
        from ds.methods import load_methods,render_method,MethodError
        for kind in KINDS:
            root={'root_three':'3','root_four':'4','root_five':'5'}.get(kind)
            mid='ratio-root-rectangle' if root else 'ratio-'+kind.replace('_','-')
            self.assertIn(mid,load_methods())
            params={'primary':'窗边红伞',**({'root_order':root} if root else {})}
            r=render_method(mid,params)
            self.assertIn('窗边红伞',r['instruction'])
            with self.assertRaises(MethodError): render_method(mid,{'primary':False})

class RatioCLIJourneyTests(unittest.TestCase):
    def cli(self,*args,data=None):
        import json,subprocess,sys
        result=subprocess.run([sys.executable,'-m','ds',*args,'--json'],input=json.dumps(data) if data is not None else None,text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout[:1000])
        return json.loads(result.stdout)
    def test_every_method_is_applied_and_compiled_through_cli(self):
        import json
        from pathlib import Path
        source=json.loads(Path('examples/02-scene.json').read_text())
        for kind in KINDS:
            with self.subTest(kind=kind):
                root={'root_three':'3','root_four':'4','root_five':'5'}.get(kind)
                if root:
                    import tempfile
                    with tempfile.TemporaryDirectory() as folder:
                        params=Path(folder)/'params.json';params.write_text(json.dumps({'root_order':root}))
                        applied=self.cli('method','apply','-','ratio-root-rectangle','--params',str(params),data=source)
                elif kind in ('golden_grid','fifths'):
                    import tempfile
                    selected=copy.deepcopy(source)
                    center=(math.sqrt(5)-1)/2 if kind=='golden_grid' else .6
                    slot='靠近末尾侧的分割线' if kind=='golden_grid' else '第三条分割线'
                    selected['fields']['layout']={'status':'specified','value':{'anchors':[
                        {'id':'window','label':'玻璃窗','role':'主体','box':[center-.1,.3,.2,.3],'keep':True},
                        {'id':'leaf','label':'左前景叶片','role':'前景','box':[.04,.3,.12,.4],'keep':True}],
                        'attention':['window','leaf']}}
                    with tempfile.TemporaryDirectory() as folder:
                        params=Path(folder)/'params.json'
                        params.write_text(json.dumps({'primary':'anchor:window','secondary':'anchor:leaf','slot':slot}))
                        applied=self.cli('method','apply','-','ratio-'+kind.replace('_','-'),'--params',str(params),data=selected)
                else:applied=self.cli('method','apply','-','ratio-'+kind.replace('_','-'),data=source)
                compiled=self.cli('compile','-',data=applied)
                self.assertIn('prompt',compiled)
                self.assertTrue(compiled['prompt'])
    def test_geometric_controls_survive_map_and_compile(self):
        import json
        from pathlib import Path
        scene=json.loads(Path('examples/02-scene.json').read_text())
        scene['fields']['layout']={'status':'specified','value':{'anchors':[{'id':'focus','label':'玻璃窗','role':'主体','box':[.6,.3,.1,.1]}],'controls':control('golden_grid')}}
        mapped=self.cli('layout-map','-',data=scene)
        self.assertIn('golden_grid',json.dumps(mapped))
        compiled=self.cli('compile','-',data=scene)
        self.assertIn('黄金分割线',compiled['prompt'])
        self.assertIn('38.2%',compiled['prompt'])
