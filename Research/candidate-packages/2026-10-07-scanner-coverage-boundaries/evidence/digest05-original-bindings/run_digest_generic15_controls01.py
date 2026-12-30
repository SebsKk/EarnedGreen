"""New frozen15 fixtures matched04/05; separately preserve retained03 old27 obligations."""
from pathlib import Path
import collections,hashlib,importlib.util,json,os,sys,time
ROOT=Path(__file__).absolute().parent
REG=ROOT/'digest-generic15-registration01.json';REVIEW=ROOT/'digest-generic15-preexecution-review01.json';OUT=ROOT/'digest-generic15-results01.json'
STATE={'complete':False,'controls_conform':False,'errors':[],'new15':[],'retained27':[],
 'original27_aggregate_pass':False,'original03_rerun':False,'fixture_execution':False,'values_saved':False,'fingerprints_saved':False,'model_calls':0,'native_calls':0}
sha=lambda data:hashlib.sha256(data).hexdigest()
def load(name,file):
 spec=importlib.util.spec_from_file_location(name,ROOT/file);module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module);return module
def safe_row(r):
 return {'path':r['path'],'line':r['line'],'rule':r['pattern'],'fingerprint_sha256':sha(r['fingerprint'].encode()),
  'severity':r['severity'],'classification':r.get('classification'),'status':r.get('status')}
def safe_scan(s):
 return {'files_scanned':s.files_scanned,'blocking':[safe_row(r) for r in s.blocking],'warnings':[safe_row(r) for r in s.warnings],
  'coverage':s.coverage,'problems_count':len(s.problems),'truncated_count':len(s.truncated),'allowlisted_count':len(s.allowlisted)}
def identity(r):return (r['path'],r['line'],r['rule'],r['fingerprint_sha256'])
def scan(module,case):
 if 'items' in case:
  x=case['items'];item=(case['path'],x['added_text'],x['full_text'],set(x['added_lines']))
 else:item=(case['path'],case['text'])
 return module.scan_texts([item],root=ROOT,allowlist=module.Allowlist([],{},[]),config=module.RepoConfig(),
  secrets=True,personal=False,patterns=module.load_patterns(ROOT/'publication-checks02/tools/secret-patterns.json'),digest=lambda ignored:None)
def main():
 started=time.monotonic()
 try:
  assert not OUT.exists() and sys.version_info[:2]==(3,11)
  reg=json.loads(REG.read_bytes());review=json.loads(REVIEW.read_bytes())
  assert review['accepted'] is True and review['registration_sha256']==sha(REG.read_bytes())
  assert sha(Path(sys.executable).read_bytes())==reg['python_sha256']
  STATE['registration_sha256']=sha(REG.read_bytes())
  assert all(sha((ROOT/name).read_bytes())==digest for name,digest in reg['source_sha256'].items())
  oracle=json.loads((ROOT/'digest-generic-map-independent-oracle01.json').read_bytes())
  cases=oracle['cases'];assert len(cases)==15 and [c['id'] for c in cases]==['G'+format(i,'02d') for i in range(1,16)]
  old_cases=[]
  for name in ('digest-metadata-independent-adverse-oracle02.json','digest-metadata-independent-supplemental-oracle01.json','digest-metadata-independent-supplemental-oracle02.json'):
   old_cases.extend(json.loads((ROOT/name).read_bytes())['cases'])
  prior=json.loads((ROOT/'digest-metadata27-results02.json').read_bytes())
  assert prior['complete'] is True and prior['passed'] is False and prior['inputs_unchanged'] is True and not prior['errors']
  assert len(old_cases)==27 and [c['id'] for c in old_cases]==[r['id'] for r in prior['cases']]
  assert [r['id'] for r in prior['cases'] if r['status']=='NOT_COVERED']==['D02','D16','D20']
  STATE['new15']=[{'id':c['id'],'attempted':False,'predecessor04':None,'candidate05':None,'status':'UNATTEMPTED','failures':[],'errors':[]} for c in cases]
  STATE['retained27']=[{'id':c['id'],'attempted':False,'candidate05':None,'retained03_status':p['status'],'conforms':False,'errors':[]} for c,p in zip(old_cases,prior['cases'])]
  predecessor=load('eg_generic15_predecessor04','secret_scan_digest_metadata_candidate04.py')
  candidate=load('eg_generic15_candidate05','secret_scan_digest_metadata_candidate05.py')
  for case,row in zip(cases,STATE['new15']):
   try:
    source=case['text'];row['source_sha256']=sha(source.encode());pairs=set()
    for t in case['targets']:
     value=t['exact_invented_literal'];positions=[i for i in range(len(source)) if source.startswith(value,i)];index=positions[t['literal_occurrence_ordinal']-1]
     assert source[:index].count('\n')+1==t['source_line']
     fp=predecessor.secret_fingerprint(value);assert candidate.secret_fingerprint(value)==fp
     pairs.add((t['source_line'],sha(fp.encode())))
    row['attempted']=True
    row['predecessor04']=safe_scan(scan(predecessor,case));row['candidate05']=safe_scan(scan(candidate,case))
    old=row['predecessor04'];new=row['candidate05']
    def target(r):return r['rule'] in case['accepted_baseline_rule_ids'] and (r['line'],r['fingerprint_sha256']) in pairs
    old_target=[r for r in old['blocking'] if target(r)];new_target=[r for r in new['blocking']+new['warnings'] if target(r)]
    row['target_counts']={'predecessor04':len(old_target),'candidate05':len(new_target)}
    if not old_target:row['status']='NOT_COVERED';row['failures'].append('required_predecessor_target_absent')
    else:
     if collections.Counter(map(identity,old_target))!=collections.Counter(map(identity,new_target)):row['failures'].append('target_identity_or_multiplicity_changed')
     for r in new_target:
      if case['expected_target_disposition']=='WARNING_UNVERIFIED':
       if r['severity']!='warn' or r['classification']!='digest-metadata' or r['status']!='UNVERIFIED':row['failures'].append('metadata_disposition')
       if not any(c.get('path')==r['path'] and c.get('line')==r['line'] and c.get('reason','').startswith('UNVERIFIED digest metadata:') for c in new['coverage']):row['failures'].append('ambiguity_coverage_absent')
      elif r['severity']!='block':row['failures'].append('protected_target_downgraded')
     row['status']='FAIL' if row['failures'] else 'PASS'
    unrelated=collections.Counter(identity(r) for r in old['blocking'] if not target(r));remaining=collections.Counter(map(identity,new['blocking']))
    if unrelated-remaining:row['failures'].append('unrelated_block_not_preserved')
    a=collections.Counter(json.dumps(c,sort_keys=True) for c in old['coverage']);b=collections.Counter(json.dumps(c,sort_keys=True) for c in new['coverage'])
    if a-b:row['failures'].append('baseline_coverage_not_preserved')
    for arm in (old,new):
     if arm['files_scanned']!=1 or arm['problems_count'] or arm['truncated_count'] or arm['allowlisted_count']:row['failures'].append('scan_state')
    if row['failures'] and row['status']=='PASS':row['status']='FAIL'
   except BaseException as error:row['errors'].append(type(error).__name__);row['status']='ERROR'
  for case,old,row in zip(old_cases,prior['cases'],STATE['retained27']):
   try:
    row['attempted']=True;source=case.get('text',case.get('items',{}).get('full_text'))
    row['source_sha256']=sha(source.encode());row['candidate05']=safe_scan(scan(candidate,case))
    row['exact_retained03_observation_match']=row['candidate05']==old['candidate'] and row['source_sha256']==old['source_sha256']
    assert row['exact_retained03_observation_match'];row['conforms']=True
   except BaseException as error:row['errors'].append(type(error).__name__)
  STATE['inputs_unchanged']=all(sha((ROOT/name).read_bytes())==digest for name,digest in reg['source_sha256'].items())
  assert STATE['inputs_unchanged']
  STATE['complete']=all(r['attempted'] for r in STATE['new15']+STATE['retained27'])
  STATE['controls_conform']=STATE['complete'] and all(r['status']=='PASS' for r in STATE['new15']) and all(r['conforms'] for r in STATE['retained27'])
 except BaseException as error:STATE['errors'].append(type(error).__name__)
 finally:
  STATE['elapsed_seconds']=time.monotonic()-started
  try:
   with OUT.open('x',encoding='utf-8',newline='\n') as stream:json.dump(STATE,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
   published=True;digest=sha(OUT.read_bytes());publication_error=None
  except BaseException as error:published=False;digest=None;publication_error=type(error).__name__
  print(json.dumps({'complete':STATE['complete'] and published,'controls_conform':STATE['controls_conform'] and published,
   'publication_complete':published,'publication_error_class':publication_error,'result_sha256':digest,
   'new15_statuses':dict(collections.Counter(r['status'] for r in STATE['new15'])),'retained27_compatible':sum(r['conforms'] for r in STATE['retained27']),
   'original27_aggregate_pass':False,'errors':STATE['errors']}))
 return 0 if STATE['controls_conform'] and published and not STATE['errors'] else 1
if __name__=='__main__':raise SystemExit(main())
