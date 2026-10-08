"""Frozen fictional parser inputs only. Never execute fixture source."""
import ast
import hashlib
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    'secret_scan_parser_candidate05.py': 'badfd22f6884d89a4461b0fd6c149366e205a7f8a48f40db3f1c9c12a4d74a62',
    'independent-m3-concrete-controls-20261008-01.json': '9b3e79a3f850575073debf2b2a5e60db1bd6c01a6328a59b39fe929a97156bac',
    'independent-m3-parser-supplement-20261008-01.json': 'de53a76870e29e61b8b6a61326a7c8db6513ba4f7b639f1992336facbe87e522',
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def matches(actual, expected):
    return all(actual.get(key) == value for key, value in expected.items())

def main():
    result = {'schema_version': 1, 'scope': 'raw Python parser of frozen invented source strings only',
              'pins': PINS, 'cases': [], 'errors': [], 'passed': False}
    try:
        blobs = {}
        for name, expected in PINS.items():
            data = (ROOT / name).read_bytes()
            if digest(data) != expected:
                raise ValueError('source_pin_mismatch')
            blobs[name] = data
        source = blobs['secret_scan_parser_candidate05.py'].decode('utf-8-sig')
        tree = ast.parse(source)
        # Module has standard library imports and guarded CLI. Import scanner only;
        # fixture strings below are parsed through ast.parse, never compiled or executed.
        module = types.ModuleType('eg_parser_controls_candidate01')
        module.__file__ = str(ROOT / 'secret_scan_parser_candidate05.py')
        sys.modules[module.__name__] = module
        exec(compile(tree, module.__file__, 'exec'), module.__dict__)
        primary = json.loads(blobs['independent-m3-concrete-controls-20261008-01.json'])
        supplement = json.loads(blobs['independent-m3-parser-supplement-20261008-01.json'])
        cases = [case for case in primary['cases'] if case['id'].startswith('P')]
        cases += supplement['cases']
        result['case_ids'] = [case['id'] for case in cases]
        reason_map = supplement['reason_mapping_exact']
        for case in cases:
            oracle = case.get('oracle', case)
            row = {'id': case['id'], 'source_sha256': digest(case['source'].encode()),
                   'attempted': True, 'contexts': [], 'limits': [], 'checks': {}, 'error': None}
            result['cases'].append(row)
            limits = []
            try:
                contexts = module._py_contexts(case['source'], limits)
                row['contexts'] = [{'name': c.name, 'value': c.value,
                                    'start_line': c.first_line, 'end_line': c.last_line,
                                    'kind': c.kind} for c in contexts]
                row['limits'] = [{'line': line, 'name': name, 'reason': reason,
                                  'family': reason_map.get(reason)} for line, name, reason in limits]
                maximum_line = len(case['source'].splitlines())
                row['checks'] = {
                    'required_contexts': all(any(matches(actual, expected) for actual in row['contexts'])
                                             for expected in oracle.get('required_contexts', [])),
                    'forbidden_contexts': not any(matches(actual, expected) for actual in row['contexts']
                                                  for expected in oracle.get('forbidden_contexts', [])),
                    'required_unknown': all(any(matches(actual, expected) for actual in row['limits'])
                                            for expected in oracle.get('required_unknown', [])),
                    'complete_construct': not oracle.get('complete_for_selected_construct',
                                             'required_unknown' in oracle and not oracle['required_unknown']) or not limits,
                    'source_bounds': all(1 <= c['start_line'] <= c['end_line'] <= maximum_line for c in row['contexts'])
                                     and all(1 <= item['line'] <= maximum_line for item in row['limits']),
                    'registered_unknown_reasons': all(item['family'] is not None for item in row['limits']),
                }
                row['passed'] = all(row['checks'].values())
            except Exception as error:
                row['limits'] = [{'line': line, 'name': name, 'reason': reason,
                                  'family': reason_map.get(reason)} for line, name, reason in limits]
                row['error'] = type(error).__name__
                row['passed'] = False
        result['expected_case_count'] = 28
        result['passed'] = len(result['cases']) == 28 and all(row['passed'] for row in result['cases'])
    except Exception as error:
        result['errors'].append(type(error).__name__)
    finally:
        with (ROOT / 'parser-controls-results02.json').open('x', encoding='utf-8') as handle:
            json.dump(result, handle, indent=2)
            handle.write('\n')
        print(json.dumps({'passed': result['passed'], 'case_count': len(result['cases']),
                          'failed': [row['id'] for row in result['cases'] if not row.get('passed')],
                          'errors': result['errors']}))
    return 0 if result['passed'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
