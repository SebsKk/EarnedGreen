"""Two matched arms of eight predeclared static cases. Source preparation only."""
import hashlib,json,pathlib,runpy,time
ROOT=pathlib.Path('<temp>/eg-m5-task-executor-20261007')
ARMS=json.loads(r'''[{"arm":"prior07","runner":"run_sql_midparenthetical8_prior07_01.py","runner_sha256":"3d45481789bb8f65eec84fb1aa79b6e92c926d07fd786248713a263d4f1f8de5","packet":"sql-midparenthetical-controls08/packet8-prior07.json","packet_sha256":"08c8ed67a40d61072985710624f0ec13e82bab7f250d4912881676f7565ecf31","config":"sql-structural-controls07/sql-only-candidate07.yml","config_sha256":"e11383932ac4f62191dcc65f10d50006d9ea456b28cb3975ba0e569ca5cc77a0","result":"sql-midparenthetical8-prior07-results01.json"},{"arm":"candidate08","runner":"run_sql_midparenthetical8_candidate08_01.py","runner_sha256":"a2e7759c2c956ee5f2c432194f76afa492168504e32e20287bdaafb5dd59d155","packet":"sql-midparenthetical-controls08/packet8-final.json","packet_sha256":"89a84f4f1eee16f9d8a2ab008082523f0d6f6b1702e4c0693ab7de44fc2ab2b2","config":"sql-midparenthetical-controls08/sql-only-candidate08.yml","config_sha256":"26b68905e01fcf08bbb60dbe7d028fc79ece6dfe7b2210d97b61ae954029e963","result":"sql-midparenthetical8-candidate08-results01.json"}]''')
ORACLE=ROOT/'independent-f116-midparenthetical-oracle08-01.json'
ORACLE_PIN='f1d91336b7c6d9242535e10beca42f83f2cfaef26184b35cb7cb57f70d3e9928'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    started=time.monotonic()
    report={'passed':False,'errors':[],'arms':[{'arm':a['arm'],'attempted':False,'returned':None,'result_sha256':None,'passed':False} for a in ARMS], 'scope':'Same eight newly frozen invented sources under07 and08; no accepted old suite repeated, no actual product observation or M3 completion.'}
    try:
        if sha(ORACLE)!=ORACLE_PIN:raise ValueError('oracle_pin')
        oracle=json.loads(ORACLE.read_text())
        for arm,row in zip(ARMS,report['arms']):
            for field in ('runner','packet','config'):
                if sha(ROOT/arm[field])!=arm[field+'_sha256']:raise ValueError(field+'_pin')
            packet=json.loads((ROOT/arm['packet']).read_text())
            expected_key='expected07' if arm['arm']=='prior07' else 'expected08'
            if len(packet['cases'])!=8 or len(oracle['cases'])!=8:raise ValueError('count')
            for c,o in zip(packet['cases'],oracle['cases']):
                if any(c[k]!=o[k] for k in ('id','source','source_sha256','classification')) or c['expected_matches']!=o[expected_key]:raise ValueError('frozen_oracle_translation')
            if (ROOT/arm['result']).exists():raise ValueError('result_not_fresh')
        for arm,row in zip(ARMS,report['arms']):
            row['attempted']=True
            try:
                namespace=runpy.run_path(str(ROOT/arm['runner']),run_name='reviewed_nonmain')
                row['returned']=namespace['main']()
            except Exception as error:
                row['exception']=type(error).__name__;report['errors'].append(arm['arm']+':'+type(error).__name__)
            finally:
                target=ROOT/arm['result']
                if target.exists():
                    row['result_sha256']=sha(target)
                    try:
                        saved=json.loads(target.read_text())
                        row['saved_passed']=saved.get('passed')
                        row['case_count']=len(saved.get('cases',[]))
                        row['errors']=saved.get('errors');row['cleanup_errors']=saved.get('cleanup_errors')
                        row['passed']=row['returned']==0 and saved.get('passed') is True and row['case_count']==8 and not row['errors'] and not row['cleanup_errors']
                    except Exception as error:report['errors'].append('receipt:'+type(error).__name__)
        report['passed']=all(a['passed'] for a in report['arms']) and not report['errors']
    except Exception as error:report['errors'].append(type(error).__name__)
    finally:
        report['seconds']=round(time.monotonic()-started,6)
        with (ROOT/'sql-midparenthetical8-matched-results08.json').open('x') as out:json.dump(report,out,indent=2)
        print(json.dumps(report))
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())