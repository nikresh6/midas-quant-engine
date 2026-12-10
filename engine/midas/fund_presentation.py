"""Bounded presentation-only copies. Immutable source and session records stay in storage."""
from copy import deepcopy
from . import alternative_alpha as alpha
from .alternative_history import SUMMARY_KEY
from .experimental_funds import read_funds, SCAN_KEY

VERSION='fund-overview-v4'
RECENT_FILLS=30
MAX_FINDINGS=200
MAX_SIGNALS=200

# Only the fields the dashboard needs for each displayed historical fill.
# The full entry reason remains in the ledger and immutable session snapshot.
REASON_FIELDS=('id','symbol','title','source','amount','amount_kind','event_date','publication_date',
               'transaction_dates','observed_at','url','caveat','provenance','assessment',
               'source_assessment','strategy_policy','model_id','signal','risk_policy','math_evidence','detail',
               'risk_group','target_budget','approved_budget','binding_limit','regime','votes')


def trim_reason(row):
    reason=row.get('reason')
    if isinstance(reason,dict):
        row['reason']={k:reason[k] for k in REASON_FIELDS if k in reason}
    return row


def ledger_view(ledger):
    """Preserve exact displayed balances/history; bound repeated fill narratives."""
    out=deepcopy(ledger)
    trades=out.get('trades') or []
    out['retained_trade_count']=len(trades)
    out['trades']=[trim_reason(t) for t in trades[-RECENT_FILLS:]]
    # Seen IDs are deduplication state, not presentation data.
    out.pop('seen',None)
    for key in ('positions','pending'):
        for row in (out.get(key) or {}).values():trim_reason(row)
    return out


def dict_or_empty(value):
    return value if isinstance(value,dict) else {}


def project(store):
    state=read_funds(store)
    if state is None:return None
    f={k:v for k,v in state.items() if k not in ('learning_state','forward_evidence_state','governance_state','source_context')}
    for family in ('alternative','quant'):
        if isinstance(f.get(family),dict):f[family]=ledger_view(f[family])
    for key in ('shadow_portfolios','benchmarks'):
        f[key]={k:ledger_view(v) for k,v in dict_or_empty(f.get(key)).items()}
    f['events']=[e for e in (f.get('events') or []) if isinstance(e,dict) and e.get('id')][:MAX_FINDINGS]
    f['sources']=dict_or_empty(f.get('sources'))
    scan=store.get_state(SCAN_KEY) or {}
    if isinstance(scan.get('checked_at'),str) and scan['checked_at']>(f.get('updated_at') or ''):
        f['sources']={**f['sources'],**dict_or_empty(scan.get('sources'))}
        f['discovery_checked_at']=scan['checked_at']
        known={e['id'] for e in f['events']}
        discoveries=[]
        for e in scan.get('events') or []:
            if not isinstance(e,dict) or not e.get('id') or e['id'] in known:continue
            known.add(e['id']);discoveries.append(e)
            if len(discoveries)>=MAX_FINDINGS:break
        f['discovery_events']=discoveries
        # Preserve old frontend compatibility, but never overwrite assessment history.
        f['events']=(f['events']+discoveries)[:MAX_FINDINGS]
    f['last_decision_at']=f.get('updated_at')
    f['scored_findings_count']=sum(dict_or_empty(e.get('assessment')).get('score') is not None for e in f['events'])
    f['unscored_findings_count']=len(f['events'])-f['scored_findings_count']
    f['source_model_policy']=alpha.policy_summary()
    f['historical_event_study']=store.get_state(SUMMARY_KEY) or {'status':'not_collected','research_only':True,'validated_alpha':False}
    assessments=[e['source_assessment'] for e in f['events'] if isinstance(e.get('source_assessment'),dict)]
    f['source_model_summary']={'assessed':len(assessments),'qualified':sum(bool(a.get('qualified')) for a in assessments),
        'research_only':sum(a.get('status')=='research_only' for a in assessments),
        'unscored':sum(a.get('opportunity_score') is None for a in assessments)}
    for registry in dict_or_empty(f.get('signal_registry')).values():
        signals=registry.get('signals') or []
        registry['retained_signal_count']=len(signals)
        registry['signals']=signals[:MAX_SIGNALS]
    from .early_contracts import presentation as early_disclosure
    # Isolate new research projections from the two existing fund ledgers.
    try:
        f['early_disclosure']=early_disclosure(store,f['events']+(scan.get('events') or []))
        f['sources']={**f['sources'],**f['early_disclosure']['sources']}
    except Exception as exc:
        f['early_disclosure']={'status':'unavailable','error_type':type(exc).__name__,'research_only':True}
    try:
        from .contract_information import presentation as contract_information
        f['contract_information_advantage']=contract_information(store)
    except Exception as exc:
        f['contract_information_advantage']={'status':'unavailable','error_type':type(exc).__name__,'research_only':True,'trade_eligible':False}
    f['presentation_version']=VERSION
    return f
