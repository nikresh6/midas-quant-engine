"""What this process already read from the database, and what reading cost.

The database bills every read against a monthly allowance, and most reads find the value they found
before. One process writes, so a value it has read stays true until it writes that key again.

Nothing is kept in the first minutes of a process: during a release the previous one may still be
writing. Everything is read again after LIFE in any case. Commits never trust a kept value: they compare
the stored row under its lock.
"""
from collections import OrderedDict
import random
import re
import threading
import time
import zlib

GRACE = 900
LIFE = 6*3600
CAP = 16_000_000
IDLE = 45
SAMPLE = .1
STARTED = time.monotonic()
WRITES = ('INSERT', 'UPDATE', 'DELETE', 'REPLACE')


class Place:
    """One database, as this process knows it."""
    def __init__(self):
        self.lock = threading.Lock()
        self.commits = self.size = 0
        self.rows = OrderedDict()
        self.landing = []
        self.idle = None
        self.spent = {}
        self.since = time.time()

    def read(self, key, slot, asof):
        """(found, text). Only a value that was already true when the reader's snapshot began."""
        with self.lock:
            row = self.rows.get((key, slot))
            if not row or self._landing(key) or row[0] > asof or time.monotonic()-row[1] > LIFE:
                return False, None
            self.rows.move_to_end((key, slot))
        return True, zlib.decompress(row[2]) if row[2] is not None else None

    def keep(self, key, slot, text, asof):
        """Keep a value, unless anything was committed since the reader's snapshot began."""
        now = time.monotonic()
        if now-STARTED < GRACE:
            return
        packed = zlib.compress(text if isinstance(text, bytes) else text.encode(), 1) if text is not None else None
        with self.lock:
            if self.commits != asof or self._landing(key):
                return
            self._drop((key, slot))
            self.rows[key, slot] = (asof, now, packed)
            self.size += len(packed or b'')+200
            while self.size > CAP:
                self._drop(next(iter(self.rows)))

    def _drop(self, name):
        row = self.rows.pop(name, None)
        if row:
            self.size -= len(row[2] or b'')+200

    def _landing(self, key):
        return any(key in names for names in self.landing)

    def writing(self, touched):
        """Just before a commit. Until `written`, these keys are neither kept nor answered from memory: the
        database may already show the new value to one reader while another still holds the old one."""
        with self.lock:
            self.landing.append(touched)

    def written(self, touched):
        """After a commit, or an attempt at one. None among the names means: some other table."""
        with self.lock:
            self.landing = [n for n in self.landing if n is not touched]
            self.commits += 1
            for name in [n for n in self.rows if n[0] in touched]:
                self._drop(name)

    def bill(self, label, units, sent):
        with self.lock:
            row = self.spent.setdefault(label if label in self.spent or len(self.spent) < 300 else 'other', [0, 0., 0])
            row[0] += 1
            row[1] += units
            row[2] += sent

    def report(self, top=8):
        """Estimated request units. Names of tables and stored keys only, never a value."""
        with self.lock:
            rows = {k: (n, work+sent/1024) for k, (n, work, sent) in self.spent.items()}
        hours = max((time.time()-self.since)/3600, 1/60)
        total = sum(u for _, u in rows.values())
        return {'hours': round(hours, 2), 'units': round(total), 'units_per_hour': round(total/hours), 'values_kept': len(self.rows),
                'largest': [{'what': k, 'reads': n, 'units': round(u)} for k, (n, u) in sorted(rows.items(), key=lambda r: -r[1][1])[:top]]}


_places = {}
_places_lock = threading.Lock()


def place(name):
    with _places_lock:
        return _places.setdefault(name, Place())


def touched(sql, args):
    """Stored keys a statement may change, {None} for another table, or nothing for a read."""
    if sql.lstrip()[:7].split(' ')[0].upper() not in WRITES:
        return set()
    if 'engine_state' not in sql:
        return {None}
    names = {a for a in args or () if isinstance(a, str) and len(a) <= 120 and a[:1] not in '{["'}
    if not names:
        raise ValueError('A write to engine_state must name its key')
    return names


def label(sql, args):
    """A short public name for a statement: its table, and for stored state the kind of key."""
    if 'engine_state' in sql and args:
        name = next((a for a in args if isinstance(a, str)), '')
        return 'state '+re.sub(r'#.*', '#', re.sub(r'(?<=[:_-])(\d[\d:T.+-]*|[0-9a-f]{12,}|[A-Z]{1,5}(-[A-Z])?)(?=:|$)', '#', name))[:60]
    found = re.search(r'\b(?:FROM|INTO|UPDATE)\s+(\w+)', sql)
    return f"{sql.split(None, 1)[0].lower()} {found.group(1) if found else ''}".strip()[:60]


def watched(cursor):
    """The driver's own cursor, noting what is written. Nothing read through any other cursor is remembered."""
    class Cursor(cursor):
        midas_watched = True

        def execute(self, sql, args=()):
            notes = self.connection.midas_touched
            notes |= touched(sql, args)
            return super().execute(sql, args)
    return Cursor


def metered(cursor):
    """The MySQL cursor, also billing what each statement cost. The database reports its own work; one
    statement in ten is asked about, and counts for ten. Bytes sent are not in that report, so they are added."""
    class Cursor(watched(cursor)):
        def execute(self, sql, args=None):
            result = super().execute(sql, args)
            sent = sum(len(v) if isinstance(v, (str, bytes)) else 8 for row in self._rows or () for v in row)
            work = 0.
            if random.random() < SAMPLE:
                work = self._work()/SAMPLE
            place(self.connection.midas_place).bill(label(sql, args), work, sent)
            return result

        def _work(self):
            import json
            try:
                ask = cursor(self.connection)
                ask.execute('SELECT @@tidb_last_query_info')
                return float(json.loads(ask.fetchone()[0] or '{}').get('ru_consumption') or 0)
            except Exception as exc:
                if exc.args and exc.args[0] in (2006, 2013):
                    raise
                return 0.
    return Cursor
