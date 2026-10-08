"""Parent-admitted trusted runner orchestration only; static fixtures never execute."""
import hashlib,json,pathlib,sys,time
ROOT=pathlib.Path('<temp>/eg-m5-task-executor-20261007')
ARMROOT=ROOT/'fstruct12-matched-controls07'
REG_SHA='a0bab4d026e78169181a4bd4005e66a396c28286344d056b10193b3523901669'
ORACLE_SHA='16e5f516ea22846d0e729e0c8c24a91a8bf5fe6aab9b1a9c74156eef09a1594f'
OUT=ROOT/'sql-fstruct12-matched-results07.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    report={'schema_version':1,'passed':False,'arms':[{'id':arm,'attempted':False,'passed':False,'result_sha256':None,'result':None,'errors':[]} for arm in ('baseline','candidate07')],'errors':[],'scope':'One new route-source static12 control matched baseline/candidate07; original11result remains failed, not rerun'}
    started=time.monotonic()
    try:
        assert sys.version_info[:2]==(3,11) and sys.dont_write_bytecode and sys.flags.isolated
        assert sha(pathlib.Path(sys.executable))=='bb201b99f0bd0937dec9840bfb726629a29cc1cd816b177dc7061ccdae30058c'
        assert not OUT.exists() and sha(ARMROOT/'arm-registration01.json')==REG_SHA
        assert sha(ROOT/'independent-fstruct10-error-source-proof-and12-oracle01.json')==ORACLE_SHA
        reg=json.loads((ARMROOT/'arm-registration01.json').read_text())
        assert list(reg['arms'])==['baseline','candidate07']
        for row in report['arms']:
            pin=reg['arms'][row['id']];source=ARMROOT/pin['runner_file']
            assert sha(source)==pin['runner_sha256'] and not (ROOT/pin['result_file']).exists()
        for row in report['arms']:
            try:
                assert time.monotonic()-started<250
                pin=reg['arms'][row['id']];source=ARMROOT/pin['runner_file']
                namespace={'__name__':'eg_frozen_native_control','__file__':str(source)}
                row['attempted']=True
                exec(compile(source.read_text(),str(source),'exec'),namespace)
                row['returncode']=namespace['main']()
                receipt=ROOT/pin['result_file']
                row['result_sha256']=sha(receipt);row['result']=json.loads(receipt.read_text())
                row['passed']=row['returncode']==0 and row['result']['passed'] is True
                assert sha(source)==pin['runner_sha256']
            except Exception as exc:row['errors'].append(type(exc).__name__)
        report['passed']=all(r['attempted'] and r['passed'] and not r['errors'] for r in report['arms'])
    except Exception as exc:report['errors'].append(type(exc).__name__)
    finally:
        report['elapsed_seconds']=round(time.monotonic()-started,6)
        if report['errors']:report['passed']=False
        with OUT.open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps({'passed':report['passed'],'arms':len(report['arms']),'failed':[r['id'] for r in report['arms'] if not r['passed']],'errors':report['errors']}))
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())