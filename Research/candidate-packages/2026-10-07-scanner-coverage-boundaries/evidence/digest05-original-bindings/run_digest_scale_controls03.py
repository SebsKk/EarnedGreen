"""Two fixed invented metadata scale observations on unchanged candidate05 only."""
from pathlib import Path
import hashlib,importlib.util,json,os,sys,time
ROOT=Path(__file__).absolute().parent
REG=ROOT/'digest-scale-registration03.json'
REVIEW=ROOT/'digest-scale-preexecution-review03.json'
OUT=ROOT/'digest-scale-results03.json'
STATE={'complete':False,'rows':[],'errors':[],'fixture_execution':False,'model_calls':0,'native_calls':0,'values_saved':False,'fingerprints_saved':False}
sha=lambda data:hashlib.sha256(data).hexdigest()
def main():
 try:
  assert not OUT.exists() and sys.version_info[:2]==(3,11)
  reg=json.loads(REG.read_bytes());review=json.loads(REVIEW.read_bytes())
  assert review['accepted'] is True and review['registration_sha256']==sha(REG.read_bytes())
  assert sha(Path(sys.executable).read_bytes())==reg['python_sha256']
  assert all(sha((ROOT/name).read_bytes())==digest for name,digest in reg['source_sha256'].items())
  STATE['registration_sha256']=sha(REG.read_bytes())
  oracle=json.loads((ROOT/'digest-scale-independent-oracle01.json').read_bytes())
  assert oracle['sizes']==[64,256]
  prior=json.loads((ROOT/'digest-scale-results01.json').read_bytes())
  assert prior['complete'] is True and prior['wrappers_restored'] is True and prior['source_pins_unchanged'] is True
  assert [r['size'] for r in prior['rows']]==[64,256] and all(r['conforms'] and r['observations']['match_identity_exact'] for r in prior['rows'])
  STATE['retained_current03_result_sha256']=sha((ROOT/'digest-scale-results01.json').read_bytes())
  spec=importlib.util.spec_from_file_location('eg_digest_scale05',ROOT/'secret_scan_digest_metadata_candidate05.py')
  scanner=importlib.util.module_from_spec(spec);sys.modules[spec.name]=scanner;spec.loader.exec_module(scanner)
  original_fingerprint=scanner.secret_fingerprint;original_classifier=scanner._classify_digest_metadata_rows
  counters={'inside_classifier':False,'classifier_calls':0,'classifier_fingerprint_calls':0}
  def counted_fingerprint(value):
   if counters['inside_classifier']:counters['classifier_fingerprint_calls']+=1
   return original_fingerprint(value)
  def counted_classifier(*args,**kwargs):
   assert counters['inside_classifier'] is False
   counters['classifier_calls']+=1;counters['inside_classifier']=True
   try:return original_classifier(*args,**kwargs)
   finally:counters['inside_classifier']=False
  scanner.secret_fingerprint=counted_fingerprint;scanner._classify_digest_metadata_rows=counted_classifier
  try:
   for size in oracle['sizes']:
    row={'size':size,'attempted':False,'observations':None,'conforms':False,'error_class':None};STATE['rows'].append(row)
    try:
     values=[sha(('newly invented scale artifact '+format(i,'04d')+' public comment only\n').encode()) for i in range(size)]
     assert len(set(values))==size
     source='pins = {\n'+''.join(' "invented_secret_'+format(i,'04d')+'.py": "'+value+'",\n' for i,value in enumerate(values))+'}\n'
     path='invented_scale.py';counters.update(classifier_calls=0,classifier_fingerprint_calls=0)
     row['attempted']=True;started=time.monotonic()
     scan=scanner.scan_texts([(path,source)],root=ROOT,allowlist=scanner.Allowlist([],{},[]),config=scanner.RepoConfig(),
      secrets=True,personal=False,patterns=scanner.load_patterns(ROOT/'publication-checks02/tools/secret-patterns.json'),digest=lambda ignored:None)
     elapsed=time.monotonic()-started
     row['observations']={'source_sha256':sha(source.encode()),'classifier_calls':counters['classifier_calls'],
      'classifier_fingerprint_calls':counters['classifier_fingerprint_calls'],'indexed_call_bound':4*size,
      'api_elapsed_seconds':elapsed,'files_scanned':scan.files_scanned,'blocking_count':len(scan.blocking),
      'warnings':[{'path':r['path'],'line':r['line'],'rule':r['pattern'],'severity':r['severity'],
       'classification':r.get('classification'),'status':r.get('status')} for r in scan.warnings],
      'coverage':scan.coverage,'problem_count':len(scan.problems),'truncated_count':len(scan.truncated),'allowlisted_count':len(scan.allowlisted)}
     expected={(path,i+2,'secret-name-assignment',original_fingerprint(value)) for i,value in enumerate(values)}
     observed=[(r['path'],r['line'],r['pattern'],r['fingerprint']) for r in scan.warnings]
     row['observations']['match_identity_exact']=len(observed)==size and set(observed)==expected
     row['observations']['wrappers_still_installed']=scanner.secret_fingerprint is counted_fingerprint and scanner._classify_digest_metadata_rows is counted_classifier
     old=next(r['observations'] for r in prior['rows'] if r['size']==size)
     keys=('source_sha256','files_scanned','blocking_count','warnings','coverage','problem_count','truncated_count','allowlisted_count','match_identity_exact')
     row['observations']['retained03_match_and_coverage_exact']=all(row['observations'][key]==old[key] for key in keys)
     row['observations']['retained03_classifier_fingerprint_calls']=old['classifier_fingerprint_calls']
     assert row['observations']['retained03_match_and_coverage_exact']
     assert counters['classifier_calls']==1 and counters['classifier_fingerprint_calls']<=4*size
     assert row['observations']['match_identity_exact'] and not scan.blocking
     assert all(r['severity']=='warn' and r.get('classification')=='digest-metadata' and r.get('status')=='UNVERIFIED' for r in scan.warnings)
     assert len(scan.coverage)==size and all(any(c.get('path')==path and c.get('line')==i+2 and c.get('reason','').startswith('UNVERIFIED digest metadata:') for c in scan.coverage) for i in range(size))
     assert scan.files_scanned==1 and not scan.problems and not scan.truncated and not scan.allowlisted
     row['conforms']=True
    except BaseException as error:row['error_class']=type(error).__name__
  finally:
   scanner.secret_fingerprint=original_fingerprint;scanner._classify_digest_metadata_rows=original_classifier
   STATE['wrappers_restored']=scanner.secret_fingerprint is original_fingerprint and scanner._classify_digest_metadata_rows is original_classifier
  STATE['source_pins_unchanged']=all(sha((ROOT/name).read_bytes())==digest for name,digest in reg['source_sha256'].items())
  STATE['complete']=len(STATE['rows'])==2 and all(r['conforms'] for r in STATE['rows']) and STATE['wrappers_restored'] and STATE['source_pins_unchanged']
 except BaseException as error:STATE['errors'].append(type(error).__name__)
 finally:
  try:
   with OUT.open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(STATE,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
   published=True;digest=sha(OUT.read_bytes());publication_error=None
  except BaseException as error:published=False;digest=None;publication_error=type(error).__name__
  print(json.dumps({'complete':STATE['complete'] and published,'publication_complete':published,'publication_error_class':publication_error,'result_sha256':digest,'rows':len(STATE['rows']),'errors':STATE['errors']}))
 return 0 if STATE['complete'] and published else 1
if __name__=='__main__':raise SystemExit(main())
