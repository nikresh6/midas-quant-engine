from datetime import datetime,timezone,timedelta
from midas import alternative_ingestion as a
NOW=datetime(2026,12,10,18,tzinfo=timezone.utc)
ROW={'member':'Fixture','chamber':'House','ticker':'XYZ','trade_type':'buy','amount':'$1,001 - $15,000','tx_date':'2026-12-03','disclosed':'2026-12-09','asset':'XYZ Inc [ST]','link':'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2026/123.pdf'}
class Response:
    def __init__(self,payload):self.payload=payload
    def raise_for_status(self):pass
    def json(self):return self.payload

def test_public_fallback_requires_fresh_stock_disclosure_and_official_link(monkeypatch):
    monkeypatch.delenv('MIDAS_FMP_API_KEY',raising=False)
    def unavailable(now):raise ValueError('fixture source unavailable')
    monkeypatch.setattr(a,'fetch_fatcat_congress',unavailable)
    payload={'trades':[ROW,{**ROW,'ticker':'BAD','asset':'XYZ [OP]'},{**ROW,'ticker':'NO','link':'https://untrusted.example/report'}],
             'last_updated':NOW.isoformat(),'data_current':True,'cache_loading':False}
    monkeypatch.setattr(a.requests,'get',lambda url,**kw:Response(payload if url==a.CONGRESS_RECENT else {'trades':[]}))
    events,info=a.congressional(NOW,allow_public_fallback=True)
    assert len(events)==1 and events[0]['research_only']
    assert events[0]['provenance']['provider']=='CongressInvests'
    assert info['latest_disclosure']=='2026-12-09' and info['status']=='partial'
    payload['last_updated']=(NOW-timedelta(days=2)).isoformat()
    events,info=a.congressional(NOW,allow_public_fallback=True)
    assert not events and any(e['provider']=='CongressInvests' for e in info['errors'])
