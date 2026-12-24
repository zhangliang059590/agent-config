"""One local monitor per state directory. No shell jobs or network calls."""
import fcntl
import os
import signal
import subprocess
import sys
import time

from .core import iso, require


def lock(store):
    fd = (store.root / 'monitor.lock').open('a')
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BlockingIOError:
        fd.close()
        return None


def health(store):
    row = store.db.execute('SELECT beat,pid,interval,stop FROM service WHERE id=1').fetchone()
    handle = lock(store)
    held = handle is None
    if handle:
        handle.close()
    if not row:
        return dict(healthy=False, locked=held)
    beat, pid, interval, stopping = row
    return dict(healthy=bool(held and beat and not stopping and
                             0 <= time.time() - beat < 2 * interval + 5),
                locked=held, last_tick=iso(beat) if beat else None, pid=pid, seconds=interval)


def serve(store, interval):
    handle = lock(store)
    if not handle:
        return
    quitting = []
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: quitting.append(True))
    try:
        with store.transaction():
            store.db.execute('INSERT OR REPLACE INTO service VALUES(1,0,?,?,0)',
                             (os.getpid(), interval))
        while not quitting:
            store.tick(interval)
            end = time.monotonic() + interval
            while not quitting and time.monotonic() < end:
                if store.db.execute('SELECT stop FROM service WHERE id=1').fetchone()[0]:
                    return
                time.sleep(min(1, max(0, end - time.monotonic())))
    finally:
        handle.close()


def start(store, interval):
    state = health(store)
    if not state['locked']:
        cmd = [sys.executable, '-B', os.path.realpath(sys.argv[0]),
               '--home', str(store.root), 'serve', '--seconds', str(interval)]
        with (store.root / 'monitor.log').open('ab') as log:
            subprocess.Popen(cmd, cwd=str(store.root), stdin=subprocess.DEVNULL, stdout=log,
                             stderr=log, close_fds=True, start_new_session=True)
    for _ in range(60):
        state = health(store)
        if state['healthy']:
            return state
        time.sleep(.1)
    raise ValueError('monitor has no fresh heartbeat, check monitor.log or use host tick')


def stop(store):
    store.db.execute('UPDATE service SET stop=1 WHERE id=1')
    for _ in range(40):
        state = health(store)
        if not state['locked']:
            return state
        time.sleep(.1)
    require(False, 'stop requested, verify lock before retrying')
