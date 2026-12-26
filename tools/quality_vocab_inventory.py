"""Evidence inventory, not a claim of manual semantic review."""
import argparse
import json
import collections
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ds.assets import load_asset_catalog,_BIND_ENUMS
from ds.methods import load_methods
from ds.wardrobe_options import OPTIONS
from ds.directions import list_directions
from ds.style_presets import list_style_presets
from ds import dimensions,intent_planner
from ds.field_labels import DISCOVERY_LABEL_OVERRIDES
from ds.scene_templates import list_scene_templates,get_scene_template
from ds.frame_recipes import list_frame_recipes
from ds.art_routes import list_routes,get_route
from ds.body_vocabulary import BODY_RETIREMENTS,BODY_REVIEW_DISPOSITIONS,BODY_CONTRACT_DIGESTS,contract_digest
from ds.wardrobe_precision_vocabulary import PRECISION_RETIREMENTS,PRECISION_DISPOSITIONS
from ds.visual_cards import list_visual_cards
rows=[]
def emit(kind,id,axis,label,value,**extra):
 rows.append(dict(kind=kind,id=id,axis=axis,label=label,value=value,**extra))
def shape(v):
 if isinstance(v,dict):return 'structured'
 if isinstance(v,list):return 'list'
 if type(v) in (int,float):return 'numeric'
 if isinstance(v,str) and '{' in v:return 'bound-text'
 return 'text' if isinstance(v,str) else type(v).__name__
for a in load_asset_catalog()['assets']:
 emit('asset',a['id'],a['target'],a['name'],a['value'],shape=shape(a['value']),tags=a['tags'],description=a.get('description'),requirements=a.get('requirements'),provenance=a.get('provenance'))
 for slot,default in a.get('binding_defaults',{}).items():
  choices=_BIND_ENUMS[a['bindings'][slot]]
  emit('asset_param',a['id']+':'+slot,a['target'],slot,default,shape='enum',domain=choices,asset_id=a['id'])
  for choice,label in choices.items():emit('asset_enum_choice',a['id']+':'+slot+':'+choice,a['target'],label,choice,shape='choice',asset_id=a['id'])

for mid,m in load_methods().items():
 emit('method',mid,m['target'],m['name'],m['template'],shape='recipe',checks=m.get('checks',[]),effect=m.get('aesthetic_effect'))
 for k,p in m['params'].items():
  emit('method_param',mid+':'+k,m['target'],p.get('label',k),p['default'],shape=p['type'],domain={i:v for i,v in p.items() if i not in ('label','default')})
  for i,v in enumerate(p.get('choices',[])):
   emit('enum_choice',mid+':'+k+':'+str(i),m['target'],p.get('label',k),v,shape='choice')
for w in OPTIONS:
 emit('wardrobe',w['id'],'wardrobe',w['name'],w['values'],shape='structured',kinds=w['kinds'])
for d in list_directions(include_writes=True):
 emit('direction',d['id'],'direction',d['label'],d['fields'],shape='structured',writes=d.get('writes'))
for d in list_style_presets()['presets']:
 emit('style_preset',d['id'],'style',d.get('name',d.get('label',d['id'])),d,shape='structured')
for key in sorted(dimensions.ASSET_DIMENSIONS): emit('dimension',key,key,dimensions._DIMENSION_NAMES.get(key,key),key,shape='axis')
for axis,words in dimensions._DIMENSION_ALIASES.items():
 for word in words:emit('dimension_alias',axis+':'+word,axis,word,axis,shape='alias')
for word,axis in intent_planner._LABELS.items():emit('intent_label',word,axis,word,axis,shape='alias')
for word,axis in dimensions._DIMENSION_FILTERS.items():emit('resolved_filter',word,axis,word,axis,shape='alias')
# Retirements are audit evidence only, not runtime aliases or compatibility.
for prior,canonical,reason in (
 ('smile-closed-small','mouth-motion-subtle-closed-smile','same closed shallow smile'),
 ('smile-one-corner-up','mouth-motion-one-corner-flat','same asymmetric smile curve'),
 ('smile-top-teeth-narrow','mouth-motion-teeth-tiny','same slight dental reveal'),
 ('smile-broad-open','mouth-motion-teeth-broad','same open broad dental smile'),
 ('smile-fade','mouth-motion-smile-fading','phase migrated onto mouth axis'),
 ('smile-gently-unfolding','mouth-motion-smile-emerging','phase migrated onto mouth axis'),
 ('smile','mouth_expression','one mouth state instead of overlapping fields'),
 ('gaze-tone-appreciative','gaze-tone-warm','same quiet settled attention'),
 ('gaze-tone-reserved-focus','gaze-tone-assured','same stable focused attention'),
 ('gaze-tone-quick-notice','gaze-tone-curious','same brief capture phase'),
 ('gaze-tone-inward-drift','gaze-tone-relaxed','same relaxed releasing attention'),
 ('lids-released-half-open','eyelid-motion-natural-open','actual rendered eyelid only covers iris upper edge'),
 ('lids-brief-blink','eyelid-motion-blink-falling','same falling blink'),
 ('lids-one-side-more-open','eyelid-motion-uneven-open','one state with explicit side parameter'),
 ('expr-brow-release','brow-motion-natural-rest','same brow release via phase=releasing'),
 ('expr-inner-brow-check','brow-motion-inner-in','same inward brow motion'),
 ('expr-jaw-tension-release','jaw-motion-soft-rest','same jaw release via phase=releasing'),
):
 axis=next((a for prefix,a in (('gaze-','gaze_expression'),('eyelid-','eyelids'),('brow-','brow_expression'),('jaw-','jaw_expression')) if canonical.startswith(prefix)),'mouth_expression')
 emit('retired_registration',prior,axis,prior,canonical,shape='retirement',reason=reason)
for row in json.loads((Path(__file__).resolve().parents[1]/'ds/review_data/expression_retirements.json').read_text()):
 emit('retired_registration',row['id'],'expression',row['id'],row['canonical'],shape='retirement',reason=row['reason'],parameters=row['bindings'])
for prior,(canonical,reason) in BODY_RETIREMENTS.items():emit('retired_registration',prior,'body',prior,canonical,shape='retirement',reason=reason)
for prior,(canonical,reason) in PRECISION_RETIREMENTS.items():emit('retired_registration',prior,'wardrobe',prior,canonical,shape='retirement',reason=reason)
from ds.physiology_families import PHYSIOLOGY_RETIREMENTS, PHYSIOLOGY_DISPOSITIONS
for prior,(canonical,reason) in PHYSIOLOGY_RETIREMENTS.items():emit('retired_registration',prior,'physiology',prior,canonical,shape='retirement',reason=reason)
emit('retired_registration','palette-neutral-monochrome','palette','palette-neutral-monochrome','precision-palette-graded-achromatic',shape='retirement',reason='同一全幅无局部色灰阶效果，使用明确whole_frame/color_mode')
for r in load_asset_catalog()['presets']: emit('asset_preset',r['id'],'preset',r['name'],r,shape='structured')
for r in list_scene_templates():emit('template',r['id'],'template',r['title'],get_scene_template(r['id']),shape='recipe')
for r in list_frame_recipes():emit('frame_recipe',r['id'],'frame_recipe',r['title'],r,shape='recipe')
for r in list_visual_cards():emit('visual_card',r['id'],'visual_card',r['title'],r,shape='structured')
for r in list_routes()['routes']:emit('route',r['id'],'route',r['title'],get_route(r['id']),shape='recipe')
from ds.early_method_review import early_method_review_rows,early_retired_registrations
rows.extend(early_retired_registrations())
from ds.method_vocab_review_late import reviewed_method_vocabulary_rows,review_data
for row in review_data()["retirements"]:
 emit("retired_registration",row["id"],"method",row["id"],row["canonical"],shape="retirement",reason=row["reason"])
method_reviews={**early_method_review_rows(),**reviewed_method_vocabulary_rows()}
assert len({(r['kind'],r['id']) for r in rows})==len(rows)
from ds.semantic_vocabulary import _ASSET_FACTS,_REVIEWED_ASSET_DIGESTS,_reviewed_asset_digests
from ds.global_vocabulary import GLOBAL_REVIEW,GLOBAL_RECORD_DIGESTS,global_record_digest
from ds.wardrobe_vocabulary import _OPTION_FACTS,_REVIEWED_OPTION_DIGESTS,reviewed_option_digests
from ds.assembly_vocabulary import assembly_inventory_review
assembly_review=assembly_inventory_review()
asset_digests=_reviewed_asset_digests();option_digests=reviewed_option_digests()
body_contracts={a["id"]:contract_digest(a) for a in load_asset_catalog()["assets"] if a["id"] in BODY_CONTRACT_DIGESTS}
global_record_digests={a['id']:global_record_digest(a) for a in load_asset_catalog()['assets'] if a['id'] in GLOBAL_REVIEW}
for row in rows:
 kind=row['kind'];identity=row['id']
 if (review:=method_reviews.get((kind,identity))) is not None:
  row.update(review)
 elif kind in ('asset_param','asset_enum_choice') and row.get('asset_id') in _ASSET_FACTS:
  aid=row['asset_id'];row['audit_state']='reviewed' if asset_digests.get(aid)==_REVIEWED_ASSET_DIGESTS.get(aid) else 'changed_needs_review'
  row['review_disposition']='bounded_variable_of_canonical_visible_state_not_pixel_equivalence'
 elif kind=='asset' and identity in _ASSET_FACTS:
  row['audit_state']='reviewed' if asset_digests.get(identity)==_REVIEWED_ASSET_DIGESTS.get(identity) else 'changed_needs_review'
  row['fact_witnesses']=_ASSET_FACTS[identity]
  if identity in PRECISION_DISPOSITIONS:row['review_disposition']=PRECISION_DISPOSITIONS[identity]
  if identity in PHYSIOLOGY_DISPOSITIONS:row['review_disposition']=PHYSIOLOGY_DISPOSITIONS[identity]
  if identity in BODY_REVIEW_DISPOSITIONS:
   row['review_disposition']=BODY_REVIEW_DISPOSITIONS[identity]
   if body_contracts.get(identity)!=BODY_CONTRACT_DIGESTS.get(identity):row['audit_state']='changed_needs_review'
  if identity in GLOBAL_REVIEW:
   row['review_family'],row['review_reason'],_=GLOBAL_REVIEW[identity]
   if global_record_digests.get(identity)!=GLOBAL_RECORD_DIGESTS.get(identity):
    row['audit_state']='changed_needs_review'
 elif kind=='wardrobe' and identity in _OPTION_FACTS:
  row['audit_state']='reviewed' if option_digests.get(identity)==_REVIEWED_OPTION_DIGESTS.get(identity) else 'changed_needs_review'
  row['fact_witnesses']=_OPTION_FACTS[identity]
 elif (review:=assembly_review.get((kind,identity))) is not None:
  row['audit_state']=review['audit_state'];row['review_disposition']={k:review.get(k) for k in ('digest','disposition','reason')}
 elif kind in ('dimension','dimension_alias','intent_label','resolved_filter'):
  if (kind == 'intent_label' and identity in DISCOVERY_LABEL_OVERRIDES
      and row['axis'] in dimensions.ASSET_DIMENSIONS
      and DISCOVERY_LABEL_OVERRIDES[identity] in dimensions.ASSET_DIMENSIONS
      and dimensions.resolve_dimension(identity) == DISCOVERY_LABEL_OVERRIDES[identity]):
   # An authored numerical lens declaration is actual length unless the
   # author says equivalent; a catalogue request for lens looks discovers
   # equivalent visual fields of view, without inventing a sensor.
   row['audit_state']='reviewed_registration'
   row['review_disposition']='explicit_numeric_intent_vs_visual_method_discovery'
  else:
   row['audit_state']='reviewed_registration' if (row['axis'] in dimensions.ASSET_DIMENSIONS and dimensions.resolve_dimension(row['label'])==row['axis']) else 'registration_conflict'
 elif kind=='retired_registration':
  row['audit_state']='reviewed_retirement'
 elif kind=='method_param' and row['shape'] in ('integer','number'):
  row['audit_state']='typed_numeric_pending_semantic_review'
 else:row['audit_state']='pending_review'
complete_states={'reviewed','reviewed_registration','reviewed_retirement'}
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--rows',action='store_true',help='Output all inventory records as JSON lines')
parser.add_argument('--require-reviewed',action='store_true',help='Fail while any item lacks a verified review')
a=parser.parse_args()
if a.rows:
 for row in rows:print(json.dumps(row,ensure_ascii=False,sort_keys=True))
else:
 summary={'registered':len(rows),'kind_counts':dict(collections.Counter(r['kind'] for r in rows)),
          'audit_states':dict(collections.Counter(r['audit_state'] for r in rows)),
          'by_kind_and_state':{k:dict(collections.Counter(r['audit_state'] for r in rows if r['kind']==k)) for k in sorted({r['kind'] for r in rows})},
          'review_complete':all(r['audit_state'] in complete_states for r in rows)}
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if a.require_reviewed and any(r['audit_state'] not in complete_states for r in rows):raise SystemExit(2)
