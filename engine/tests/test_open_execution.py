"""Opening journal tests use SQLite and offline market fixtures."""
from datetime import datetime,timezone
from copy import deepcopy
import pytest
from midas import experimental_funds as f,simulation as sim
from midas.storage import Storage
NOW=datetime(2026,12,10,15,40,tzinfo=timezone.utc)
CLOSE=datetime(2026,12,10,22,tzinfo=timezone.utc)
SESSION='2026-12-10'
PREV='2026-12-09'
CAL=[{'date':PREV,'open':'09:30','close':'16:00'},{'date':SESSION,'open':'09:30','close':'16:00'}]
@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'opening.sqlite'))
    return Storage()

def initial():
    a={**sim.empty(),'strategy_id':'etf-primary','last_session':PREV,'valuation_complete':True}
    a['history']=[{'session':PREV,'equity':10000.,'complete':True}]
    a['pending']['IWM']={'side':'buy','session':PREV,'budget':2000.,'reason':{'title':'test'}}
    return a

def test_open_then_close_matches_existing_execution_and_preserves_fill_timestamp():
    ledger=initial();marks={'IWM':{'open':100.,'close':103.}}
    old=deepcopy(ledger);sim.advance(old,SESSION,marks,CLOSE,PREV)
    opening=sim.opening_ledger(ledger,SESSION,{'IWM':{'open':100.,'close':100.}},NOW,PREV)
    assert opening['last_session']==PREV and len(opening['history'])==1
    assert opening['cash']<10000 and len(opening['trades'])==1 and not opening['pending']
    journal={'ledger':opening,'observed_at':NOW.isoformat(),'marks':{'IWM':{'open':100.,'close':100.}}}
    sim.advance(ledger,SESSION,marks,CLOSE,PREV,opening=journal)
    assert ledger['cash']==old['cash'] and ledger['equity']==old['equity']
    assert ledger['positions']==old['positions'] and ledger['history']==old['history']
    assert ledger['trades'][0]['fill_id']==old['trades'][0]['fill_id']
    assert ledger['trades'][0]['recorded_at']==NOW.isoformat()
    assert ledger['last_attribution']['status']=='reconciled'

def test_open_journal_is_immutable_and_does_not_update_close(store,monkeypatch):
    state=f.initialize_family(store,'quant')
    state['last_session']=PREV;state['primary']=initial()
    store.set_state(f.FAMILY_KEYS['quant'],state)
    monkeypatch.setattr(f,'prices',lambda *args:{'IWM':{'open':100.,'close':101.}})
    assert f.record_quant_open(store,object(),NOW,CAL)['status']=='completed'
    assert f.record_quant_open(store,object(),NOW,CAL)['status']=='already_saved'
    close=store.get_state(f.FAMILY_KEYS['quant'])
    assert close['primary']['pending'] and not close['primary']['trades']
    journal=f.recorded_open(store,close,SESSION)
    assert journal['ledger']['trades'][0]['price']==pytest.approx(100.1)
    assert not store.commit_quant_open(PREV,journal)

def test_open_waits_for_prices_and_does_not_make_up_fill(store,monkeypatch):
    state=f.initialize_family(store,'quant');state['last_session']=PREV;state['primary']=initial()
    store.set_state(f.FAMILY_KEYS['quant'],state)
    monkeypatch.setattr(f,'prices',lambda *args:{})
    assert f.record_quant_open(store,object(),NOW,CAL)['status']=='awaiting_open_prices'
    assert store.get_state(f.OPEN_KEY+SESSION) is None


def test_outstanding_open_survives_missed_close(store,monkeypatch):
    state=f.initialize_family(store,'quant');state['last_session']=PREV;state['primary']=initial()
    store.set_state(f.FAMILY_KEYS['quant'],state)
    monkeypatch.setattr(f,'prices',lambda *args:{'IWM':{'open':100.,'close':101.}})
    assert f.record_quant_open(store,object(),NOW,CAL)['status']=='completed'
    later=f.outstanding_open(store,state,'2026-12-11')
    assert later['session']==SESSION and later['ledger']['trades'][0]['recorded_at']==NOW.isoformat()
