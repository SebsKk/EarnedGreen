from pathlib import Path
import ast,contextlib,dataclasses,hashlib,importlib.util,io,json,socket,sys,traceback
def main():
    assert sys.version_info[:2]==(3,11) and sys.dont_write_bytecode
    d=json.load(sys.stdin);base=Path(d['module_root']).resolve();work=Path(d['work']).resolve();logical=d['logical_path']
    # Containment only: selected product functions/dependencies are never mocked.
    def guard(event,args):
        if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('network-prohibited')
    sys.addaudithook(guard)
    spec=importlib.util.spec_from_file_location('eg_actual_gate_consumer',base/'pre_submit_gate.py')
    gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate
    stdout=io.StringIO();stderr=io.StringIO()
    with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
        spec.loader.exec_module(gate)
        assert gate._SCAN is not None and not gate.SECRET_SCAN_PROBLEM
        harness=gate._harness_checks();assert harness is not None
        assert Path(gate._SCAN.__file__).resolve()==base/'secret_scan.py' and Path(harness.__file__).resolve()==base/'harness_checks.py'
        baseline=harness.baseline_dir_of(work);assert baseline==work/'.agentic/baseline-workspace'
        changed=harness.changed_files(baseline,work);assert changed==[logical]
        failures,warnings,section=gate._secret_scan(work,None)
    assert not stdout.getvalue()
    expected_stderr=''.join('WARNING: '+w['reason']+'\n' for w in warnings)
    assert stderr.getvalue()==expected_stderr
    text=(work/logical).read_text(encoding='utf-8');fmt=gate._SCAN.parsed_format(logical);assert fmt==d['format']
    contexts=gate._SCAN.contexts(text,fmt,[]);expected=set(d['sentinel_fingerprints']);found={}
    for c in contexts:
        if isinstance(c.value,str) and len(c.value)>=8:
            fp=gate._SCAN.secret_fingerprint(c.value)
            if fp in expected:found[fp]=c.value
    assert set(found)==expected
    report={'changed':changed,'failures':failures,'warnings':warnings,'section':section,'module_origin_checks':True,'stdout_bytes':len(stdout.getvalue().encode()),'stderr_bytes':len(stderr.getvalue().encode()),'stdout_sha256':hashlib.sha256(stdout.getvalue().encode()).hexdigest(),'stderr_sha256':hashlib.sha256(stderr.getvalue().encode()).hexdigest(),'captured_warning_stream_matches_returned_warnings':True}
    assert all(v not in json.dumps(report) and v not in stdout.getvalue() and v not in stderr.getvalue() for v in found.values())
    print(json.dumps(report))
if __name__=='__main__':
    try:main()
    except Exception as e:
        frames=[{'file':Path(t.filename).name,'line':t.lineno} for t in traceback.extract_tb(e.__traceback__) if Path(t.filename).name in ('consumer_worker.py','pre_submit_gate.py','harness_checks.py','secret_scan.py')]
        print(json.dumps({'infrastructure_error_type':type(e).__name__,'frames':frames}),file=sys.stderr);raise SystemExit(2)
