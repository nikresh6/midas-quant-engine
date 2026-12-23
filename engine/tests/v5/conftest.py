import numpy as np
import pytest
from datetime import date, timedelta


def make_market(n=900, seed=3, symbols=('SPY', 'QQQ', 'IWM', 'TLT', 'GLD'), start=date(2020, 1, 1)):
    """Deterministic correlated OHLC with one long drawdown. Test fixture, never evidence."""
    rng = np.random.default_rng(seed)
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += timedelta(days=1)
    common = rng.standard_t(5, n)*.006+.0004
    common[n//2:n//2+90] -= .004
    out = {}
    for i, s in enumerate(symbols):
        beta = 1. if i < 3 else -.2
        r = beta*common+rng.standard_t(5, n)*.004
        close = 100*np.exp(np.cumsum(r))
        opening = np.r_[100., close[:-1]]*np.exp(rng.normal(0, .002, n))
        out[s] = [{'t': t+'T05:00:00Z', 'o': float(o), 'h': float(max(o, c)*1.002), 'l': float(min(o, c)*.998), 'c': float(c), 'v': 1e6}
                  for t, o, c in zip(days, opening, close)]
    return out


def pytest_configure(config):
    config.addinivalue_line('markers', 'with_history: load the frozen historical study')


@pytest.fixture(autouse=True)
def no_past_study(request, monkeypatch, tmp_path):
    """Mechanics are tested without the frozen study, so new history cannot change them. Mark ``with_history`` to load it."""
    from midas.v5 import relations
    if 'with_history' not in request.keywords:
        monkeypatch.setattr(relations, 'HISTORY_FILE', tmp_path/'none.json')
    relations.history.cache_clear()
    yield
    relations.history.cache_clear()


@pytest.fixture(scope='session')
def market():
    return make_market()


@pytest.fixture(scope='session')
def ten():
    """The ten ETFs of the Adaptive Quant fund."""
    from midas.v5 import quant
    return make_market(780, 11, quant.UNIVERSE)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('MIDAS_ENV', 'development')
    monkeypatch.delenv('TIDB_HOST', raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH', str(tmp_path/'v5.db'))
    from midas.storage import Storage
    return Storage()
