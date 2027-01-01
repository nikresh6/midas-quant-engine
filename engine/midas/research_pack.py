"""Research records, kept whole in about a fourteenth of the space.

A result and its experiment hold the same table of trials, and the next hour repeats most of it. Each
column of that table is stored once, under the hash of its contents, and the records point to it. Nothing
is summarised or dropped: a record that does not come back identical is refused here and stored the long way.

Rows written before this format are never rewritten. `version 1` rows keep their short top-level fields
readable, so an older release still lists them.
"""
import base64
from hashlib import sha256
import json
import zlib

ROW = '_parts_v1'
MORE = '_more_zlib_v1'
COLUMNS = ('training_robustness', 'diagnostics', 'period_diagnostics')
SHORT = 300
LARGEST = 64_000_000


def text(value):
    return json.dumps(value, separators=(',', ':'), allow_nan=False)


def squeeze(value):
    return zlib.compress(text(value).encode(), 9)


def opened(raw):
    decoder = zlib.decompressobj()
    out = decoder.decompress(raw, LARGEST)
    if decoder.unconsumed_tail or not decoder.eof:
        raise ValueError('Research record exceeds the decode limit or is incomplete')
    return json.loads(out)


def short(value):
    return not isinstance(value, (dict, list)) and len(text(value)) <= SHORT


def holder(record):
    return record['optimization'] if isinstance(record.get('optimization'), dict) else record


def pack(record):
    """(row text, {hash: bytes}), or None when this record has no table of trials or would not come back whole."""
    trials = holder(record).get('trials')
    if not isinstance(trials, list) or len(trials) < 2 or not all(isinstance(t, dict) for t in trials):
        return None
    columns = [[t.get(c) for t in trials] for c in COLUMNS]
    columns.append([{k: None if k in COLUMNS else v for k, v in t.items()} for t in trials])
    parts, names = {}, []
    for column in columns:
        raw = text(column).encode()
        name = sha256(raw).hexdigest()
        names.append(name)
        parts[name] = zlib.compress(raw, 9)
    bare = {**holder(record), 'trials': None}
    rest = {**record, 'optimization': bare} if holder(record) is not record else bare
    visible = {k: v for k, v in record.items() if short(v)}
    row = {**visible, ROW: {'parts': names, 'rest': base64.b64encode(squeeze(rest)).decode()}}
    if ROW in record or text(unpack(row, parts.__getitem__)) != text(record):
        return None
    return text(row), parts


def unpack(row, part):
    """The record exactly as it was saved. `part` returns the stored bytes for a hash, which are checked."""
    columns = []
    for name in row[ROW]['parts']:
        column = opened(part(name))
        if sha256(text(column).encode()).hexdigest() != name:
            raise ValueError('A stored part does not match its name')
        columns.append(column)
    trials = columns.pop()
    for name, column in zip(COLUMNS, columns):
        for trial, value in zip(trials, column, strict=True):
            if name in trial:
                trial[name] = value
    record = opened(base64.b64decode(row[ROW]['rest']))
    holder(record)['trials'] = trials
    return record


def pack_evidence(summary):
    """Small fields stay as they are. The long lists are compressed beside them."""
    whole = text(summary)
    long = {k: v for k, v in summary.items() if len(text(v)) > SHORT}
    if len(whole) < 1500 or MORE in summary or not long:
        return whole
    return text({**{k: v for k, v in summary.items() if k not in long}, MORE: [list(summary), base64.b64encode(squeeze(long)).decode()]})


def unpack_evidence(row):
    if MORE not in row:
        return row
    order, packed = row[MORE]
    whole = {**row, **opened(base64.b64decode(packed))}
    return {k: whole[k] for k in order}
