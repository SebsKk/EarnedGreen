import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / 'parser-portable-controls01/awbp/tests/test_secret_scan_boundaries.py'
PINS = {
    'parser-portable-controls01/awbp/tests/test_secret_scan_boundaries.py': 'f960abcd6f9c01cfb9943128722dc7d983d3c76d9a8a27714ad3f7c063ea234a',
    'parser-portable-controls01/awbp/secret_scan.py': 'badfd22f6884d89a4461b0fd6c149366e205a7f8a48f40db3f1c9c12a4d74a62',
    'parser-portable-controls01/awbp/secret-patterns.json': 'e329c9f7e00bc01fc4ca3db9c0fe41d1f7d121b70c8f91520466c18b484ab777',
}

def main():
    packet = {'pins': PINS, 'attempted': False, 'passed': False, 'errors': []}
    output = io.StringIO()
    started = time.monotonic()
    try:
        assert sys.version_info[:2] == (3, 11)
        assert hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest() == '5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec'
        for name, expected in PINS.items():
            assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected
        namespace = runpy.run_path(str(TARGET), run_name='eg_public_parser_controls')
        packet['case_ids'] = [case['id'] for case in namespace['CASES']]
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(namespace['BoundaryTests'])
        packet['attempted'] = True
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
        packet.update(tests_run=result.testsRun, failures=len(result.failures),
                      test_errors=len(result.errors), skipped=len(result.skipped),
                      unexpected_successes=len(result.unexpectedSuccesses),
                      expected_failures=len(result.expectedFailures), output=output.getvalue())
        packet['passed'] = result.wasSuccessful() and result.testsRun == 46 and not any((result.failures, result.errors, result.skipped, result.unexpectedSuccesses, result.expectedFailures))
    except Exception as error:
        packet['errors'].append(type(error).__name__)
    finally:
        packet['output'] = output.getvalue()
        packet['elapsed_seconds'] = time.monotonic() - started
        with (ROOT / 'portable-controls-results02.json').open('x', encoding='utf-8') as handle:
            json.dump(packet, handle, indent=2)
            handle.write('\n')
        print(json.dumps({key: packet.get(key) for key in ('passed', 'tests_run', 'failures', 'test_errors', 'errors', 'elapsed_seconds')}))
    return 0 if packet['passed'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
