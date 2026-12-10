import numpy as np
from midas.matching import explain_decision,rule_condition,RULES
from midas.core import signal

def test_rule_operands_match_core():
    rng=np.random.default_rng(42)
    for _ in range(20):
        p=100*np.exp(np.cumsum(rng.normal(.001,.01,200)))
        for rule in RULES:
            conditions=rule_condition(rule.family,p)
            assert all(c['passed'] for c in conditions)==bool(signal(rule,p)[-1])

def test_explanation_never_invents_older_operands():
    e=explain_decision({'selected_rule':'trend','match_count':9,'signal':1.,'scores':[{'rule':'trend','mean_5_session_return':.02,'penalized_score':.01}]})
    assert e['selected_score']['penalized_score']==.01 and not e['rule_operands_recorded']
