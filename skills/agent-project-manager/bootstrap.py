#!/usr/bin/env python3
"""Agent project manager CLI. All mutating operations are explicit."""
import argparse
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

from runtime import scheduler
from runtime.store import Store, encode

BASE = Path(__file__).resolve().parent
HOSTS = {'codex': 'codex', 'claude-code': 'claude', 'openclaw': 'openclaw', 'generic': None}


def packet(store, project, host, role):
    bundle = store.inspect(project)
    if role == 'reviewer':
        p = bundle['project']
        bundle['first_pass'] = dict(goal=p['goal'], acceptance=p['requirements'])
    binary = HOSTS[host]
    bundle.update(host=host, role=role, cli_found=bool(binary and shutil.which(binary)),
                  instructions=(BASE / 'prompts' / (role + '.md')).read_text(encoding='utf8'),
                  monitor=scheduler.health(store))
    return bundle


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('--home', default=os.environ.get(
        'AGENT_PM_HOME', '~/.local/share/agent-project-manager'))
    sub = parser.add_subparsers(dest='command')
    for action in ('boot', 'init', 'show', 'apply', 'history', 'tick', 'list',
                   'health', 'start', 'serve', 'stop', 'handoff', 'inbox', 'gate'):
        p = sub.add_parser(action)
        if action in ('boot', 'init', 'show', 'apply', 'history', 'handoff', 'gate'):
            p.add_argument('project')
        if action in ('boot', 'init'):
            p.add_argument('--goal', required=True)
            p.add_argument('--owner', required=True)
        if action in ('start', 'serve', 'boot'):
            p.add_argument('--seconds', type=int, default=300)
        if action in ('apply', 'gate'):
            p.add_argument('--version', required=True, type=int)
        if action == 'handoff':
            p.add_argument('--host', default='generic', choices=sorted(HOSTS))
            p.add_argument('--role', default='manager', choices=['manager', 'reviewer', 'executor'])
    a = parser.parse_args()
    cmd = a.command
    if not cmd:
        parser.error('choose a command')
    if hasattr(a, 'seconds') and not 1 <= a.seconds <= 86400:
        parser.error('interval must be 1..86400 seconds')
    if cmd not in ('boot', 'init') and not (Path(a.home).expanduser() / 'state.db').is_file():
        parser.error('no existing state here, check --home or run init first')
    s = Store(a.home)
    try:
        if cmd in ('boot', 'init'):
            result = s.init(a.project, a.goal, a.owner)
            if cmd == 'boot':
                result['monitor'] = scheduler.start(s, a.seconds)
                result['snapshot'] = s.inspect(a.project)
            return result
        if cmd == 'show':
            return s.inspect(a.project)
        if cmd == 'history':
            return s.history(a.project)
        if cmd == 'list':
            return s.names()
        if cmd == 'apply':
            return s.apply(a.project, a.version, json.load(sys.stdin))
        if cmd == 'handoff':
            return packet(s, a.project, a.host, a.role)
        if cmd == 'gate':
            return s.gate(a.project, a.version, json.load(sys.stdin))
        if cmd == 'tick':
            return s.tick()
        if cmd == 'inbox':
            return [dict(project=p, kind=k, item=i, owner=o, first_seen=t)
                    for p, k, i, o, t in s.db.execute(
                        'SELECT * FROM inbox ORDER BY since,project,kind,item')]
        if cmd == 'health':
            return scheduler.health(s)
        if cmd == 'start':
            return scheduler.start(s, a.seconds)
        if cmd == 'stop':
            return scheduler.stop(s)
        if cmd == 'serve':
            return scheduler.serve(s, a.seconds)
    finally:
        s.db.close()


if __name__ == '__main__':
    try:
        value = main()
        if value is not None:
            print(encode(value))
            if isinstance(value, dict) and value.get('complete') is False:
                sys.exit(3)
    except (KeyError, ValueError, TypeError, OSError, sqlite3.Error) as exc:
        print(encode({'error': str(exc)}), file=sys.stderr)
        sys.exit(2)
