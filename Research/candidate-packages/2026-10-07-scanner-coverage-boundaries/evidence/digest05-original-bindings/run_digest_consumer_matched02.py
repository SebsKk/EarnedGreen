"""Prospective matched actual gate consumers, with independently frozen dispatch probes."""
import hashlib,json,os,shutil,stat,subprocess,sys,time
from pathlib import Path
R=Path(__file__).absolute().parent
B=R/'digest-consumer-preparation02'
OUT=R/'digest-consumer-results02'
PINS={
 'digest-consumer-dispatch-behaviour-oracle01.json':'ac23da6e07b48ae196016903a6059ee16464db72d9929716c0790d4acc007363',
 'digest-consumer-dispatch-negative-oracle01.json':'1d2275df9a29bf107310522d65d94d2a853a3828efcbd720bce5fc0941ec0069',
 'consumer_worker_digest01.py':'b4c938a5938570f9ec3130cba54baf682b7f9fd945d212ecda4bc5061f0f4aba',
 'parser-consumer2-preparation01/consumer_worker.py':'3cf6dfdd24098cd793ddccee38166b77963d4f672cf69b9621d367fb9557b158',
 'digest-metadata-invented-artifact01.py':'b107d21e2ea1c8d1ae818354fac65b1fd91eac6af1256e2937f24b3002491cad',
 'digest-consumer-preparation02/fixtures/mixed.py':'06e9706f9b57a8779f3f3efb9a8d3d2f55d2a540f69570648516c9e5bbbce2e6',
}
COMMON={'secret_scan.py':'53c554adbfeaace881bfb7ce292ea3156ac389c2f407222b3564aae936532f60','secret-patterns.json':'c163206c6dc6a05aabad9983ae953efe4bbb876661213bd72668766f2fc424a5','harness_checks.py':'695cb634ac175ac6e539ec198e0282f5de9adeaccced2f570753776a686dc707'}
GATES={'original':'4c2d2b227d4b43a3ca1f3259d0c8a72653c4f15ee7fb14295c424bef42319db0','derived':'42175070e6dfa745442e2c624dd81db731bbbe3994b0111c057d31d4e73e7f6e'}
for arm in GATES:
 for name,digest in dict(COMMON,**{'pre_submit_gate.py':GATES[arm]}).items():PINS[f'digest-consumer-preparation02/{arm}/{name}']=digest
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest_text(text):return hashlib.sha256(text.encode()).hexdigest()
def plain(path):
 path=Path(path).absolute()
 if not path.is_relative_to(R) or '..' in path.parts:raise RuntimeError('Containment')
 for parent in (path,*path.parents):
  try:info=os.lstat(parent)
  except FileNotFoundError:continue
  if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:raise RuntimeError('ReparsePath')
 return path
def safe_matches(rows):
 return [{k:r.get(k) for k in ('path','line','pattern','classification','status','severity','kind','where')}|{'fingerprint_sha256':digest_text(r['fingerprint'])} for r in rows]
def safe_actual(actual):
 section=actual['section']
 return dict(changed=actual['changed'],module_origin_checks=actual['module_origin_checks'],captured_warning_stream_matches_returned_warnings=actual['captured_warning_stream_matches_returned_warnings'],stdout_bytes=actual['stdout_bytes'],
  failures=[dict(id=f['id'],reason_sha256=digest_text(f['reason'])) for f in actual['failures']],
  warnings=[dict(id=w['id'],reason_sha256=digest_text(w['reason']),explicit_unverified='UNVERIFIED' in w['reason'] or 'unverified' in w['reason']) for w in actual['warnings']],
  section=dict(status=section['status'],files_scanned=section['files_scanned'],findings=safe_matches(section['findings']),warnings=safe_matches(section.get('warnings',[])),coverage_limits=section['coverage_limits'],truncated=section['truncated'],allowlisted_count=len(section['allowlisted']),
               personal=dict(status=section['personal_data']['status'],findings_count=len(section['personal_data']['findings']),warnings_count=len(section['personal_data']['warnings']),allowlisted_count=len(section['personal_data']['allowlisted']))))
packet=dict(complete=False,passed=False,errors=[],cleanup_errors=[],pins=PINS,scope='Two matched actual consumers: original gate versus scratch generic dispatch, same digest05 scanner and one invented mixed fixture; eleven pure dispatch probes in derived worker only; no full gate',values_saved=False,fingerprints_saved=False,security_clearance=False,
 cases=[dict(id=arm,attempted=False,actual=None,dispatch=None,passed=False,errors=[]) for arm in GATES])
started=time.monotonic();created=False
try:
 if OUT.exists():raise RuntimeError('FreshOutputRequired')
 if sys.version_info[:2]!=(3,11) or not sys.flags.isolated or not sys.dont_write_bytecode or sha(Path(sys.executable))!='5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec':raise RuntimeError('PythonPinMismatch')
 for name,digest in PINS.items():
  if sha(plain(R/name))!=digest:raise RuntimeError('InputPinMismatch')
 oracle=json.loads((R/'digest-consumer-dispatch-behaviour-oracle01.json').read_text())
 negatives=json.loads((R/'digest-consumer-dispatch-negative-oracle01.json').read_text())
 if [c['id'] for c in oracle['controls']]!=['UNCHANGED_GATE','PROPOSED_GENERIC_DISPATCH'] or len(negatives['cases'])!=11:raise RuntimeError('OracleIdentity')
 value=sha(R/'digest-metadata-invented-artifact01.py')
 fp=value[:4]+':len='+str(len(value))+':sha256='+digest_text(value)[:12]
 plain(OUT);OUT.mkdir();created=True
 home=OUT/'private-home';home.mkdir()
 env={**{k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP') if k in os.environ},'HOME':str(home),'USERPROFILE':str(home),'PYTHONDONTWRITEBYTECODE':'1','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_SYSTEM':os.devnull,'GIT_CEILING_DIRECTORIES':str(OUT)}
 for row,expected in zip(packet['cases'],oracle['controls']):
  try:
   if time.monotonic()-started>25:raise TimeoutError('ArmDeadline')
   arm=row['id'];modules=OUT/(arm+'-modules');work=OUT/(arm+'-work');modules.mkdir();(work/'src').mkdir(parents=True)
   for name in [*COMMON,'pre_submit_gate.py']:
    shutil.copyfile(plain(B/arm/name),plain(modules/name))
    if sha(modules/name)!=PINS[f'digest-consumer-preparation02/{arm}/{name}']:raise RuntimeError('CopiedModulePin')
   row['module_pins']={name:sha(modules/name) for name in [*COMMON,'pre_submit_gate.py']}
   logical=oracle['logical_path']
   if logical!='src/invented_digest_and_credential.py':raise RuntimeError('FixturePath')
   shutil.copyfile(plain(B/'fixtures/mixed.py'),plain(work/logical))
   row['fixture_sha256']=sha(work/logical)
   if row['fixture_sha256']!=PINS['digest-consumer-preparation02/fixtures/mixed.py']:raise RuntimeError('CopiedFixturePin')
   (work/'.agentic/baseline-workspace').mkdir(parents=True)
   (work/'.agentic/baseline-record.json').write_text(json.dumps({'snapshot':'complete','path':'baseline-workspace'}),encoding='utf-8')
   worker=R/('parser-consumer2-preparation01/consumer_worker.py' if arm=='original' else 'consumer_worker_digest01.py')
   descriptor=dict(module_root=str(modules),work=str(work),logical_path=logical,format='python',sentinel_fingerprints=[fp])
   row['attempted']=True;t=time.monotonic()
   try:
    proc=subprocess.run([sys.executable,'-B','-I','-X','utf8',str(worker)],input=json.dumps(descriptor).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=work,env=env,timeout=8)
    row['worker']=dict(returncode=proc.returncode,reaped=True,seconds=time.monotonic()-t,stdout_bytes=len(proc.stdout),stderr_bytes=len(proc.stderr),stdout_sha256=hashlib.sha256(proc.stdout).hexdigest(),stderr_sha256=hashlib.sha256(proc.stderr).hexdigest())
   except subprocess.TimeoutExpired as exc:
    row['worker']=dict(timeout=True,reaped=True,seconds=time.monotonic()-t,stdout_bytes=len(exc.stdout or b''),stderr_bytes=len(exc.stderr or b''),stdout_sha256=hashlib.sha256(exc.stdout or b'').hexdigest(),stderr_sha256=hashlib.sha256(exc.stderr or b'').hexdigest());raise
   decoded=json.loads(proc.stdout)
   actual=decoded if arm=='original' else decoded.get('actual')
   if arm=='derived':row['dispatch']=decoded.get('dispatch');row['worker_errors']=decoded.get('errors')
   if actual is not None:row['actual']=safe_actual(actual)
   if proc.returncode or proc.stderr or actual is None:raise RuntimeError('WorkerFailed')
   section=actual['section']
   if actual['changed']!=[logical] or not actual['module_origin_checks'] or not actual['captured_warning_stream_matches_returned_warnings'] or actual['stdout_bytes']:raise RuntimeError('ActualConsumerIdentity')
   if [f['id'] for f in actual['failures']]!=expected['expected_failure_ids'] or [w['id'] for w in actual['warnings']]!=expected['expected_warning_ids']:raise RuntimeError('VerdictMismatch')
   if not actual['failures']:raise RuntimeError('CredentialBlockLost')
   if section['status']!='scanned' or section['files_scanned']!=1 or section['truncated'] or section['allowlisted']:raise RuntimeError('ScanState')
   for rows,key in [(section['findings'],'expected_findings')]:
    if len(rows)!=len(expected[key]) or any(any(r.get(k)!=v for k,v in e.items()) or r['path']!=logical or r['where']!='change' or r['fingerprint']!=fp for r,e in zip(rows,expected[key])):raise RuntimeError('FindingIdentity')
   metadata=section.get('warnings',[])
   if len(metadata)!=expected['expected_section_metadata_warnings']:raise RuntimeError('MetadataWarningCount')
   if metadata and (any(metadata[0].get(k)!=v for k,v in expected['expected_metadata_warning'].items()) or metadata[0]['fingerprint']!=fp or metadata[0]['path']!=logical):raise RuntimeError('MetadataWarningIdentity')
   coverage=section['coverage_limits']
   if len(coverage)!=1 or coverage[0].get('path')!=logical or coverage[0].get('line')!=1 or not coverage[0].get('reason','').startswith('UNVERIFIED digest metadata:'):raise RuntimeError('CoverageLost')
   personal=section['personal_data']
   if personal['status']!='scanned' or personal['findings'] or personal['warnings'] or personal['allowlisted']:raise RuntimeError('PersonalState')
   if arm=='derived':
    if decoded['errors'] or [d['id'] for d in decoded['dispatch']]!=[c['id'] for c in negatives['cases']] or not all(d['attempted'] and d['passed'] and not d['error'] and d['actual'] is e['expected_warning'] for d,e in zip(decoded['dispatch'],negatives['cases'])):raise RuntimeError('NegativeDispatchControl')
   if value in json.dumps(decoded):raise RuntimeError('FullValueLeak')
   row['modules_unchanged']=all(sha(modules/name)==digest for name,digest in row['module_pins'].items())
   row['fixture_unchanged']=sha(work/logical)==row['fixture_sha256']
   if not row['modules_unchanged'] or not row['fixture_unchanged']:raise RuntimeError('ExecutedInputsChanged')
   row['passed']=True
  except Exception as exc:row['errors'].append(type(exc).__name__)
 packet['inputs_unchanged']=all(sha(plain(R/n))==h for n,h in PINS.items())
 packet['complete']=all(r['attempted'] and r.get('worker',{}).get('reaped') for r in packet['cases'])
 packet['passed']=packet['complete'] and packet['inputs_unchanged'] and all(r['passed'] for r in packet['cases'])
except Exception as exc:packet['errors'].append(type(exc).__name__)
finally:
 if created:
  for name in ['original-modules','derived-modules','original-work','derived-work','private-home']:
   try:
    target=plain(OUT/name)
    if target.exists():shutil.rmtree(target)
    if target.exists():raise RuntimeError('CleanupIncomplete')
   except Exception as exc:packet['cleanup_errors'].append(type(exc).__name__)
 packet['passed']=packet['passed'] and not packet['errors'] and not packet['cleanup_errors']
 packet['seconds']=time.monotonic()-started
 destination=OUT/'results.json' if created else R/('digest-consumer-preflight-failure01-'+str(time.time_ns())+'.json')
 with destination.open('x',encoding='utf-8',newline='\n') as handle:json.dump(packet,handle,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
print(json.dumps(dict(complete=packet['complete'],passed=packet['passed'],errors=packet['errors'],cleanup_errors=packet['cleanup_errors'],result_sha256=sha(destination),security_clearance=False)))
raise SystemExit(0 if packet['passed'] else 1)
