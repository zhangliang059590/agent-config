"""Transactional local storage. A project has one writer per revision."""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .core import blank, patch, audit, iso, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  project TEXT, revision INTEGER, at TEXT, body TEXT,
  PRIMARY KEY(project,revision));
CREATE TABLE IF NOT EXISTS inbox(
  project TEXT, kind TEXT, item TEXT, owner TEXT, since INTEGER,
  PRIMARY KEY(project,kind,item));
CREATE TABLE IF NOT EXISTS service(id INTEGER PRIMARY KEY, beat INTEGER, pid INTEGER,
  interval INTEGER, stop INTEGER DEFAULT 0);
"""


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


class Store:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        require(self.root.stat().st_uid == os.getuid() and not self.root.stat().st_mode & 0o077,
                'use a private directory owned by the current user (mode 700)')
        self.db = sqlite3.connect(str(self.root / 'state.db'), timeout=10, isolation_level=None)
        self.db.executescript(SCHEMA)

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def get(self, name):
        row = self.db.execute('SELECT body FROM projects WHERE id=?', (name,)).fetchone()
        require(row, 'unknown project')
        return json.loads(row[0])

    def names(self):
        return [x[0] for x in self.db.execute('SELECT id FROM projects ORDER BY id')]

    def refresh(self, p, now):
        name = p['id']
        issues = audit(p, now)
        existing = {(kind, tid): since for kind, tid, since in self.db.execute(
            'SELECT kind,item,since FROM inbox WHERE project=?', (name,))}
        for i in issues:
            since = existing.pop((i['kind'], i['id']), now)
            i['since'] = iso(since)
            self.db.execute('INSERT OR REPLACE INTO inbox VALUES(?,?,?,?,?)',
                            (name, i['kind'], i['id'], i['owner'], since))
        for kind, tid in existing:
            self.db.execute('DELETE FROM inbox WHERE project=? AND kind=? AND item=?',
                            (name, kind, tid))
        return issues

    def save(self, p, ops, now):
        self.db.execute('INSERT OR REPLACE INTO projects VALUES(?,?)', (p['id'], encode(p)))
        self.db.execute('INSERT INTO events VALUES(?,?,?,?)',
                        (p['id'], p['version'], iso(now), encode(ops)))
        return dict(project=p['id'], version=p['version'], state=p['state'],
                    issues=self.refresh(p, now))

    def init(self, name, goal, owner):
        with self.transaction():
            if name in self.names():
                p = self.get(name)
                require((p['goal'], p['owner']) == (goal, owner), 'existing goal or owner differs')
                return dict(project=name, version=p['version'], resumed=True)
            p = blank(name, goal, owner)
            return self.save(p, [dict(op='init', owner=owner, goal=goal)], int(time.time()))

    def apply(self, name, version, ops):
        with self.transaction():
            p = self.get(name)
            require(p['version'] == version, 'stale revision, reload before acting')
            now = int(time.time())
            return self.save(patch(p, ops, now), ops, now)

    def history(self, name):
        self.get(name)
        return [dict(version=v, at=at, ops=json.loads(data))
                for v, at, data in self.db.execute(
                    'SELECT revision, at, body FROM events WHERE project=? ORDER BY revision', (name,))]

    def inspect(self, name):
        with self.transaction():
            p = self.get(name)
            return dict(project=p, issues=self.refresh(p, int(time.time())))

    def gate(self, name, version, report):
        """Ensure a proposed handoff accounts for every outstanding item."""
        snapshot = self.inspect(name)
        p = snapshot['project']
        require(version == p['version'], 'report is stale')
        require(isinstance(report, dict), 'provide a map of item keys to status notes')
        needed = {'task/' + k for k, t in p['tasks'].items()
                  if t['state'] not in ('done', 'retired')}
        needed.update('resource/' + k for k, r in p['resources'].items()
                      if r['state'] == 'active')
        # A task note covers its clock, blockers and health. Unmapped findings
        # (e.g. a missing path) cannot hide behind another task with the same ID.
        for i in snapshot['issues']:
            if i['kind'] in ('missing_path', 'define_acceptance', 'review_required',
                             'review_changes', 'untracked_resource'):
                needed.add(i['kind'] + '/' + i['id'])
        present = {k for k, v in report.items() if isinstance(v, str) and v.strip()}
        missing = sorted(needed - present)
        return dict(complete=not missing, missing=missing, required=sorted(needed),
                    version=version, issues=snapshot['issues'])

    def tick(self, daemon_interval=0):
        with self.transaction():
            now = int(time.time())
            result = {}
            for name in self.names():
                p = self.get(name)
                result[name] = self.refresh(p, now)
            if daemon_interval:
                self.db.execute('UPDATE service SET beat=?,pid=?,interval=? WHERE id=1',
                                (now, os.getpid(), daemon_interval))
            return result
