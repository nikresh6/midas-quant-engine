"""Audited research revisions, never a rewrite of an existing model or journal.

Consistent SIP fetches establish reproducibility, not independent corporate
action verification. Revised models remain subject to every paper gate.
"""
from hashlib import sha256
import json
from .history import HISTORY_START, HISTORY_FEED, validate_history, completed_cutoff

# v1 also required the newest session's volume figures to match. They are still being
# counted for hours after the close, so no evening recovery could pass.
RULE = 'verified-vintage-revision-v2'
STILL_COUNTED = ('v', 'n', 'vw')  # shares, trades and the average price weighted by them


def settled(bars):
    """Every bar in full, except the volume figures of the newest session."""
    return bars[:-1] + [{k: v for k, v in b.items() if k not in STILL_COUNTED} for b in bars[-1:]]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def load_model(store, base_key):
    pointer = store.get_state('vintage-active:' + digest(base_key))
    if pointer is None:
        return store.get_state(base_key)
    model = store.get_state(pointer['model_key'])
    audit = store.get_state(pointer['audit_key'])
    if (not model or digest(model) != pointer['model_digest'] or not audit or
            audit.get('base_key') != base_key or audit.get('model_digest') != digest(model)):
        raise ValueError('Research vintage pointer failed archive verification')
    source = store.get_state(audit['source_key'])
    if not source or digest(source.get('data')) != audit['source_digest']:
        raise ValueError('Research vintage source archive failed verification')
    return model


class Recovery:
    def __init__(self, store, broker, now):
        self.store, self.broker, self.now = store, broker, now
        self.verified = {}

    def verify(self, data):
        if (self.store.get_state('research-history-provider:v3') or 'alpaca_sip') != 'alpaca_sip':
            raise ValueError('Vintage recovery requires the reviewed SIP provider')
        cutoff = completed_cutoff(self.now)
        for symbol, bars in data.items():
            validate_history(bars, cutoff)
            signature = digest(bars)
            if self.verified.get(symbol) == signature:
                continue
            fresh = self.broker.daily_bars([symbol], start=HISTORY_START,
                                          now=self.now, feed=HISTORY_FEED).get(symbol, [])
            validate_history(fresh, cutoff)
            # Every date and price, and all fields of earlier sessions, must match.
            # Missing/changed bars block recovery.
            if settled(fresh) != settled(bars):
                raise ValueError('Verification refetch differs from research snapshot')
            self.verified[symbol] = signature

    def publish(self, base_key, previous, candidate, data):
        """Read back immutable evidence before switching the research pointer."""
        self.verify(data)
        pointer_key = 'vintage-active:' + digest(base_key)
        old_pointer = self.store.get_state(pointer_key)
        if digest(load_model(self.store, base_key)) != digest(previous):
            raise ValueError('Active model changed during recovery; retry from current state')
        if (candidate['training_count'] != previous['training_count'] or
                candidate['training_end'] != previous['training_end']):
            raise ValueError('Vintage recovery cannot move the frozen boundary')
        if digest(candidate) == digest(previous):
            raise ValueError('Recovery requires a distinct revised model')
        identity = digest([base_key, previous, candidate])
        model_key, audit_key = 'vintage-model:' + identity, 'vintage-audit:' + identity
        source_key = 'vintage-data:' + digest(data)
        evidence = {'data': data, 'scope': 'revised_retrospective_snapshot'}
        audit = {'base_key': base_key, 'parent_model': previous,
                 'model_digest': digest(candidate), 'source_key': source_key,
                 'source_digest': digest(data), 'created_at': self.now.isoformat(),
                 'reason': 'Provider price vintage changed; separate research revision',
                 'forward_sessions_inherited': 0, 'paper_authorization': False,
                 'verification_rule': RULE,
                 'verification': 'Exact same-provider full-history refetch, except the still-counted volume figures of the newest session; not independent corporate-action verification',
                 'historical_limitations': 'Revised retrospective data and reused holdout; not independent forward evidence'}
        existing = self.store.get_state(audit_key)
        if existing:
            if digest({k:v for k,v in existing.items() if k != 'created_at'}) != digest({k:v for k,v in audit.items() if k != 'created_at'}):
                raise ValueError('Vintage audit identity collision')
            audit = existing
        for key, value in ((source_key, evidence), (model_key, candidate), (audit_key, audit)):
            self.store.state_once(key, value)
            if digest(self.store.get_state(key)) != digest(value):
                raise ValueError('Vintage archive readback failed; active model unchanged')
        pointer = {'model_key': model_key, 'audit_key': audit_key,
                   'model_digest': digest(candidate)}
        if not self.store.compare_vintage_pointer(pointer_key,
                old_pointer['model_digest'] if old_pointer else None, pointer):
            raise ValueError('Concurrent vintage activation; retry from current state')
        if digest(load_model(self.store, base_key)) != digest(candidate):
            raise ValueError('Vintage activation readback failed')
        return {'audit_key': audit_key, 'parent_model_id': previous.get('id'),
                'forward_sessions_inherited': 0, 'research_only': True,
                'source_snapshot': source_key}
