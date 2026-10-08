"""One separately admitted candidate screening of exact retained public copies.
No original scanner rerun, product execution, process, network or credential reads.
"""
from pathlib import Path, PurePosixPath
import hashlib, importlib.util, json, os, stat, sys, time
ROOT=Path(__file__).absolute().parent
REG=ROOT/'digest-publication225-registration02.json'
REVIEW=ROOT/'digest-publication225-preexecution-review02.json'
OUT=ROOT/'digest-publication225-results02.json'
PINS={
 'digest-generic-map-candidate05-source-registration01.json':'4b25dfe431fca44c2b4c61e89d046c97389ed54310aa6236e71dbcf3879b2f9f',
 'digest-generic15-results01.json':'45455823bb3f2117ddee177b481486ab0d7da40b0fdcbf3d734c1011cad70d2f',
 'digest-generic15-result-review01.json':'9220beb7000061bcc6f6006fce0307e2218cb1e1a9917d301c343f0194074a84',
 'publication-checks02/registration.json':'56cdde3f43d5ff91633e4f4ce568cf71faf5a722654590cf45d3444fc9f8437d',
 'publication-checks02/results.json':'b051d9d3aef694811b2df98ba1d3e8e86d3b3140ec712d0056e222f7d512292d',
 'publication-secret26-valuefree-adjudication01.json':'df00a429dc6665f0fac30340f10610539fac061de9121cd62cc7c7e26ea6fdbc',
 'secret_scan_digest_metadata_candidate05.py':'53c554adbfeaace881bfb7ce292ea3156ac389c2f407222b3564aae936532f60',
 'publication-checks02/tools/secret-patterns.json':'e329c9f7e00bc01fc4ca3db9c0fe41d1f7d121b70c8f91520466c18b484ab777',
}
STATE={'complete':False,'errors':[],'candidate':None,'original26_comparison':[],
 'inputs':[],'values_saved':False,'fingerprints_saved':False,'original_scanner_rerun':False,
 'model_calls':0,'native_calls':0,'fixture_execution':False,'publication_error_class':None}
sha=lambda data:hashlib.sha256(data).hexdigest()
def admitted(path):
 path=Path(path).absolute();assert path.is_relative_to(ROOT) and '..' not in path.parts
 for ancestor in (path,*path.parents):
  info=os.lstat(ancestor)
  assert not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400
 return path
def normalized(row):
 return {key:row.get(key) for key in ('path','line','pattern','kind','severity','classification','status')}
def main():
 started=time.monotonic()
 try:
  assert not OUT.exists() and sys.version_info[:2]==(3,11)
  reg=json.loads(admitted(REG).read_bytes());review=json.loads(admitted(REVIEW).read_bytes())
  assert review['accepted'] is True and review['registration_sha256']==sha(REG.read_bytes())
  assert sha(Path(sys.executable).read_bytes())==reg['python_sha256']
  assert sha(admitted(Path(__file__)).read_bytes())==reg['runner_sha256']
  assert all(sha(admitted(ROOT/name).read_bytes())==digest for name,digest in PINS.items())
  STATE['registration_sha256']=sha(REG.read_bytes());STATE['pins']=PINS
  original=json.loads((ROOT/'publication-checks02/results.json').read_bytes())['checks']['publication_secret']
  annotations=json.loads((ROOT/'publication-secret26-valuefree-adjudication01.json').read_bytes())
  assert annotations['original_result_sha256']==PINS['publication-checks02/results.json']
  assert annotations['blocking_count']==26 and len(annotations['rows'])==26 and len(original['blocking'])==26
  old_keys=[(r['path'],r['line'],r['category']) for r in original['blocking']]
  annotation_keys=[(r['path'],r['line'],r['scanner_category']) for r in annotations['rows']]
  assert sorted(old_keys)==sorted(annotation_keys)
  inputs=json.loads((ROOT/'publication-checks02/registration.json').read_bytes())['inputs']
  assert len(inputs)==225 and len({x['path'] for x in inputs})==225
  texts=[];tree=ROOT/'publication-checks02/tree'
  for item in inputs:
   row={'path':item['path'],'expected_sha256':item['sha256'],'before_matches':False,'after_matches':None};STATE['inputs'].append(row)
   relative=PurePosixPath(item['path']);assert not relative.is_absolute() and '..' not in relative.parts and '\\' not in item['path']
   assert not any(part in ('.env','.codex','.claude','auth.json','subscription-profile01') for part in relative.parts)
   data=admitted(tree/relative).read_bytes();assert sha(data)==item['sha256'];row['before_matches']=True
   texts.append((item['path'],data.decode('utf-8',errors='replace')))
  spec=importlib.util.spec_from_file_location('eg_digest_publication225',ROOT/'secret_scan_digest_metadata_candidate05.py')
  scanner=importlib.util.module_from_spec(spec);sys.modules[spec.name]=scanner;spec.loader.exec_module(scanner)
  scan=scanner.scan_texts(texts,root=tree,allowlist=scanner.Allowlist([],{},[]),config=scanner.RepoConfig(),patterns=scanner.load_patterns(ROOT/'publication-checks02/tools/secret-patterns.json'),digest=lambda ignored:None)
  STATE['candidate']={'files_scanned':scan.files_scanned,'blocking':[normalized(r) for r in scan.blocking],
   'warnings':[normalized(r) for r in scan.warnings],'coverage':scan.coverage,'problem_count':len(scan.problems),
   'truncated_count':len(scan.truncated),'allowlisted_count':len(scan.allowlisted),
   'no_blocking_findings':not scan.blocking,'security_verified':False}
  for ordinal,annotation in enumerate(annotations['rows']):
   key=(annotation['path'],annotation['line'],annotation['scanner_category'])
   blocks=[normalized(r) for r in scan.blocking if (r['path'],r['line'],r.get('pattern'))==key]
   warnings=[normalized(r) for r in scan.warnings if (r['path'],r['line'],r.get('pattern'))==key]
   disposition=('BLOCK_AND_WARNING' if blocks and warnings else 'REMAINING_BLOCK' if blocks else
    'WARNING_UNVERIFIED' if warnings and all(r['classification']=='digest-metadata' and r['status']=='UNVERIFIED' for r in warnings) else
    'OTHER_WARNING' if warnings else 'NO_SAME_LOCATION_ROW')
   STATE['original26_comparison'].append({'annotation_ordinal':ordinal,'path':key[0],'line':key[1],'rule':key[2],
    'remaining_block_count':len(blocks),'warning_count':len(warnings),'disposition':disposition,
    'identity_scope':'Path, line and rule only. Original value free receipt cannot establish per value identity; no cleared credential claim.'})
  assert scan.files_scanned==225 and not scan.problems and not scan.truncated and not scan.allowlisted
  for row,item in zip(STATE['inputs'],inputs):
   row['after_matches']=sha(admitted(tree/PurePosixPath(item['path'])).read_bytes())==item['sha256']
  STATE['pins_unchanged']=all(sha(admitted(ROOT/name).read_bytes())==digest for name,digest in PINS.items())
  assert STATE['pins_unchanged'] and all(r['after_matches'] for r in STATE['inputs'])
  STATE['complete']=True
 except BaseException as error:
  STATE['errors'].append(type(error).__name__)
 finally:
  STATE['elapsed_seconds']=time.monotonic()-started
  try:
   with OUT.open('x',encoding='utf-8',newline='\n') as stream:
    json.dump(STATE,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
   published=True;digest=sha(OUT.read_bytes())
  except BaseException as error:published=False;digest=None;STATE['publication_error_class']=type(error).__name__
  print(json.dumps({'complete':STATE['complete'] and published,'publication_complete':published,
   'publication_error_class':STATE['publication_error_class'],'result_sha256':digest,'errors':STATE['errors'],
   'remaining_blocks':len(STATE['candidate']['blocking']) if STATE['candidate'] else None,
   'warnings':len(STATE['candidate']['warnings']) if STATE['candidate'] else None,'security_verified':False}))
 return 0 if STATE['complete'] and published else 1
if __name__=='__main__':raise SystemExit(main())
