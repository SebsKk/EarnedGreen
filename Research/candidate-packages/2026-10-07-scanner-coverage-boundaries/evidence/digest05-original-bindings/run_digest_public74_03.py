"""New digest subject, unchanged approved public47 methods/74 cases. Admission required."""
import contextlib, hashlib, io, json, os, runpy, sys, time, traceback, unittest
from pathlib import Path
R=Path(__file__).absolute().parent
B=R/'digest-metadata-public74-preparation02/awbp'
OUT=R/'digest-public74-results03.json'
PINS={
 'secret_scan.py':'53c554adbfeaace881bfb7ce292ea3156ac389c2f407222b3564aae936532f60',
 'secret-patterns.json':'c163206c6dc6a05aabad9983ae953efe4bbb876661213bd72668766f2fc424a5',
 'tests/test_secret_scan_boundaries.py':'f960abcd6f9c01cfb9943128722dc7d983d3c76d9a8a27714ad3f7c063ea234a',
 'tests/test_secret_scan_parser_structures.py':'64230b48e775f60b2b3a5b8b231acf11e60d55d81f33b7ae5fecbe5c32462196',
 'tests/secret_scan_parser_structures.json':'271533216e68bbde526d6a4d1f9430cfa9f06318dadb1b1cc333e3b81dca0d40'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
packet=dict(complete=False,passed=False,attempted=False,pins=PINS,errors=[],test_events=[],
            scope='New digest05 subject only; unchanged public46 cases and28 structural subtests,47 unittest methods; no full gate or sealed fixtures',
            fixture_programs_executed=0,values_saved=False)
started=time.monotonic();output=io.StringIO();stdout=io.StringIO();stderr=io.StringIO()
class RetainedResult(unittest.TextTestResult):
 def startTest(self,test):
  if time.monotonic()-started>30:raise TimeoutError('MethodDeadline')
  packet['test_events'].append(dict(id=test.id(),started=True,status='RUNNING'))
  super().startTest(test)
 def addSuccess(self,test):
  packet['test_events'].append(dict(id=test.id(),status='PASS',method_completed=True));super().addSuccess(test)
 def addSubTest(self,test,subtest,err):
  entry=dict(id=test.id(),case=subtest.params.get('case'),subtest=True,status='PASS' if err is None else 'FAIL')
  if err:entry['error_type']=err[0].__name__
  packet['test_events'].append(entry);super().addSubTest(test,subtest,err)
 def addFailure(self,test,err):
  packet['test_events'].append(dict(id=test.id(),status='FAIL',error_type=err[0].__name__))
  super().addFailure(test,err)
 def addError(self,test,err):
  packet['test_events'].append(dict(id=test.id(),status='ERROR',error_type=err[0].__name__))
  super().addError(test,err)
try:
 if OUT.exists():raise RuntimeError('FreshResultRequired')
 if sys.version_info[:2]!=(3,11) or not sys.flags.isolated or not sys.dont_write_bytecode or sha(Path(sys.executable))!='5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec':raise RuntimeError('PythonPinMismatch')
 if any(sha(B/n)!=h for n,h in PINS.items()):raise RuntimeError('SourcePinMismatch')
 with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
  boundary=runpy.run_path(str(B/'tests/test_secret_scan_boundaries.py'),run_name='eg_digest_public46')
  structural=runpy.run_path(str(B/'tests/test_secret_scan_parser_structures.py'),run_name='eg_digest_public28')
  frozen=json.loads((B/'tests/secret_scan_parser_structures.json').read_text(encoding='utf-8-sig'))
  if len(boundary['CASES'])!=46 or len(frozen['cases'])!=28:raise RuntimeError('FrozenCaseCount')
  packet['boundary_case_ids']=[c['id'] for c in boundary['CASES']]
  packet['structural_case_ids']=[c['id'] for c in frozen['cases']]
  suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(boundary['BoundaryTests']),unittest.defaultTestLoader.loadTestsFromTestCase(structural['ParserStructureTests'])])
  if suite.countTestCases()!=47:raise RuntimeError('MethodCount')
  packet['attempted']=True
  result=unittest.TextTestRunner(stream=output,verbosity=2,resultclass=RetainedResult).run(suite)
  packet.update(methods_run=result.testsRun,failures=len(result.failures),test_errors=len(result.errors),skips=len(result.skipped),expected_failures=len(result.expectedFailures),unexpected_successes=len(result.unexpectedSuccesses))
  actual_subtests=[e['case'] for e in packet['test_events'] if e.get('subtest')]
  packet['subtest_ids_match']=actual_subtests==packet['structural_case_ids']
  packet['inputs_unchanged']=all(sha(B/n)==h for n,h in PINS.items())
  packet['complete']=True
  packet['passed']=result.wasSuccessful() and result.testsRun==47 and packet['subtest_ids_match'] and packet['inputs_unchanged'] and not any((result.failures,result.errors,result.skipped,result.expectedFailures,result.unexpectedSuccesses))
except Exception as exc:packet['errors'].append(type(exc).__name__)
finally:
 packet['elapsed_seconds']=time.monotonic()-started
 for label,stream in [('unittest_output',output),('stdout',stdout),('stderr',stderr)]:
  raw=stream.getvalue().encode();packet[label+'_bytes']=len(raw);packet[label+'_sha256']=hashlib.sha256(raw).hexdigest()
 if OUT.exists():OUT=R/('digest-public74-preflight-failure03-'+str(time.time_ns())+'.json')
 with OUT.open('x',encoding='utf-8',newline='\n') as handle:
  json.dump(packet,handle,indent=2);handle.write('\n');handle.flush();os.fsync(handle.fileno())
print(json.dumps(dict(complete=packet['complete'],passed=packet['passed'],errors=packet['errors'],result_sha256=sha(OUT))))
raise SystemExit(0 if packet['passed'] else 1)
