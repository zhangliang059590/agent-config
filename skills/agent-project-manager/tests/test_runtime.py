import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.core import audit, iso, stamp
from runtime.store import Store


class ProjectTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.s = Store(self.dir.name)
        self.s.init('release', 'Make a verified release', 'lead')
        self.now = int(time.time())
        self.r = dict(op='require', id='quality', accept='quality checked')
        self.t = dict(op='task', id='qa', owner='worker', purpose='measure quality',
                      requirement='quality', state='running', check=iso(self.now + 60),
                      deadline=iso(self.now + 7200), action='inspect receipt', stale_seconds=600)
        self.done = dict(op='done', id='qa', proof='report')
        self.review = dict(op='review', reviewer='independent', verdict='pass', proof='checked')
        self.close = dict(op='close', proof='release verified')
        self.apply(self.r, self.t)

    def tearDown(self):
        self.s.db.close()
        self.dir.cleanup()

    def read(self):
        return self.s.get('release')

    def apply(self, *ops):
        return self.s.apply('release', self.read()['version'], list(ops))

    def flags(self, after=0):
        return {(v['kind'], v['id']) for v in audit(self.read(), self.now + after)}

    def test_missing_decision(self):
        self.apply(dict(self.r, id='traffic', accept='choose scale or cleanup'))
        self.assertIn(('missing_path', 'traffic'), self.flags())

    def test_independent_clocks(self):
        self.apply(dict(self.t, id='control', check=iso(self.now-30)))
        self.apply(dict(self.t, op='advance', proof='new output', progress=True))
        self.assertIn(('check_due', 'control'), self.flags())
        self.assertNotIn(('check_due', 'qa'), self.flags())

    def test_poll_is_not_progress(self):
        self.apply(dict(self.t, op='advance', proof='polled'))
        self.assertIn(('stalled', 'qa'), self.flags(610))

    def test_no_blind_wait(self):
        with self.assertRaises(ValueError):
            self.apply(dict(self.t, op='advance', state='waiting', proof='pending'))

    def test_no_reset_on_handoff(self):
        self.apply(dict(self.t, op='advance', state='blocked', proof='service unreachable'))
        mark = self.read()['tasks']['qa']['blocked_since']
        self.apply(dict(op='assign', id='qa', owner='next', receipt='accepted'))
        self.assertEqual(self.read()['tasks']['qa']['blocked_since'], mark)
        self.assertIn(('escalate', 'qa'), self.flags(86405))

    def test_concurrent_claim_and_restart(self):
        other = Store(self.dir.name)
        try:
            v = other.get('release')['version']
            claim = dict(op='claim', id='qa', worker='one', receipt='claimed',
                         until=iso(self.now+60))
            self.apply(claim)
            with self.assertRaises(ValueError):
                other.apply('release', v, [claim])
            with self.assertRaises(ValueError):
                self.apply(claim)
            with self.assertRaises(ValueError):
                self.apply(self.done)
            self.assertIn(('verify_handoff', 'qa'), self.flags(61))
            self.assertEqual(other.get('release'), self.read())
        finally:
            other.db.close()

    def test_recovery_needs_evidence(self):
        from unittest.mock import patch
        with patch('time.time', return_value=self.now-100):
            self.apply(dict(op='claim', id='qa', worker='one', receipt='claimed',
                            until=iso(self.now-50)))
        op = dict(op='recover', id='qa', proof='confirmed no job')
        with self.assertRaises(ValueError):
            self.apply(op)
        self.apply(dict(op, confirmed_stopped=True))
        self.assertEqual(self.read()['tasks']['qa']['state'], 'ready')

    def test_parent_and_atomicity(self):
        self.apply(dict(self.t, id='child', parent='qa'))
        with self.assertRaises(ValueError):
            self.apply(self.done)
        before = self.read()
        with self.assertRaises(ValueError):
            self.apply(dict(self.done, id='child'), dict(op='unsupported', id='qa'))
        self.assertEqual(self.read(), before)
        self.apply(dict(self.done, id='child'))
        self.assertIn(('child_changed', 'qa'), self.flags())

    def test_resource_cleanup(self):
        self.apply(dict(op='resource', id='trial', task='qa', owner='worker',
                        check=iso(self.now+60), exit='stop after test', proof='receipt'))
        self.assertIn(('resource_due', 'trial'), self.flags(61))
        with self.assertRaises(ValueError):
            self.apply(self.done)
        self.apply(dict(op='release', id='trial', proof='zero allocations'), self.done)
        self.apply(dict(op='inventory', observed=['trial'], proof='still present'))
        with self.assertRaises(ValueError):
            self.apply(self.review, self.close)
        self.apply(dict(op='inventory', observed=[], proof='empty'), self.review, self.close)
        self.assertEqual(self.read()['state'], 'closed')

    def test_decision_cannot_be_assumed(self):
        self.apply(dict(self.t, op='advance', state='decision', proof='needs consent'))
        with self.assertRaises(ValueError):
            self.apply(self.done)
        self.apply(dict(self.done, decision_receipt='owner rejected change'))

    def test_review_must_match_current_state(self):
        with self.assertRaises(ValueError):
            self.apply(dict(self.review, reviewer='worker'))
        self.apply(self.review, self.done)
        with self.assertRaises(ValueError):
            self.apply(self.close)
        self.apply(self.review, self.close)
        self.assertTrue(self.s.history('release')[-1]['ops'][-1]['op'] == 'close')

    def test_failed_route_keeps_goal(self):
        self.apply(dict(self.done, op='retire', reason='no gain'))
        self.assertIn(('missing_path','quality'), self.flags())

    def test_project_isolation(self):
        self.s.init('other', 'Separate work', 'lead')
        self.assertEqual(self.s.get('other')['tasks'], {})
        with self.assertRaises(ValueError):
            self.s.init('other', 'different', 'lead')
        self.assertTrue(self.s.init('other', 'Separate work', 'lead')['resumed'])

    def test_gate_detects_omitted_work_and_obligation(self):
        self.apply(dict(self.t, id='traffic'), dict(self.r, id='risk'))
        v = self.read()['version']
        notes = {'task/qa': 'measured', 'review_required/release': 'assigned'}
        gap = self.s.gate('release', v, notes)
        self.assertEqual(gap['missing'], ['missing_path/risk', 'task/traffic'])
        notes.update({'task/traffic': 'decision pending', 'missing_path/risk': 'under review'})
        self.assertTrue(self.s.gate('release', v, notes)['complete'])
        self.apply(dict(self.done, id='traffic'))
        with self.assertRaises(ValueError):
            self.s.gate('release', v, notes)

    def test_failed_batch_does_not_clear_alert(self):
        self.apply(dict(self.r, id='missing'))
        before = self.s.tick()
        with self.assertRaises(ValueError):
            self.apply(dict(self.t, id='second', requirement='missing'), self.t)
        self.assertEqual(self.s.tick(), before)

    def test_timezone(self):
        self.assertEqual(stamp('2026-01-02T08:00:00+08:00'), stamp('2026-01-02T00:00:00Z'))
        with self.assertRaises(ValueError):
            stamp('2026-01-01')

    def test_single_daemon_and_due_alert(self):
        def run(*args):
            return json.loads(subprocess.check_output(
                [sys.executable, '-B', str(ROOT/'bootstrap.py'), '--home', self.dir.name]+list(args)))
        self.apply(dict(self.t, op='advance', check=iso(int(time.time())+2), proof='queued'))
        try:
            pid = run('start', '--seconds', '1')['pid']
            self.assertEqual(run('start')['pid'], pid)
            until = time.monotonic()+7
            while time.monotonic() < until:
                if any(x['kind']=='check_due' for x in run('inbox')):
                    break
                time.sleep(.4)
            else:
                self.fail('did not detect due item without manual tick')
            for host in ('generic','codex','claude-code','openclaw'):
                self.assertEqual(run('handoff','release','--host',host)['host'],host)
        finally:
            self.assertFalse(run('stop')['locked'])


if __name__ == '__main__':
    unittest.main()
