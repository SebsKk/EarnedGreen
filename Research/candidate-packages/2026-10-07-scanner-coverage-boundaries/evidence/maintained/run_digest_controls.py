"""Portable, source-pinned fictional digest/dispatch controls; not a release gate."""
import argparse, collections, copy, hashlib, importlib.util, json, os, sys
from pathlib import Path

sha = lambda value: hashlib.sha256(value).hexdigest()

def module(name, path, expected):
    assert sha(path.read_bytes()) == expected
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    assert Path(value.__file__).resolve() == path.resolve()
    return value

def safe_scan(subject, case, patterns, root):
    if 'items' in case:
        item = case['items']
        source = (case['path'], item['added_text'], item['full_text'], set(item['added_lines']))
    else:
        source = (case['path'], case['text'])
    scan = subject.scan_texts([source], root=root, allowlist=subject.Allowlist([], {}, []),
        config=subject.RepoConfig(), secrets=True, personal=False,
        patterns=subject.load_patterns(patterns), digest=lambda ignored: None)
    def row(item):
        return {'path':item['path'], 'line':item['line'], 'rule':item['pattern'],
            'fingerprint_sha256':sha(item['fingerprint'].encode()), 'severity':item['severity'],
            'classification':item.get('classification'), 'status':item.get('status')}
    return {'files_scanned':scan.files_scanned, 'blocking':[row(r) for r in scan.blocking],
        'warnings':[row(r) for r in scan.warnings], 'coverage':scan.coverage,
        'problems_count':len(scan.problems), 'truncated_count':len(scan.truncated),
        'allowlisted_count':len(scan.allowlisted)}

def identity(row):
    return row['path'],row['line'],row['rule'],row['fingerprint_sha256']

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('scanner','predecessor','gate','patterns','packet','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    state={'complete':False,'controls_conform':False,'errors':[], 'new15':[], 'retained27':[],
        'dispatch11':[], 'historical27_aggregate_pass':False,'security_clearance':False,
        'fixture_execution':False,'values_saved':False,'fingerprints_saved':False}
    try:
        assert not args.output.exists() and sys.version_info[:2]==(3,11) and sys.flags.isolated and sys.dont_write_bytecode
        packet=json.loads(args.packet.read_bytes())
        assert packet['fictional_only'] is True and len(packet['new15'])==15 and len(packet['old27'])==27
        pins={'scanner':packet['scanner_sha256'],'predecessor':packet['predecessor_sha256'],
              'gate':packet['gate_sha256'],'patterns':packet['patterns_sha256']}
        state['input_sha256']={k:sha(getattr(args,k).read_bytes()) for k in (*pins,'packet')}
        assert all(state['input_sha256'][k]==v for k,v in pins.items())
        prior=packet['retained27_observations']
        assert len(prior)==27 and [c['id'] for c in packet['old27']]==[r['id'] for r in prior]
        assert [c['id'] for c in packet['new15']]==['G'+format(i,'02d') for i in range(1,16)]
        assert len(packet['dispatch']['cases'])==11 and packet['historical27_aggregate_pass'] is False
        assert [r['id'] for r in prior if r['status']=='NOT_COVERED']==['D02','D16','D20']
        state['new15']=[{'id':c['id'],'attempted':False,'predecessor':None,'candidate':None,'status':'UNATTEMPTED','failures':[]} for c in packet['new15']]
        state['retained27']=[{'id':c['id'],'attempted':False,'candidate':None,'compatible':False,'original_status':p['status'],'errors':[]} for c,p in zip(packet['old27'],prior)]
        state['dispatch11']=[{'id':c['id'],'attempted':False,'actual':None,'passed':False,'error':None} for c in packet['dispatch']['cases']]
        predecessor=module('eg_digest_predecessor',args.predecessor,pins['predecessor'])
        scanner=module('eg_digest_subject',args.scanner,pins['scanner'])
        gate=module('eg_digest_gate',args.gate,pins['gate'])
        for case,result in zip(packet['new15'],state['new15']):
            try:
                pairs=set()
                for target in case['targets']:
                    literal=target['exact_invented_literal'];source=case['text']
                    positions=[i for i in range(len(source)) if source.startswith(literal,i)]
                    index=positions[target['literal_occurrence_ordinal']-1]
                    assert source[:index].count('\n')+1==target['source_line']
                    fp=predecessor.secret_fingerprint(literal);assert scanner.secret_fingerprint(literal)==fp
                    pairs.add((target['source_line'],sha(fp.encode())))
                result['attempted']=True
                result['predecessor']=safe_scan(predecessor,case,args.patterns,args.packet.parent)
                result['candidate']=safe_scan(scanner,case,args.patterns,args.packet.parent)
                old,new=result['predecessor'],result['candidate']
                target=lambda r:r['rule'] in case['accepted_baseline_rule_ids'] and (r['line'],r['fingerprint_sha256']) in pairs
                before=[r for r in old['blocking'] if target(r)]
                after=[r for r in new['blocking']+new['warnings'] if target(r)]
                if not before:result['status']='NOT_COVERED';result['failures'].append('baseline_target_absent')
                else:
                    if collections.Counter(map(identity,before))!=collections.Counter(map(identity,after)):result['failures'].append('target_identity')
                    for row in after:
                        if case['expected_target_disposition']=='WARNING_UNVERIFIED':
                            if (row['severity'],row['classification'],row['status'])!=('warn','digest-metadata','UNVERIFIED'):result['failures'].append('metadata_disposition')
                            if not any(c.get('path')==row['path'] and c.get('line')==row['line'] and c.get('reason','').startswith('UNVERIFIED digest metadata:') for c in new['coverage']):result['failures'].append('coverage_absent')
                        elif row['severity']!='block':result['failures'].append('protected_block_lost')
                    result['status']='PASS'
                if collections.Counter(identity(r) for r in old['blocking'] if not target(r))-collections.Counter(map(identity,new['blocking'])):result['failures'].append('unrelated_block_lost')
                if collections.Counter(json.dumps(c,sort_keys=True) for c in old['coverage'])-collections.Counter(json.dumps(c,sort_keys=True) for c in new['coverage']):result['failures'].append('baseline_coverage_lost')
                if any(a['files_scanned']!=1 or a['problems_count'] or a['truncated_count'] or a['allowlisted_count'] for a in (old,new)):result['failures'].append('scan_state')
                if result['failures'] and result['status']=='PASS':result['status']='FAIL'
            except BaseException as error:result['status']='ERROR';result['failures'].append(type(error).__name__)
        for case,old,result in zip(packet['old27'],prior,state['retained27']):
            try:
                result['attempted']=True
                result['candidate']=safe_scan(scanner,case,args.patterns,args.packet.parent)
                source=case.get('text',case.get('items',{}).get('full_text'))
                result['compatible']=result['candidate']==old['candidate'] and sha(source.encode())==old['source_sha256']
            except BaseException as error:result['errors'].append(type(error).__name__)
        for case,result in zip(packet['dispatch']['cases'],state['dispatch11']):
            try:
                row=copy.deepcopy(packet['dispatch']['base_row']);row.update(case.get('row_override',{}))
                coverage=copy.deepcopy(case.get('coverage',packet['dispatch']['base_coverage']))
                result['attempted']=True;result['actual']=gate._digest_metadata_warning(row,coverage)
                result['passed']=result['actual'] is case['expected_warning']
            except BaseException as error:result['error']=type(error).__name__
        state['inputs_unchanged']=all(sha(getattr(args,k).read_bytes())==v for k,v in state['input_sha256'].items())
        state['complete']=all(r['attempted'] for group in ('new15','retained27','dispatch11') for r in state[group])
        state['controls_conform']=state['complete'] and state['inputs_unchanged'] and all(r['status']=='PASS' for r in state['new15']) and all(r['compatible'] and not r['errors'] for r in state['retained27']) and all(r['passed'] and r['error'] is None for r in state['dispatch11'])
    except BaseException as error:state['errors'].append(type(error).__name__)
    try:
        with args.output.open('x',encoding='utf-8',newline='\n') as stream:
            json.dump(state,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        published=True;digest=sha(args.output.read_bytes());error=None
    except BaseException as failure:published=False;digest=None;error=type(failure).__name__
    print(json.dumps({'complete':state['complete'] and published,'controls_conform':state['controls_conform'] and published,'publication_complete':published,'publication_error_class':error,'result_sha256':digest,'errors':state['errors']}))
    return 0 if state['controls_conform'] and published and not state['errors'] else 1

if __name__=='__main__':raise SystemExit(main())
