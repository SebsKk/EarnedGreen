"""Two frozen fictional actual gate consumers; parent admission required."""
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PYTHON_SHA='5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec'
ORACLE_SHA='ee8a65634b0b33e900456980436d30517139099496e4d3a09d12844cfff359f7'
WORKER_SHA='3cf6dfdd24098cd793ddccee38166b77963d4f672cf69b9621d367fb9557b158'
SCANNER=ROOT.parent/'secret_scan_parser_candidate05.py'
SCANNER_SHA='badfd22f6884d89a4461b0fd6c149366e205a7f8a48f40db3f1c9c12a4d74a62'
REPO=Path('<earned-green>/awbp')
DEPS={'pre_submit_gate.py':'8c77b66ce537f4732d8fb2566c0f3643a2c826a5d85d45ddffeb026ba701b5c0','harness_checks.py':'695cb634ac175ac6e539ec198e0282f5de9adeaccced2f570753776a686dc707','secret-patterns.json':'e329c9f7e00bc01fc4ca3db9c0fe41d1f7d121b70c8f91520466c18b484ab777'}
OUT=ROOT/'run-results02'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):
    with p.open('x',encoding='utf8') as f:json.dump(d,f,indent=2)
def main():
    report={'complete':False,'passed':False,'case_count':2,'cases':[],'errors':[],'cleanup_errors':[],'scope':'Only two new parser05 actual gate/changed_files consumers, not full gate or API suite'}
    started=time.monotonic();created=False
    try:
        assert sys.version_info[:2]==(3,11) and sys.dont_write_bytecode and sys.flags.isolated
        assert sha(Path(sys.executable))==PYTHON_SHA and sha(ROOT/'oracle.json')==ORACLE_SHA
        assert sha(ROOT/'consumer_worker.py')==WORKER_SHA and sha(SCANNER)==SCANNER_SHA
        assert not OUT.exists()
        oracle=json.loads((ROOT/'oracle.json').read_text(encoding='utf8'))
        assert [c['id'] for c in oracle['cases']]==['PCONS01-known-nested','PCONS02-unknown-mapping-key']
        for case in oracle['cases']:
            report['cases'].append({'id':case['id'],'source_sha256':case['source_sha256'],'attempted':False,'actual':None,'passed':False,'errors':[]})
        for name,digest in DEPS.items():assert sha(REPO/name)==digest
        OUT.mkdir();created=True
        home=OUT/'private-home';home.mkdir();modules=OUT/'modules';modules.mkdir()
        for name,digest in DEPS.items():
            (modules/name).write_bytes((REPO/name).read_bytes());assert sha(modules/name)==digest
        (modules/'secret_scan.py').write_bytes(SCANNER.read_bytes());assert sha(modules/'secret_scan.py')==SCANNER_SHA
        env={**{k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP') if k in os.environ},'HOME':str(home),'USERPROFILE':str(home),'PYTHONDONTWRITEBYTECODE':'1','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_SYSTEM':os.devnull,'GIT_CEILING_DIRECTORIES':str(ROOT)}
        for case,row in zip(oracle['cases'],report['cases']):
            try:
                assert time.monotonic()-started<25
                logical=case['logical_path'];assert logical in ('src/known_nested.py','src/unknown_mapping.py')
                fixture=ROOT/case['fixture_file'];assert sha(fixture)==case['source_sha256']
                work=OUT/case['id'];(work/'src').mkdir(parents=True)
                (work/logical).write_bytes(fixture.read_bytes())
                (work/'.agentic/baseline-workspace').mkdir(parents=True)
                write(work/'.agentic/baseline-record.json',{'snapshot':'complete','path':'baseline-workspace'})
                desc={'module_root':str(modules),'work':str(work),'logical_path':logical,'format':'python','sentinel_fingerprints':case['sentinel_fingerprints']}
                row['attempted']=True;t=time.monotonic()
                try:
                    p=subprocess.run([sys.executable,'-B','-I','-X','utf8',str(ROOT/'consumer_worker.py')],input=json.dumps(desc).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=work,env=env,timeout=8)
                    row['worker']={'returncode':p.returncode,'reaped':True,'elapsed_seconds':round(time.monotonic()-t,6),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr),'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest()}
                except subprocess.TimeoutExpired as exc:
                    row['worker']={'timeout':True,'reaped':True,'elapsed_seconds':round(time.monotonic()-t,6),'stdout_bytes':len(exc.stdout or b''),'stderr_bytes':len(exc.stderr or b''),'stdout_sha256':hashlib.sha256(exc.stdout or b'').hexdigest(),'stderr_sha256':hashlib.sha256(exc.stderr or b'').hexdigest()}
                    raise
                assert p.returncode==0 and not p.stderr
                actual=json.loads(p.stdout);row['actual']=actual
                section=actual['section'];assert actual['changed']==[logical] and actual['module_origin_checks'] and actual['captured_warning_stream_matches_returned_warnings'] and actual['stdout_bytes']==0
                assert section['status']=='scanned' and section['files_scanned']==1 and not section['truncated'] and not section['allowlisted']
                personal=section['personal_data'];assert personal['status']=='scanned' and personal['files_scanned']==1 and not personal['findings'] and not personal['warnings'] and not personal['allowlisted']
                findings=[{k:r[k] for k in ('path','line','pattern','fingerprint')} for r in section['findings']]
                assert all(r['where']=='change' for r in section['findings'])
                assert findings==case['expected_findings'] and section['coverage_limits']==case['expected_coverage']
                assert [f['id'] for f in actual['failures']]==case['expected_failure_ids'] and [w['id'] for w in actual['warnings']]==case['expected_warning_ids']
                for finding in findings:
                    assert any(all(str(finding[k]) in f['reason'] for k in ('path','pattern','fingerprint')) and 'line '+str(finding['line']) in f['reason'] for f in actual['failures'])
                row['passed']=True
            except Exception as exc:row['errors'].append(type(exc).__name__)
        assert sha(SCANNER)==SCANNER_SHA
        for name,digest in DEPS.items():assert sha(REPO/name)==digest
        report['complete']=all(r['attempted'] and 'worker' in r and r['worker'].get('reaped') for r in report['cases'])
    except Exception as exc:report['errors'].append(type(exc).__name__)
    finally:
        if created:
            for name in ['PCONS01-known-nested','PCONS02-unknown-mapping-key','modules','private-home']:
                target=OUT/name
                try:
                    assert target.resolve().parent==OUT.resolve() and not target.is_symlink()
                    if target.exists():shutil.rmtree(target)
                    assert not target.exists()
                except Exception as exc:report['cleanup_errors'].append({'target':name,'type':type(exc).__name__})
            report['elapsed_seconds']=round(time.monotonic()-started,6)
            report['passed']=report['complete'] and all(r['passed'] for r in report['cases']) and not report['errors'] and not report['cleanup_errors']
            write(OUT/'results.json',report)
    print(json.dumps({'passed':report['passed'],'complete':report['complete'],'errors':report['errors'],'cleanup_errors':report['cleanup_errors']}))
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())