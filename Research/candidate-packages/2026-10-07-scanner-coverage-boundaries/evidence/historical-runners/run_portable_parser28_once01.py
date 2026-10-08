"""One bounded integration of the new maintained public parser module."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).absolute().parent
BASE=ROOT/'scanner-portable-preparation01/awbp'
PINS={
 'secret_scan.py':'badfd22f6884d89a4461b0fd6c149366e205a7f8a48f40db3f1c9c12a4d74a62',
 'tests/test_secret_scan_parser_structures.py':'64230b48e775f60b2b3a5b8b231acf11e60d55d81f33b7ae5fecbe5c32462196',
 'tests/secret_scan_parser_structures.json':'271533216e68bbde526d6a4d1f9430cfa9f06318dadb1b1cc333e3b81dca0d40'}
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sys.version_info[:2]==(3,11)
assert sha(sys.executable)=='5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec'
for name,digest in PINS.items():assert sha(BASE/name)==digest
result=dict(complete=False,source_sha256=PINS,control_cases=28,unittest_methods=1,
            model_calls=0,product_execution=0,errors=[])
started=time.monotonic()
try:
 proc=subprocess.run([sys.executable,'-B','-I','-X','utf8',str(BASE/'tests/test_secret_scan_parser_structures.py')],
                     cwd=BASE,timeout=30,capture_output=True)
 result.update(exit=proc.returncode,stdout_bytes=len(proc.stdout),stderr_bytes=len(proc.stderr),
               stdout_sha256=hashlib.sha256(proc.stdout).hexdigest(),stderr_sha256=hashlib.sha256(proc.stderr).hexdigest(),
               stdout=proc.stdout.decode('utf-8'),stderr=proc.stderr.decode('utf-8'))
 result['complete']=proc.returncode==0 and all(sha(BASE/n)==h for n,h in PINS.items())
except BaseException as error:result['errors'].append(type(error).__name__)
finally:
 result['seconds']=time.monotonic()-started
 with (ROOT/'portable-parser28-integration-results01.json').open('x',encoding='utf-8') as handle:
  json.dump(result,handle,sort_keys=True);handle.write('\n')
print(json.dumps({k:result[k] for k in ('complete','control_cases','unittest_methods','errors')}))
raise SystemExit(0 if result['complete'] else 1)
