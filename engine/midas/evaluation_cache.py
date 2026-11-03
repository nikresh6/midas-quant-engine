"""One cached summary per asset/period/scenario size, keyed by exact inputs."""
from copy import deepcopy
from hashlib import sha256
import json
from .evidence import data_fingerprint,EVIDENCE_VERSION


def evaluate_cached(store,evaluator,symbol,bars,idea,period,simulations):
    from .diagnostics import dashboard_payload
    identity={'data':data_fingerprint(bars),'version':EVIDENCE_VERSION,
              'candidates':[(s.family,s.fast,s.slow) for s in idea['candidates']],
              'training_count':idea.get('training_count'),'retired':idea.get('retired',()),'simulations':simulations}
    digest=sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    key=f'evaluation-cache:v3:{period}:{symbol}:{simulations}'
    cached=store.get_state(key)
    if cached and cached.get('identity')==digest:
        return deepcopy(cached['result'])
    result=evaluator(symbol,bars,idea,period,simulations)
    store.set_state(key,{'identity':digest,'result':dashboard_payload(result)})
    return result
