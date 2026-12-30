"""Public structural parser controls using invented sources only.

Fixture source is parsed, never executed. No repository traversal, environment
loading, network, provider calls or private evaluation inputs are used.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest


def load_scanner():
    path = Path(__file__).resolve().parents[1] / 'secret_scan.py'
    spec = importlib.util.spec_from_file_location('eg_public_structure_scanner', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def matches(actual, expected):
    return all(actual.get(key) == value for key, value in expected.items())


class ParserStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scanner = load_scanner()
        cls.fixtures = json.loads(Path(__file__).with_name(
            'secret_scan_parser_structures.json').read_text(encoding='utf-8-sig'))
        if len(cls.fixtures['cases']) != 28:
            raise ValueError('FrozenCaseCountMismatch')
        ids = [case['id'] for case in cls.fixtures['cases']]
        if len(set(ids)) != len(ids):
            raise ValueError('DuplicateFrozenCase')

    def test_frozen_structural_contracts(self):
        for case in self.fixtures['cases']:
            with self.subTest(case=case['id']):
                source = case['source']
                self.assertEqual(hashlib.sha256(source.encode()).hexdigest(),
                                 case['source_sha256'])
                limits = []
                contexts = self.scanner._py_contexts(source, limits)
                actual = [dict(name=c.name, value=c.value, start_line=c.first_line,
                               end_line=c.last_line, kind=c.kind) for c in contexts]
                unknown = [dict(line=line, name=name, reason=reason,
                                family=self.fixtures['reason_mapping_exact'].get(reason))
                           for line, name, reason in limits]
                oracle = case['oracle']
                for expected in oracle.get('required_contexts', []):
                    self.assertTrue(any(matches(row, expected) for row in actual))
                for expected in oracle.get('forbidden_contexts', []):
                    self.assertFalse(any(matches(row, expected) for row in actual))
                for expected in oracle.get('required_unknown', []):
                    self.assertTrue(any(matches(row, expected) for row in unknown))
                complete = oracle.get('complete_for_selected_construct',
                    'required_unknown' in oracle and not oracle['required_unknown'])
                if complete:
                    self.assertEqual(limits, [])
                maximum = len(source.splitlines())
                self.assertTrue(all(1 <= row['start_line'] <= row['end_line'] <= maximum
                                    for row in actual))
                self.assertTrue(all(1 <= row['line'] <= maximum for row in unknown))
                self.assertTrue(all(row['family'] is not None for row in unknown))


if __name__ == '__main__':
    unittest.main()
