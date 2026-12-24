"""Deterministic checks and transitions. No external side effects."""
import re
from datetime import datetime, timezone

TERMINAL = ('done', 'retired')
STATES = ('ready', 'running', 'waiting', 'decision', 'blocked', 'failed', 'paused')
KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def key(value):
    require(isinstance(value, str) and KEY.fullmatch(value), 'invalid id')
    return value


def text(obj, name):
    value = obj.get(name)
    require(isinstance(value, str) and value.strip(), 'missing ' + name)
    return value.strip()


def stamp(s):
    # Require timezone, including on Python 3.6.
    require(isinstance(s, str), 'expected ISO timestamp')
    s = re.sub(r'Z$', '+0000', s)
    s = re.sub(r'([+-]\d\d):(\d\d)$', r'\1\2', s)
    return int(datetime.strptime(s, '%Y-%m-%dT%H:%M:%S%z').timestamp())


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def blank(project, goal, owner):
    p = dict(id=key(project), goal=goal, owner=owner, state='open',
             requirements={}, tasks={}, resources={}, review={}, version=0)
    text(p, 'owner')
    text(p, 'goal')
    return p


def audit(p, now):
    """Compare the original acceptance contract to children, then inspect each clock."""
    issues = []

    def flag(kind, item, owner):
        issues.append(dict(kind=kind, id=item, owner=owner))

    if p['state'] != 'open':
        return []
    tasks = p['tasks']
    if not p['requirements']:
        flag('define_acceptance', p['id'], p['owner'])
    for rid in sorted(p['requirements']):
        if not any(t['requirement'] == rid and t['state'] != 'retired'
                   for t in tasks.values()):
            flag('missing_path', rid, p['owner'])
    for tid, t in sorted(tasks.items()):
        if t['state'] in TERMINAL:
            continue
        if t['state'] in ('decision', 'failed', 'blocked', 'paused'):
            flag(t['state'], tid, t['owner'])
        if stamp(t['check']) <= now:
            flag('check_due', tid, t['owner'])
        if stamp(t['deadline']) <= now:
            flag('deadline', tid, p['owner'])
        if t['state'] == 'waiting' and not t.get('wake'):
            flag('no_wakeup', tid, p['owner'])
        if t.get('blocked_since') and now - stamp(t['blocked_since']) >= 86400:
            flag('escalate', tid, p['owner'])
        if t.get('lease') and stamp(t['lease']['until']) <= now:
            flag('verify_handoff', tid, p['owner'])
        if t.get('revisit'):
            flag('child_changed', tid, t['owner'])
        if t['state'] in ('ready', 'running') and now - stamp(t['progress']) >= t['stale_seconds']:
            flag('stalled', tid, t['owner'])
    for rid in p.get('untracked', []):
        flag('untracked_resource', rid, p['owner'])
    for rid, r in sorted(p['resources'].items()):
        if r['state'] != 'active':
            continue
        if r['task'] not in tasks or tasks[r['task']]['state'] in TERMINAL:
            flag('orphan_resource', rid, p['owner'])
        if stamp(r['check']) <= now:
            flag('resource_due', rid, r['owner'])
    if not p['review'] or p['review']['version'] != p['version']:
        flag('review_required', p['id'], p['owner'])
    elif p['review']['verdict'] != 'pass':
        flag('review_changes', p['id'], p['owner'])
    return issues


def patch(p, ops, now):
    """Apply only to a transaction-local snapshot. The caller commits all or nothing."""
    require(isinstance(ops, list) and ops, 'expected a nonempty JSON array')
    ts = iso(now)
    tasks = p['tasks']
    for op in ops:
        require(isinstance(op, dict), 'expected an object')
        a = text(op, 'op')
        require(p['state'] == 'open', 'project is closed')
        if a == 'close':
            require(p['requirements'] and not audit(p, now), 'resolve findings and review first')
            require(all(t['state'] in TERMINAL for t in tasks.values()), 'unfinished work')
            require(all(r['state'] != 'active' for r in p['resources'].values()), 'live resources')
            p.update(state='closed', proof=text(op, 'proof'), closed_at=ts)
        elif a == 'review':
            who = text(op, 'reviewer')
            require(who != p['owner'] and all(who != t['owner'] for t in tasks.values()),
                    'use a separate reviewer')
            verdict = text(op, 'verdict')
            require(verdict in ('pass', 'changes'), 'invalid verdict')
            p['review'] = dict(reviewer=who, verdict=verdict, proof=text(op, 'proof'),
                               version=p['version'] + 1, at=ts)
        elif a == 'require':
            rid = key(op['id'])
            require(rid not in p['requirements'], 'requirement already exists')
            p['requirements'][rid] = text(op, 'accept')
        elif a == 'inventory':
            observed = op['observed']
            require(isinstance(observed, list), 'expected resource ids')
            active = {k for k, v in p['resources'].items() if v['state'] == 'active'}
            p['untracked'] = sorted(set(key(k) for k in observed) - active)
            p['inventory'] = dict(at=ts, proof=text(op, 'proof'))
        elif a == 'resource':
            rid = key(op['id'])
            require(rid not in p['resources'], 'resource already recorded')
            tid = key(op['task'])
            require(tid in tasks and tasks[tid]['state'] not in TERMINAL, 'invalid task')
            stamp(op['check'])
            p['resources'][rid] = dict(task=tid, owner=text(op, 'owner'), state='active',
                                       check=op['check'], exit=text(op, 'exit'),
                                       proof=text(op, 'proof'))
        elif a in ('release', 'transfer', 'recheck'):
            r = p['resources'][key(op['id'])]
            require(r['state'] == 'active', 'resource already resolved')
            if a == 'recheck':
                stamp(op['check'])
                r.update(check=op['check'], observation=text(op, 'proof'))
            else:
                if a == 'transfer':
                    r['accepted_by'] = text(op, 'accepted_by')
                r.update(state=a, receipt=text(op, 'proof'), ended_at=ts)
        else:
            tid = key(op['id'])
            if a == 'task':
                require(tid not in tasks, 'task already exists')
                rid = key(op['requirement'])
                require(rid in p['requirements'], 'unknown requirement')
                parent = op.get('parent')
                if parent is not None:
                    require(key(parent) in tasks and tasks[parent]['state'] not in TERMINAL,
                            'unknown or closed parent')
                tasks[tid] = dict(requirement=rid, parent=parent, owner=text(op, 'owner'),
                                  purpose=text(op, 'purpose'), progress=ts,
                                  stale_seconds=int(op.get('stale_seconds', 86400)))
                require(tasks[tid]['stale_seconds'] > 0, 'invalid stale interval')
            t = tasks[tid]
            require(t.get('state') not in TERMINAL, 'task is terminal')
            if a in ('task', 'advance'):
                state = text(op, 'state')
                require(state in STATES, 'invalid state')
                check = text(op, 'check')
                deadline = op.get('deadline', t.get('deadline'))
                stamp(check)
                stamp(deadline)
                if state == 'waiting':
                    text(op, 'wake')
                if a == 'advance':
                    proof = text(op, 'proof')
                    if t['state'] == 'decision' and state != 'decision':
                        text(op, 'decision_receipt')
                    if t.get('lease'):
                        require(t['lease']['worker'] == op.get('worker'), 'lease held')
                        t.pop('lease')
                    if deadline != t['deadline']:
                        t['reschedule'] = text(op, 'reason')
                    if op.get('progress') is True and proof != t.get('last_progress_proof', t.get('proof')):
                        t['last_progress_proof'] = proof
                        t['progress'] = ts
                    t['proof'] = proof
                    t.pop('revisit', None)
                elif op.get('proof'):
                    t['proof'] = text(op, 'proof')
                if state in ('blocked', 'failed', 'decision', 'waiting'):
                    t.setdefault('blocked_since', ts)
                else:
                    t.pop('blocked_since', None)
                t.update(state=state, action=text(op, 'action'), check=check,
                         deadline=deadline, wake=op.get('wake'), updated=ts)
            elif a == 'assign':
                require(not t.get('lease'), 'resolve current lease before reassignment')
                t.update(owner=text(op, 'owner'), assignment=text(op, 'receipt'), updated=ts)
            elif a == 'claim':
                require(t['state'] in ('ready', 'running') and not t.get('lease'),
                        'not dispatchable or already claimed')
                require(stamp(op['until']) > now, 'lease expired')
                t.update(state='running', lease=dict(worker=text(op, 'worker'),
                         until=op['until'], receipt=text(op, 'receipt')))
            elif a == 'recover':
                require(t.get('lease') and stamp(t['lease']['until']) <= now, 'lease still valid')
                require(op.get('confirmed_stopped') is True, 'check the old run first')
                t.pop('lease')
                t.update(state='ready', recovery=text(op, 'proof'), check=ts)
            elif a in ('done', 'retire'):
                if t['state'] == 'decision':
                    text(op, 'decision_receipt')
                require(not t.get('lease') or t['lease']['worker'] == op.get('worker'), 'lease held')
                require(not any(c['parent'] == tid and c['state'] not in TERMINAL
                                for c in tasks.values()), 'open children')
                require(not any(r['task'] == tid and r['state'] == 'active'
                                for r in p['resources'].values()), 'resource still active')
                if a == 'retire':
                    t['reason'] = text(op, 'reason')
                t.pop('lease', None)
                t.update(state='done' if a == 'done' else 'retired',
                         proof=text(op, 'proof'), updated=ts)
            else:
                raise ValueError('unknown operation ' + a)
            if t['parent'] and a in ('done', 'retire', 'advance'):
                tasks[t['parent']]['revisit'] = ts
        p['version'] += 1
    return p
