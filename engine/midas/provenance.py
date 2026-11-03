"""Verified repository origins; external inspiration is never invented."""
ORIGINS={
 'trend':('2026-10-15','a10667447c8ee66283487b06b1a8b9259193b0ad','Sustained trends','Choppy reversals'),
 'reversion':('2026-10-15','a10667447c8ee66283487b06b1a8b9259193b0ad','Pullbacks inside a stable broader trend','Persistent declines'),
 'breakout':('2026-10-15','a10667447c8ee66283487b06b1a8b9259193b0ad','Emerging price trends','False breakouts and high costs'),
 'momentum':('2026-10-15','0da708d6b80de7405471fdcf7238cb39b5dc7b15','Persistent positive momentum','Abrupt momentum reversals'),
 'volatility':('2026-10-15','0da708d6b80de7405471fdcf7238cb39b5dc7b15','Breakouts within the fixed volatility band','Sudden volatility transitions'),
 'variance_ratio':('2026-10-16','1367b83078d23b3ddfed0531e6eae2c4c11519e0','Positive drift with persistent returns','Changing return dependence'),
 'efficiency_ratio':('2026-11-02','b6ed1ad4cc6d284da84e2cc7d31d53ab30de7304','Smooth positive directional trends','Noisy ranges and trend reversals'),
}


def metadata(row,lineage=None):
    family=row['family'];origin=ORIGINS.get(family)
    if origin is None:
        return {'source_category':'unknown','created_on':None,'source_url':None,'verified':False}
    created,commit,favorable,failure=origin
    return {'identity':row['key'],'created_on':lineage['created_on'] if lineage else created,
            'source_category':'internal controlled challenger' if lineage else 'code-reviewed internal registry',
            'source_url':f'https://github.com/nikresh6/midas-quant-engine/blob/{commit}/engine/midas/research.py',
            'source_url_scope':'Verified family registry history, not external publication or challenger-specific attribution',
            'verified':True,'author':None,'publication_date':None,
            'expected_favorable_conditions':favorable,'expected_failure_conditions':failure,
            'expectations_are_hypotheses':True,'parent':lineage.get('parent') if lineage else None,
            'parameters':{'fast':{'value':row['fast'],'meaning':'Short closed-bar lookback'},
                          'slow':{'value':row['slow'],'meaning':'Long closed-bar lookback'}},
            'lineage':lineage,'external_attribution_verified':False,'source_access':'Repository access required'}
