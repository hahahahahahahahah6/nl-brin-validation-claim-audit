import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nl_brin_validation_claim_audit.audit import NEGATIVE_ID, POSITIVE_ID, audit_path, main

ROOT = Path(__file__).resolve().parents[1]

def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')

class AuditTests(unittest.TestCase):
    def test_self_audit(self):
        self.assertEqual(audit_path(ROOT)[0], [])

    def test_subjects_and_fences(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, 'README.md', 'Validates school identification number.\nValidates Dutch BRIN.\nValidates Netherlands BRIN.\nValidates BRIN number.\nValidates BRIN.\nValidates nl.brin.\nValidates stdnum.nl.brin.\n```\nValidates BRIN\n```\n')
            findings, _ = audit_path(tmp)
            self.assertEqual([f['line'] for f in findings], [2, 3, 4, 5, 6, 7])
            self.assertTrue(all(f['id'] == POSITIVE_ID for f in findings))

    def test_evidence_calls_and_severity(self):
        examples = ['from stdnum.nl import brin\nbrin.validate("x")', 'import stdnum.nl.brin as v\nv.is_valid("x")', 'from stdnum.nl.brin import validate as check\ncheck("x")', 'from stdnum import nl as m\nm.brin.validate("x")', 'import stdnum.nl.brin\nstdnum.nl.brin.is_valid("x")']
        for source in examples:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                write(tmp, 'README.md', 'No Dutch BRIN validation is provided.\n')
                write(tmp, 'tests/test_x.py', source)
                findings, _ = audit_path(tmp)
                self.assertEqual([(f['id'], f['severity']) for f in findings], [(NEGATIVE_ID, 'medium')])
                write(tmp, 'app.py', source)
                self.assertEqual(audit_path(tmp)[0][0]['severity'], 'high')

    def test_non_evidence(self):
        sources = ['from stdnum.nl.brin import validate', 'from stdnum.nl import brin\nbrin.compact("x")\nbrin.calc_check_digit("x")\nbrin.format("x")', 'def validate_nl_brin(x): return True']
        sources += [f'from stdnum.{module} import validate\nvalidate("x")' for module in ('nl.bsn', 'nl.btw', 'mz.nuit', 'luhn')]
        for source in sources:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                write(tmp, 'README.md', 'Validates Dutch BRIN numbers.\n')
                write(tmp, 'app.py', source)
                self.assertEqual([f['id'] for f in audit_path(tmp)[0]], [POSITIVE_ID])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, 'README.md', 'Dutch BRIN validation is supported.\n')
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(['audit', tmp, '--json', '--verbose']), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload['findings'][0]['id'], POSITIVE_ID)
            self.assertIn('scanned', payload)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp, '--ignore', POSITIVE_ID]), 0)
                with self.assertRaises(SystemExit) as ctx:
                    main(['--version'])
                self.assertEqual(ctx.exception.code, 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(['audit', str(Path(tmp) / 'missing')]), 2)
                self.assertEqual(main([]), 2)

class StdnumFactsTests(unittest.TestCase):
    def test_live_facts(self):
        try:
            from stdnum.nl import brin
            from stdnum.exceptions import InvalidFormat, InvalidLength
        except ImportError:
            self.skipTest('python-stdnum not installed')
        for name in ('compact', 'validate', 'is_valid'):
            self.assertTrue(hasattr(brin, name), name)
        for name in ('format', 'checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_vat'):
            self.assertFalse(hasattr(brin, name), name)
        for value, expected in [('05 KO', '05KO'), ('07NU 00', '07NU00'), ('00AA', '00AA'), ('99ZZ99', '99ZZ99')]:
            self.assertEqual(brin.validate(value), expected)
            self.assertTrue(brin.is_valid(value))
        self.assertEqual(brin.compact(' ０５-ＫＯ. '), '05ＫＯ')
        self.assertEqual(brin.compact(' 0-5.k o '), '05KO')
        for value in ('05_KO', '05\tKO', '05/KO', 'NL05KO'):
            self.assertEqual(brin.compact(value), value)
        self.assertEqual(brin.compact('abc'), 'ABC')
        for value in ('', 'abc', '12KB1', '05_KO', '05\tKO', '05/KO'):
            with self.subTest(value=value), self.assertRaises(InvalidLength):
                brin.validate(value)
        for value in ('30AJ0A', 'K005', '0505', '05K0', 'NL05KO', '０５ＫＯ'):
            with self.subTest(value=value), self.assertRaises(InvalidFormat):
                brin.validate(value)
            self.assertFalse(brin.is_valid(value))

if __name__ == '__main__':
    unittest.main()
