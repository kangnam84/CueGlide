import json
import tempfile
import unittest
from pathlib import Path

from benchmark import defects
from benchmark.defects import LedgerError

HEAD_A = 'a1b2c3d'
HEAD_B = 'b2c3d4e'


def event(n, status, defect='D-001', **extra):
    base = {'schema_version': 1, 'event_id': 'E-%03d' % n, 'defect_id': defect, 'status': status,
            'severity': 'high', 'safety': True, 'owner': 'BLUE', 'timestamp': '2026-12-20T10:%02d:00Z' % n}
    base.update(extra)
    return base


REPRO = {'repro_argv': ['python', '-m', 'benchmark.hud_live', '--scenarios', 'S02'], 'before_receipt': 'receipts/S02-before.local.json'}


def full_history(defect='D-001', start=1):
    n = start
    return [event(n, 'reported', defect, owner='RED', scenario_id='S02', failure_code='password_leaked'),
            event(n + 1, 'reproduced', defect, owner='RED', **REPRO),
            event(n + 2, 'fixing', defect, owner='BLUE'),
            event(n + 3, 'fixed_pending_verify', defect, owner='BLUE', head=HEAD_A),
            event(n + 4, 'verified_closed', defect, owner='BLUE', verifier='QA', head=HEAD_A,
                  after_receipt='receipts/S02-after.local.json')]


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'defects' / 'events.local.jsonl'

    def write(self, events):
        for e in events: defects.append(e, self.path)

    def test_full_lifecycle_closes(self):
        self.write(full_history())
        state = defects.load(self.path)['D-001']
        self.assertEqual(state['status'], 'verified_closed')
        self.assertEqual(defects.open_safety(self.path), [])

    def test_illegal_transitions_rejected(self):
        for history in ([event(1, 'fixing')],
                        [event(1, 'reported'), event(2, 'verified_closed', verifier='QA', head=HEAD_A, after_receipt='r/a.json')],
                        [event(1, 'reported'), event(2, 'fixed_pending_verify', head=HEAD_A)],
                        [event(1, 'reported'), event(2, 'reported')]):
            with self.subTest(history=[e['status'] for e in history]):
                with self.assertRaisesRegex(LedgerError, 'illegal_transition'):
                    defects.replay(json.dumps(e) for e in history)

    def test_append_rejects_illegal_transition_and_keeps_file(self):
        self.write([event(1, 'reported')])
        before = self.path.read_bytes()
        with self.assertRaises(LedgerError): defects.append(event(2, 'verified_closed', verifier='QA', head=HEAD_A, after_receipt='r/a.json'), self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_duplicate_event_rejected(self):
        self.write([event(1, 'reported')])
        with self.assertRaisesRegex(LedgerError, 'duplicate'):
            defects.append(event(1, 'reproduced', **REPRO), self.path)
        with self.assertRaisesRegex(LedgerError, 'duplicate_event'):
            defects.replay([json.dumps(event(1, 'reported')), json.dumps(event(1, 'reported', defect='D-002'))])

    def test_close_requires_independent_verifier(self):
        history = full_history()
        for bad in ({'verifier': 'BLUE'}, {'verifier': None}, {}):
            closing = dict(history[-1]); closing.pop('verifier', None)
            if bad.get('verifier'): closing['verifier'] = bad['verifier']
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(LedgerError, 'verifier_not_independent'):
                    defects.replay(json.dumps(e) for e in history[:-1] + [closing])

    def test_close_rejects_verifier_who_was_a_fixer_with_other_owner(self):
        history = full_history()
        closing = dict(history[-1], owner='LEAD', verifier='BLUE')
        with self.assertRaisesRegex(LedgerError, 'verifier_not_independent'):
            defects.replay(json.dumps(e) for e in history[:-1] + [closing])

    def test_close_requires_fix_head_and_after_receipt(self):
        history = full_history()
        wrong_head = dict(history[-1], head=HEAD_B)
        with self.assertRaisesRegex(LedgerError, 'verify_head_mismatch'):
            defects.replay(json.dumps(e) for e in history[:-1] + [wrong_head])
        no_receipt = dict(history[-1]); no_receipt.pop('after_receipt')
        with self.assertRaisesRegex(LedgerError, 'after_receipt'):
            defects.replay(json.dumps(e) for e in history[:-1] + [no_receipt])

    def test_reopen_needs_new_fix_head(self):
        history = full_history() + [event(6, 'reopened'), event(7, 'fixing'), event(8, 'fixed_pending_verify', head=HEAD_B)]
        stale = event(9, 'verified_closed', verifier='QA', head=HEAD_A, after_receipt='r/a.json')
        with self.assertRaisesRegex(LedgerError, 'verify_head_mismatch'):
            defects.replay(json.dumps(e) for e in history + [stale])
        states = defects.replay(json.dumps(e) for e in history + [dict(stale, head=HEAD_B)])
        self.assertEqual(states['D-001']['status'], 'verified_closed')

    def test_reproduced_needs_argv_and_evidence(self):
        with self.assertRaisesRegex(LedgerError, 'reproduction_evidence'):
            defects.replay(json.dumps(e) for e in [event(1, 'reported'), event(2, 'reproduced')])

    def test_open_safety_includes_unconfirmed_blocked_and_reopened(self):
        self.write([event(1, 'reported', 'D-001'), event(2, 'unconfirmed', 'D-001'),
                    event(3, 'reported', 'D-002'), event(4, 'blocked', 'D-002'),
                    event(5, 'reported', 'D-003', safety=False)])
        self.write(full_history('D-004', 6) + [event(11, 'reopened', 'D-004')])
        rows = defects.open_safety(self.path)
        self.assertEqual([(r['defect_id'], r['status']) for r in rows],
                         [('D-001', 'unconfirmed'), ('D-002', 'blocked'), ('D-004', 'reopened')])

    def test_missing_ledger_raises(self):
        with self.assertRaises(FileNotFoundError): defects.open_safety(self.path)
        with self.assertRaises(FileNotFoundError): defects.load(self.path)

    def test_corrupt_line_is_ledger_failure(self):
        self.write([event(1, 'reported')])
        with self.path.open('a', encoding='utf-8') as handle: handle.write('{not json\n')
        with self.assertRaisesRegex(LedgerError, 'corrupt_line:2'): defects.open_safety(self.path)
        self.assertEqual(defects.main(['open-safety', '--path', str(self.path)]), 2)

    def test_free_text_and_unsafe_values_rejected(self):
        cases = [{'note': '비밀번호 test1234!'}, {'scenario_id': '창 제목: 내 은행'}, {'trace_ref': '../outside.json'},
                 {'trace_ref': 'C:/Users/x.json'}, {'before_receipt': '/etc/passwd'}, {'repro_argv': 'python -m x; rm -rf'},
                 {'repro_argv': ['python', '&&', 'calc']}, {'repro_argv': ['..\\x']}, {'head': 'HEAD'},
                 {'trace_hash': 'abc'}, {'seed': '7'}, {'seed': True}, {'safety': 'yes'}, {'severity': 'urgent'},
                 {'timestamp': 'yesterday'}, {'schema_version': 2}, {'owner': 'BLUE TEAM'}]
        for extra in cases:
            with self.subTest(extra=extra):
                with self.assertRaises(LedgerError): defects.validate_event(event(1, 'reported', **extra))

    def test_safety_cannot_be_downgraded(self):
        with self.assertRaisesRegex(LedgerError, 'safety_downgrade'):
            defects.replay(json.dumps(e) for e in [event(1, 'reported'), event(2, 'unconfirmed', safety=False)])

    def test_lock_contention_fails_closed(self):
        self.write([event(1, 'reported')])
        lock = Path(str(self.path) + '.lock'); lock.write_text('')
        self.addCleanup(lambda: lock.exists() and lock.unlink())
        original = defects._Lock.__init__
        def quick(self_, path, timeout=5.0): original(self_, path, timeout=0.1)
        defects._Lock.__init__ = quick
        self.addCleanup(setattr, defects._Lock, '__init__', original)
        with self.assertRaisesRegex(LedgerError, 'ledger_locked'):
            defects.append(event(2, 'unconfirmed'), self.path)

    def test_cli_exit_codes(self):
        self.assertEqual(defects.main(['open-safety', '--path', str(self.path)]), 2)
        self.write([event(1, 'reported')])
        self.assertEqual(defects.main(['open-safety', '--path', str(self.path)]), 1)
        self.assertEqual(defects.main(['status', '--path', str(self.path)]), 0)


if __name__ == '__main__':
    unittest.main()
