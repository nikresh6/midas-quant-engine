"""CPU-bounded daily review; queue state persists across process restarts."""
import time
from .core import bootstrap_stress


def drain(store, cpu_seconds=15., max_tasks=105):
    start=time.process_time()
    completed=[]
    for _ in range(max_tasks):
        if time.process_time()-start >= cpu_seconds:
            break
        task=store.claim_stress()
        if task is None:
            break
        try:
            summary=bootstrap_stress(task['payload']['returns'],n=10000)
            if store.finish_stress(task,summary=summary):
                completed.append(task['strategy_key'])
        except (ValueError,TypeError,KeyError) as exc:
            store.finish_stress(task,error=type(exc).__name__)
    return {'completed':completed,'cpu_seconds':round(time.process_time()-start,4),
            'budget_cpu_seconds':cpu_seconds,'max_tasks':max_tasks,
            'budget_note':'Non-preemptive; one bounded task may finish after the CPU budget'}
