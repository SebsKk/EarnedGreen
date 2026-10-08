"""Bounded local Linux/WSL public static SQL oracle comparator.
Source-only draft: require independent review and one admitted validation before maintenance use.
Inputs are explicitly fictional packet JSON and local public YAML; never execute fixture programs.
"""
import argparse,hashlib,json,os,pathlib,re,signal,subprocess,sys,tempfile,time
RULE_IDS=('hermes-sql-built-from-strings','hermes-sql-string-from-caller','hermes-sql-built-from-parameter','hermes-sqlalchemy-text-from-strings')
OUTPUT_DIR=PACKET=CONFIG=SCANNER=PYTHON=OUTPUT=None
PACKET_PIN=CONFIG_PIN=PYTHON_PIN=SCANNER_PIN=None
SELECTED_CONFIG=None
ARGS=None
CASE_COUNT=None

def arguments():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('semgrep','python','config','packet','output'):
        parser.add_argument('--'+name,type=pathlib.Path,required=True)
    for name in ('scanner-sha256','python-sha256','config-sha256','packet-sha256'):
        parser.add_argument('--'+name,required=True)
    parser.add_argument('--dependency-root',type=pathlib.Path)
    parser.add_argument('--expected-version',default='1.179.0')
    return parser.parse_args()

def configure(args,report):
    global PACKET,CONFIG,SCANNER,PYTHON,PACKET_PIN,CONFIG_PIN,PYTHON_PIN,SCANNER_PIN,SELECTED_CONFIG,CASE_COUNT
    if os.name!='posix' or not pathlib.Path('/proc').is_dir():raise ValueError('linux_process_group_accounting_required')
    PACKET=args.packet.resolve(strict=True);CONFIG=args.config.resolve(strict=True)
    SCANNER=args.semgrep.resolve(strict=True);PYTHON=args.python.resolve(strict=True)
    for pin in (args.scanner_sha256,args.python_sha256,args.config_sha256,args.packet_sha256):
        if re.fullmatch('[0-9a-f]{64}',pin) is None:raise ValueError('pin_shape')
    PACKET_PIN=args.packet_sha256;PYTHON_PIN=args.python_sha256;SCANNER_PIN=args.scanner_sha256
    if digest(CONFIG)!=args.config_sha256:raise ValueError('full_config_pin')
    text=CONFIG.read_text(encoding='utf-8')
    starts=list(re.finditer(r'^  - id: ([A-Za-z0-9_-]+)\s*$',text,re.MULTILINE))
    blocks={}
    for i,match in enumerate(starts):
        ident=match.group(1)
        if ident in blocks:raise ValueError('duplicate_config_rule')
        blocks[ident]=text[match.start():starts[i+1].start() if i+1<len(starts) else len(text)]
    if any(rule not in blocks for rule in RULE_IDS):raise ValueError('required_rule_absent')
    SELECTED_CONFIG=('rules:\n'+''.join(blocks[rule] for rule in RULE_IDS)).encode('utf-8')
    CONFIG_PIN=hashlib.sha256(SELECTED_CONFIG).hexdigest()
    if digest(PACKET)!=PACKET_PIN:raise ValueError('packet_pin')
    packet=json.loads(PACKET.read_text(encoding='utf-8'))
    if set(packet.get('selected_rule_ids',[]))!=set(RULE_IDS) or len(packet.get('selected_rule_ids',[]))!=4:raise ValueError('selected_rule_ids')
    cases=packet.get('cases')
    if not isinstance(cases,list) or not 1<=len(cases)<=200:raise ValueError('case_bounds')
    CASE_COUNT=len(cases)
    for case in cases:
        if re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,100}',case['id']) is None:raise ValueError('case_id')
        if not isinstance(case['source'],str) or len(case['source'].encode('utf-8'))>1000000:raise ValueError('source_bounds')
        for match in case['expected_matches']:
            if match['rule_id'] not in RULE_IDS or type(match['line'])!=int or match['line']<1:raise ValueError('oracle_match_shape')
    report['pins']={'full_config_sha256':args.config_sha256,'selected_four_config_sha256':CONFIG_PIN,'packet_sha256':PACKET_PIN,'python_sha256':PYTHON_PIN,'scanner_sha256':SCANNER_PIN}
    report['case_count']=CASE_COUNT
    report['fixture_execution']=0
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def members(group):
    rows=[]
    for entry in pathlib.Path("/proc").iterdir():
        if not entry.name.isdigit():continue
        try:
            stat=(entry/"stat").read_text();parts=stat[stat.rfind(")")+2:].split()
            if int(parts[2])==group and parts[0]!="Z":rows.append(int(entry.name))
        except (OSError,ValueError,IndexError):pass
    return rows
def main():
    global ARGS,OUTPUT_DIR,OUTPUT
    ARGS=arguments();OUTPUT=ARGS.output.resolve();OUTPUT_DIR=OUTPUT.parent
    if OUTPUT.exists() or not OUTPUT_DIR.is_dir():raise ValueError('output_must_be_fresh_in_existing_directory')
    report={"schema_version":1,"passed":False,"errors":[],"invoked":[],"cases":[],"cleanup_errors":[],"interpretation":"Explicit public static packet only; no product execution, no deployed performance, general security or M3 pass."}
    root=None;targets=[];group=None
    try:
        configure(ARGS,report)
        if sys.version_info[:2]!=(3,11):raise ValueError("supervisor_python_version")
        if CONFIG_PIN.startswith("PENDING_"):raise ValueError("generation_pin_pending")
        if digest(PACKET)!=PACKET_PIN or digest(CONFIG)!=ARGS.config_sha256:raise ValueError("packet_or_config_pin")
        if digest(pathlib.Path(PYTHON))!=PYTHON_PIN or digest(SCANNER)!=SCANNER_PIN:raise ValueError("native_launch_pin")
        packet=json.loads(PACKET.read_text())
        if len(packet["cases"])!=CASE_COUNT or len({c["id"] for c in packet["cases"]})!=CASE_COUNT:raise ValueError("case_count")
        report["cases"]=[{"id":case["id"],"source_sha256":case["source_sha256"],
                          "expected_matches":case["expected_matches"],"classification":case["classification"],
                          "attempted":False,"actual_matches":None,"passed":False,"source_unchanged":None}
                         for case in packet["cases"]]
        case_rows={row["id"]:row for row in report["cases"]}
        report["sanitized_findings"]=[]
        root=pathlib.Path(tempfile.mkdtemp(prefix="eg-public-sql-controls-",dir="/tmp"));os.chmod(root,0o700)
        report['temporary_storage_device']=root.stat().st_dev
        cases_dir=root/"cases";cases_dir.mkdir(mode=0o700)
        home=root/"private-home";home.mkdir(mode=0o700)
        local_config=root/"rules.yml";local_config.write_bytes(SELECTED_CONFIG);os.chmod(local_config,0o600)
        if digest(local_config)!=CONFIG_PIN:raise ValueError("local_config_pin")
        for case in packet["cases"]:
            if case["file"]!=case["id"]+".py" or pathlib.Path(case["file"]).name!=case["file"]:raise ValueError("case_path")
            data=case["source"].encode("utf-8")
            if hashlib.sha256(data).hexdigest()!=case["source_sha256"]:raise ValueError("case_source_pin")
            target=cases_dir/case["file"];target.write_bytes(data);os.chmod(target,0o600);targets.append(target)
        report["intent"]={"native_root":str(root),"targets":[str(p) for p in targets],"config_path":str(local_config),"private_log_paths":[str(home/".semgrep/semgrep.log"),str(home/".semgrep/settings.yml")]}
        with (OUTPUT_DIR/(OUTPUT.stem+"-intent.json")).open("x") as out:json.dump(report["intent"],out)
        env={"PATH":str(SCANNER.parent)+":/usr/bin:/bin","HOME":str(home),"LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","SEMGREP_SEND_METRICS":"off","SEMGREP_ENABLE_VERSION_CHECK":"0"}
        if ARGS.dependency_root is not None:env['PYTHONPATH']=str(ARGS.dependency_root.resolve(strict=True))
        executable=[str(PYTHON),"-B","-X","utf8",str(SCANNER)]
        report["scanner_launch_sha256"]=digest(SCANNER);report["scanner_python_sha256"]=digest(pathlib.Path(PYTHON))
        commands=[("version",executable+["--version"],15),("scan",executable+["--config",str(local_config),"--metrics","off","--disable-version-check","--timeout","30","--timeout-threshold","2","--jobs","1","--no-git-ignore","--no-rewrite-rule-ids","--max-target-bytes","1000000","--json",str(cases_dir)],90)]
        for name,command,bound in commands:
            if name=="scan":
                for row in report["cases"]:row["attempted"]=True
            started=time.monotonic();proc=subprocess.Popen(command,cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True);group=proc.pid
            receipt={"stage":name,"pgid":group,"bound_seconds":bound};report["invoked"].append(receipt)
            try:
                with (OUTPUT_DIR/(OUTPUT.stem+"-"+name+"-identity.json")).open("x") as out:json.dump({"pgid":group,"native_root":str(root)},out)
                stdout,stderr=proc.communicate(timeout=bound)
                receipt.update(exit=proc.returncode,stdout_bytes=len(stdout),stderr_bytes=len(stderr),stdout_sha256=hashlib.sha256(stdout).hexdigest(),stderr_sha256=hashlib.sha256(stderr).hexdigest(),seconds=round(time.monotonic()-started,3))
                if proc.returncode!=0:raise ValueError("scanner_process_exit")
                if name=="version":
                    if stdout.decode("utf-8").strip()!=ARGS.expected_version:raise ValueError("scanner_version")
                    report["observed_semgrep"]=ARGS.expected_version
                else:
                    parsed=json.loads(stdout)
                    report["parsed_report_type"]=type(parsed).__name__
                    results=parsed.get("results") if isinstance(parsed,dict) else None
                    errors=parsed.get("errors") if isinstance(parsed,dict) else None
                    paths=parsed.get("paths") if isinstance(parsed,dict) else None
                    receipt.update(findings_count=len(results) if isinstance(results,list) else None,
                                   errors_count=len(errors) if isinstance(errors,list) else None)
                    expected_targets={p.resolve() for p in targets}
                    registered_paths={p.resolve():p.name for p in targets}
                    collected={c["file"]:[] for c in packet["cases"]}
                    violations=[]
                    if isinstance(results,list):
                        for index,found in enumerate(results):
                            metadata={"index":index,"registered_basename":None,"rule_id":None,"start_line":None}
                            if not isinstance(found,dict):
                                metadata["shape_type"]=type(found).__name__
                                violations.append("finding_shape")
                            else:
                                raw_path=found.get("path")
                                resolved=None
                                if isinstance(raw_path,str):
                                    try:
                                        path=pathlib.Path(raw_path)
                                        resolved=(path if path.is_absolute() else root/path).resolve()
                                    except (OSError,ValueError):
                                        violations.append("finding_path")
                                if resolved in registered_paths:
                                    metadata["registered_basename"]=registered_paths[resolved]
                                else:
                                    metadata["path_type"]=type(raw_path).__name__
                                    metadata["path_sha256"]=hashlib.sha256(raw_path.encode()).hexdigest() if isinstance(raw_path,str) else None
                                    violations.append("unregistered_path")
                                raw_rule=found.get("check_id")
                                if isinstance(raw_rule,str) and raw_rule in packet["selected_rule_ids"]:
                                    metadata["rule_id"]=raw_rule
                                else:
                                    metadata["rule_type"]=type(raw_rule).__name__
                                    metadata["rule_sha256"]=hashlib.sha256(raw_rule.encode()).hexdigest() if isinstance(raw_rule,str) else None
                                    violations.append("unregistered_rule")
                                start_position=found.get("start")
                                line=start_position.get("line") if isinstance(start_position,dict) else None
                                if type(line)==int:
                                    metadata["start_line"]=line
                                else:
                                    metadata["line_type"]=type(line).__name__
                                    violations.append("finding_line")
                                if type(line)==int and line<1:violations.append("finding_line")
                            report["sanitized_findings"].append(metadata)
                            if metadata["registered_basename"] is not None:
                                collected[metadata["registered_basename"]].append(metadata)
                    for case in packet["cases"]:
                        row=case_rows[case["id"]]
                        row["actual_matches"]=[{"rule_id":m["rule_id"],"line":m["start_line"]} for m in collected[case["file"]]] if isinstance(results,list) else None
                        row["source_unchanged"]=digest(cases_dir/case["file"])==case["source_sha256"]
                    report["finding_validation_issues"]=violations
                    if not isinstance(parsed,dict) or not isinstance(results,list) or not isinstance(errors,list) or not isinstance(paths,dict):raise ValueError("report_shape")
                    scanned=paths.get("scanned");skipped=paths.get("skipped")
                    receipt.update(scanned_count=len(scanned) if isinstance(scanned,list) else None,
                                   skipped_field_present="skipped" in paths,
                                   reported_skipped_count=None if skipped is None else len(skipped) if isinstance(skipped,list) else None)
                    if not isinstance(scanned,list) or any(not isinstance(p,str) for p in scanned):raise ValueError("scanned_shape")
                    if skipped is not None and not isinstance(skipped,list):raise ValueError("skipped_shape")
                    actual_targets={(pathlib.Path(p) if pathlib.Path(p).is_absolute() else root/p).resolve() for p in scanned}
                    receipt["explicit_targets_exact"]=actual_targets==expected_targets
                    if violations:raise ValueError("finding_validation")
                    if actual_targets!=expected_targets or errors or skipped:raise ValueError("incomplete_scan")
                    for case in packet["cases"]:
                        row=case_rows[case["id"]]
                        actual=sorted({(m["rule_id"],m["line"]) for m in row["actual_matches"]})
                        expected=sorted({(m["rule_id"],m["line"]) for m in case["expected_matches"]})
                        row["actual_matches"]=[{"rule_id":rule,"line":line} for rule,line in actual]
                        row["passed"]=actual==expected
                    report["config_unchanged"] = digest(local_config)==CONFIG_PIN
                    report['inputs_unchanged'] = digest(CONFIG)==ARGS.config_sha256 and digest(PACKET)==PACKET_PIN and digest(SCANNER)==SCANNER_PIN and digest(PYTHON)==PYTHON_PIN
            except subprocess.TimeoutExpired as expired:
                partial=expired.output or b"";partial_err=expired.stderr or b""
                receipt.update(timeout=True,seconds=round(time.monotonic()-started,3),partial_stdout_bytes=len(partial),partial_stderr_bytes=len(partial_err),partial_stdout_sha256=hashlib.sha256(partial).hexdigest(),partial_stderr_sha256=hashlib.sha256(partial_err).hexdigest());raise
            finally:
                before=members(group);receipt["group_members_before_cleanup"]=len(before)
                if before:
                    try:os.killpg(group,signal.SIGKILL)
                    except ProcessLookupError:pass
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:report["cleanup_errors"].append("scanner_wait_timeout")
                deadline=time.monotonic()+5
                while members(group) and time.monotonic()<deadline:time.sleep(.1)
                receipt["remaining_group_members"]=len(members(group))
                if receipt["remaining_group_members"]:report["cleanup_errors"].append("owned_group_remaining")
                for pipe in (proc.stdout,proc.stderr):pipe.close()
                group=None
            if not all(r.get("passed") for r in report["cases"]) and name=="scan":break
        report["passed"]=len(report["cases"])==CASE_COUNT and all(c["passed"] and c["source_unchanged"] for c in report["cases"]) and report.get("config_unchanged") is True and report.get("inputs_unchanged") is True and not report["cleanup_errors"]
    except Exception as error:report["errors"].append(type(error).__name__);report["passed"]=False
    finally:
        if root is not None:
            for target in targets:
                try:
                    if target.parent!=root/"cases":raise ValueError("cleanup_path")
                    target.unlink(missing_ok=True)
                except Exception as error:report["cleanup_errors"].append("target:"+type(error).__name__)
            report["invented_targets_absent"]=all(not p.exists() for p in targets)
            for generated in (root/"private-home/.semgrep/semgrep.log",root/"private-home/.semgrep/settings.yml"):
                try:generated.unlink(missing_ok=True)
                except Exception as error:report["cleanup_errors"].append("owned_private_file:"+type(error).__name__)
            report["registered_private_files_absent"]=all(not p.exists() for p in (root/"private-home/.semgrep/semgrep.log",root/"private-home/.semgrep/settings.yml"))
        if report["errors"] or report["cleanup_errors"] or not report.get("invented_targets_absent") or not report.get("registered_private_files_absent"):report["passed"]=False
        with (OUTPUT).open("x") as out:json.dump(report,out,indent=2)
        print(json.dumps({"passed":report["passed"],"case_count":len(report["cases"]),"failed":[c["id"] for c in report["cases"] if not c["passed"]],"errors":report["errors"],"cleanup_errors":report["cleanup_errors"]}))
    return 0 if report["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
