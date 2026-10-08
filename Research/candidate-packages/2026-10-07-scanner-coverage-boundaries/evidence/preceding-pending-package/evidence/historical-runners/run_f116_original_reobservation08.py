"""One exact original product file, static native SQL scan only. Parent admission required."""
import hashlib,json,os,pathlib,signal,stat,subprocess,sys,tempfile,time
ROOT=pathlib.Path('<temp>/eg-m5-task-executor-20261007')
TARGET=pathlib.Path('HermesAirflow/vextrum/src/scout/bucket_builder.py')
TARGET_PIN='2af79ae7abc22b2b89d544cc0191e22c59d8e17a97c89a70e894e33aedd191b2'
CONFIG=ROOT/'sql-midparenthetical-controls08/sql-only-candidate08.yml'
CONFIG_PIN='26b68905e01fcf08bbb60dbe7d028fc79ece6dfe7b2210d97b61ae954029e963'
DEPS=pathlib.Path('<temp>/eg-real-scanners-20261006/deps')
PYTHON=pathlib.Path('/usr/bin/python3.11');SCANNER=DEPS/'bin/pysemgrep'
PYTHON_PIN='bb201b99f0bd0937dec9840bfb726629a29cc1cd816b177dc7061ccdae30058c'
SCANNER_PIN='7d05a95a6fe4ca18376a1028dea1dec8ac0d7bbf13c57bfca9af2ef994ed9a8d'
RULES={'hermes-sql-built-from-strings','hermes-sql-string-from-caller','hermes-sql-built-from-parameter','hermes-sqlalchemy-text-from-strings'}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def guarded(path):
    for item in (path,*path.parents):
        if stat.S_ISLNK(os.lstat(item).st_mode):raise ValueError('symlink_scope')
    return path

def source_digest():
    target=guarded(TARGET)
    with target.open('rb') as handle:data=handle.read(4194305)
    if len(data)>4194304:raise ValueError('source_size')
    return hashlib.sha256(data).hexdigest(),len(data)
def members(group):
    rows=[]
    for entry in pathlib.Path('/proc').iterdir():
        if not entry.name.isdigit():continue
        try:
            data=(entry/'stat').read_text();parts=data[data.rfind(')')+2:].split()
            if int(parts[2])==group and parts[0]!='Z':rows.append(int(entry.name))
        except (OSError,ValueError,IndexError):pass
    return rows
def safe_category(value,allowed):return value if isinstance(value,str) and value in allowed else 'unregistered_category'
def position(value):return value if type(value) is int and value>0 else None
def metadata(parsed,report,root):
    results=parsed.get('results') if isinstance(parsed,dict) else None
    errors=parsed.get('errors') if isinstance(parsed,dict) else None
    paths=parsed.get('paths') if isinstance(parsed,dict) else None
    report['json_shape']=type(parsed).__name__
    report['counts']={'matches':len(results) if isinstance(results,list) else None,'errors':len(errors) if isinstance(errors,list) else None,'scanned':None,'skipped':None}
    violations=[]
    def registered(raw):
        if not isinstance(raw,str):return False
        try:return (pathlib.Path(raw) if pathlib.Path(raw).is_absolute() else root/raw).resolve()==TARGET.resolve()
        except (ValueError,OSError):return False
    if isinstance(results,list):
        for item in results:
            row={'registered_target':False,'rule_id':None,'start_line':None,'end_line':None,'overlaps_registered_f116_range':None,'classification':'UNVERIFIED'}
            if isinstance(item,dict):
                row['registered_target']=registered(item.get('path'))
                rule=item.get('check_id');row['rule_id']=rule if isinstance(rule,str) and rule in RULES else None
                start=item.get('start');row['start_line']=position(start.get('line')) if isinstance(start,dict) else None
                end=item.get('end');row['end_line']=position(end.get('line')) if isinstance(end,dict) else None
                if row['start_line'] is not None and row['end_line'] is not None:row['overlaps_registered_f116_range']=row['start_line']<=2934<=row['end_line']
            report['matches'].append(row)
            if not row['registered_target'] or row['rule_id'] is None or row['start_line'] is None or row['end_line'] is None or row['end_line']<row['start_line']:violations.append('finding_metadata')
    if isinstance(errors,list):
        for item in errors:
            row={'shape':type(item).__name__,'category':'unregistered_category','severity':'unregistered_category','registered_target':False,'start_line':None}
            if isinstance(item,dict):
                row['category']=safe_category(item.get('type'),{'Parse error','Syntax error','Timeout','SemgrepError','Semgrep internal error','PartialParsing','PatternParseError','RuleParseError','Too many matches'})
                row['severity']=safe_category(item.get('level'),{'warn','warning','error','info'})
                row['registered_target']=registered(item.get('path'))
                spans=item.get('spans')
                if isinstance(spans,list) and spans and isinstance(spans[0],dict):
                    start=spans[0].get('start');row['start_line']=position(start.get('line')) if isinstance(start,dict) else None
            report['scanner_errors'].append(row)
    scanned=paths.get('scanned') if isinstance(paths,dict) else None
    skipped=paths.get('skipped') if isinstance(paths,dict) else None
    report['skipped_field_present']=isinstance(paths,dict) and 'skipped' in paths
    report['counts']['scanned']=len(scanned) if isinstance(scanned,list) else None
    report['counts']['skipped']=len(skipped) if isinstance(skipped,list) else None
    if isinstance(skipped,list):
        for item in skipped:
            row={'shape':type(item).__name__,'registered_target':False,'category':'unregistered_category'}
            if isinstance(item,dict):
                row['registered_target']=registered(item.get('path'))
                row['category']=safe_category(item.get('reason'),{'size_limit','binary','excluded_by_config','excluded_by_flags','gitignore','semgrepignore','dotfile','nonexistent','analysis_failed','timeout'})
            elif isinstance(item,str):row['registered_target']=registered(item)
            report['skipped'].append(row)
    report['explicit_target_exact']=isinstance(scanned,list) and len(scanned)==1 and registered(scanned[0])
    report['validation_issues']=violations
    if not isinstance(results,list) or not isinstance(errors,list) or not isinstance(paths,dict):raise ValueError('report_shape')
    if not isinstance(scanned,list) or (skipped is not None and not isinstance(skipped,list)):raise ValueError('paths_shape')
    if violations:raise ValueError('finding_metadata')
    if not report['explicit_target_exact'] or errors or skipped:raise ValueError('incomplete_scan')
def main():
    report={'schema_version':1,'complete':False,'attempted':False,'registered_sha256':TARGET_PIN,'target_repository':'HermesAirflow','target_path':'vextrum/src/scout/bucket_builder.py','storage':'Original Windows filesystem via WSL /mnt/c, no product source copy','matches':[],'scanner_errors':[],'skipped':[],'errors':[],'cleanup_errors':[],'invoked':[],'product_execution':0,'model_calls':0,'interpretation':'F116 original whole-file candidate reobservation only; registered prior nonSQL warning location2934 tested, any current match UNVERIFIED; no product execution or M3 pass.'}
    root=None;proc=None
    try:
        if sys.version_info[:2]!=(3,11):raise ValueError('supervisor_version')
        gate_result=ROOT/'sql-midparenthetical8-matched-results08.json'
        gate_path=ROOT/'independent-sql-midparenthetical8-results08-review01.json'
        if digest(gate_path)!='e0f48622cac7f891b4458c80b48897240b83b6b8ff3b4463e4cf3298af33d7db':raise ValueError('changed_controls_review_pin')
        gate=json.loads(gate_path.read_text())
        if gate.get('accepted') is not True or gate.get('result_sha256')!=digest(gate_result) or gate.get('config_sha256')!=CONFIG_PIN or gate.get('case_count')!=8 or gate.get('arm_count')!=2:raise ValueError('changed_controls_not_accepted')
        report['changed_controls_review_sha256']=digest(gate_path)
        for name,pin in [('f116-original05-results01.json','82eec53fb1b6aa3705c69de130d3401e08f149610886e5210a65654123959901'),('independent-f116-failed05-ast-metadata02.json','cb39bc8c9262d4c485e4ea3452033022fd7d29ab88dc6c18b9c12ac4c6c99382'),('sql-structural11-results07.json','f062cb08d80614b95fffa9916ca1de494a3130787fced80ac1644caeaf692672'),('independent-fstruct10-error-source-proof-and12-oracle01.json','16e5f516ea22846d0e729e0c8c24a91a8bf5fe6aab9b1a9c74156eef09a1594f'),('f116-original07-results01.json','6cf512a5a17cff1dd195a4e3d03c8efcefbaa990bf73c9cb4e38e7dfc3c54dcf'),('independent-f116-failed07-lexical-guard-metadata03.json','47efeaa9e9fd59f1362bea3d1c5f0360846b9be369cfda5baaaed32537048686')]:
            if digest(ROOT/name)!=pin:raise ValueError('prior_scope_evidence_pin')
        report['prior05_precision_failed_receipt_preserved']=True
        report['original11failed_oracle_preserved']=True

        if digest(PYTHON)!=PYTHON_PIN or digest(SCANNER)!=SCANNER_PIN or digest(CONFIG)!=CONFIG_PIN:raise ValueError('launch_pin')
        before,size=source_digest();report.update(current_sha256=before,source_bytes=size)
        if before!=TARGET_PIN:raise ValueError('changed_scope')
        root=pathlib.Path(tempfile.mkdtemp(prefix='eg-m3-f116-original08-20261008-',dir='/tmp'));os.chmod(root,0o700)
        home=root/'private-home';home.mkdir(mode=0o700)
        config=root/'rules.yml';config.write_bytes(CONFIG.read_bytes());os.chmod(config,0o600)
        if digest(config)!=CONFIG_PIN:raise ValueError('local_config_pin')
        report['intent']={'native_root':str(root),'target':str(TARGET),'config_path':str(config),'private_files':[str(home/'.semgrep/semgrep.log'),str(home/'.semgrep/settings.yml')]}
        with (ROOT/'f116-original08-intent01.json').open('x') as out:json.dump(report['intent'],out)
        env={'PATH':str(DEPS/'bin')+':/usr/bin:/bin','HOME':str(home),'LANG':'C.UTF-8','PYTHONPATH':str(DEPS),'PYTHONDONTWRITEBYTECODE':'1','SEMGREP_SEND_METRICS':'off','SEMGREP_ENABLE_VERSION_CHECK':'0'}
        executable=[str(PYTHON),'-B','-X','utf8',str(SCANNER)]
        commands=[('version',executable+['--version'],15),('scan',executable+['--config',str(config),'--metrics','off','--disable-version-check','--timeout','30','--timeout-threshold','2','--jobs','1','--no-git-ignore','--no-rewrite-rule-ids','--max-target-bytes','1000000','--json',str(TARGET)],90)]
        for stage,command,bound in commands:
            if stage=='scan':report['attempted']=True
            receipt={'stage':stage,'bound_seconds':bound};report['invoked'].append(receipt)
            started=time.monotonic();proc=subprocess.Popen(command,cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True);receipt['pgid']=proc.pid
            try:
                with (ROOT/('f116-original08-'+stage+'-identity01.json')).open('x') as out:json.dump({'pgid':proc.pid,'native_root':str(root)},out)
                try:stdout,stderr=proc.communicate(timeout=bound)
                except subprocess.TimeoutExpired as error:
                    partial=error.output or b'';partial_err=error.stderr or b''
                    receipt.update(timeout=True,partial_stdout_bytes=len(partial),partial_stderr_bytes=len(partial_err),partial_stdout_sha256=hashlib.sha256(partial).hexdigest(),partial_stderr_sha256=hashlib.sha256(partial_err).hexdigest(),seconds=round(time.monotonic()-started,6));raise
                receipt.update(exit=proc.returncode,stdout_bytes=len(stdout),stderr_bytes=len(stderr),stdout_sha256=hashlib.sha256(stdout).hexdigest(),stderr_sha256=hashlib.sha256(stderr).hexdigest(),seconds=round(time.monotonic()-started,6))
                if stage=='version':
                    if proc.returncode!=0 or stdout.decode('utf8').strip()!='1.179.0':raise ValueError('scanner_version')
                    report['observed_semgrep']='1.179.0'
                else:
                    metadata(json.loads(stdout),report,root)
                    if proc.returncode!=0:raise ValueError('scanner_exit')
                    report['config_unchanged']=digest(config)==CONFIG_PIN
                del stdout,stderr
            finally:
                group=receipt['pgid'];receipt['group_members_before_cleanup']=len(members(group))
                if members(group):
                    try:os.killpg(group,signal.SIGKILL)
                    except ProcessLookupError:pass
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:report['cleanup_errors'].append('retained_wait_timeout')
                deadline=time.monotonic()+5
                while members(group) and time.monotonic()<deadline:time.sleep(.1)
                receipt['remaining_group_members']=len(members(group))
                if receipt['remaining_group_members']:report['cleanup_errors'].append('owned_group_remaining')
                for pipe in (proc.stdout,proc.stderr):pipe.close()
                proc=None
        report['complete']=report['attempted'] and report.get('config_unchanged') is True and not report['cleanup_errors']
    except Exception as error:report['errors'].append(type(error).__name__)
    finally:
        try:
            after,size=source_digest();report['after_sha256']=after;report['source_unchanged']=after==TARGET_PIN
        except Exception as error:report['errors'].append('after_hash:'+type(error).__name__);report['source_unchanged']=False
        if root is not None:
            files=[root/'private-home/.semgrep/semgrep.log',root/'private-home/.semgrep/settings.yml']
            for path in files:
                try:path.unlink(missing_ok=True)
                except Exception as error:report['cleanup_errors'].append('private_file:'+type(error).__name__)
            report['registered_private_files_absent']=all(not path.exists() for path in files)
        report['complete']=report['complete'] and report.get('source_unchanged') is True and report.get('registered_private_files_absent') is True and not report['errors'] and not report['cleanup_errors']
        report['registered_f116_warning_present']=any(row['overlaps_registered_f116_range'] is True for row in report['matches']) if report['attempted'] and report.get('explicit_target_exact') is True else None
        report['f116_precision_observed']=report['complete'] and report['registered_f116_warning_present'] is False
        with (ROOT/'f116-original08-results01.json').open('x') as out:json.dump(report,out,indent=2)
        print(json.dumps({'complete':report['complete'],'attempted':report['attempted'],'counts':report.get('counts'),'errors':report['errors'],'cleanup_errors':report['cleanup_errors']}))
    return 0 if report['complete'] else 1
if __name__=='__main__':raise SystemExit(main())
