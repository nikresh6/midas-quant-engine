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
    if family == 'occupation_reclaim':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close take the latest {slow+1} closes. Use the first as reference. '
              f'Count the {slow-1} intervening closes strictly below that reference, excluding both endpoints. '
              f'Enter or retain long only when at least {fast}% of those intervening closes are below '
              'the reference and the decision close is strictly above it. Otherwise exit to cash, '
              'including warmup and equality at the decision close. Ties inside the window stay in '
              'the denominator but do not count below. Recompute the reference each bar; no persistent '
              'holding timer or requirement for a fresh crossing. Apply exposure only to subsequent returns.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-12-02',
            source_type='original hypothesis',source_title='An Arcsine Law for Markov Random Walks',
            source_url='https://arxiv.org/abs/1703.00316',author='Gerold Alsmeyer and Fabian Buckmann',
            publication_date='2018-03-08',date_accessed='2026-12-02',
            original_vs_adapted='Original ETF recovery hypothesis using occupation-time concepts, not a replication or consequence of the theorem',
            source_category='Original hypothesis with verified probability preprint motivation',
            source_summary='The source defines the fraction of random-walk partial sums on one side of zero and extends arcsine occupation laws to Markov random walks.',
            source_access='ArXiv abstract and definition accessed',
            source_status='The theorem does not establish ETF predictability. Extreme occupation can occur by chance. Threshold, rolling price reference and recovery timing are unvalidated adaptations.',
            hypothesis='A return above a reference after spending most intervening sessions below it may identify recovery demand that can persist.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted finite positive closes',
            expected_favorable_conditions='Recovery from prolonged depressed price levels with continued demand',
            expected_failure_conditions='Random occupation extremes, reference-roll artifacts, failed recoveries, sparse signals, abrupt gaps and costs',
            parameters={'fast':{'value':fast,'meaning':'Inclusive minimum percentage of intervening closes below the reference'},
                        'slow':{'value':slow,'meaning':'Intervals from reference close to decision close; slow minus one occupation observations'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'feedback_asymmetry':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close compute the latest {slow} simple returns from {slow+1} closes. '
              'Compute Pearson correlation of each return with the next squared return, then '
              'the reverse correlation of each squared return with the next signed return. '
              f'Enter or retain long only when the first minus the second strictly exceeds {fast/100:g}. '
              'Otherwise exit to cash, including warmup and undefined correlations. '
              'Only fully observed adjacent pairs enter either correlation. Apply exposure to subsequent returns. '
              'No price-trend or latest-return-sign condition.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-12-01',
            source_type='original hypothesis',source_title='The leverage effect in financial markets: retarded volatility and market panic',
            source_url='https://arxiv.org/abs/cond-mat/0101120',author='Jean-Philippe Bouchaud, Andrew Matacz, Marc Potters',
            publication_date='2001-01-16',date_accessed='2026-12-01',
            original_vs_adapted='Original timing rule motivated by return-volatility directionality, not a paper replication',
            source_category='Original hypothesis with verified preprint motivation',
            source_summary='The source studies how earlier price changes relate to later volatility and distinguishes the reverse time direction.',
            source_access='ArXiv abstract and PDF accessed, including empirical correlation definition',
            source_status='Centered Pearson difference, lag one, threshold and ETF timing are unvalidated adaptations; correlation is not causation or significance.',
            hypothesis='A positive forward-minus-reverse feedback asymmetry may identify exposure less dominated by loss-driven volatility feedback.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted finite positive closes',
            expected_favorable_conditions='Persistent positive feedback asymmetry with favorable subsequent risk compensation',
            expected_failure_conditions='Noisy third-order dependence, outlier domination, structural changes, reverse-feedback contamination, crashes and costs',
            parameters={'fast':{'value':fast,'meaning':'Strict forward-minus-reverse Pearson correlation threshold in hundredths'},
                        'slow':{'value':slow,'meaning':'Simple returns in the rolling correlation sample; slow minus one adjacent pairs'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'record_pressure':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close take the latest {slow+1} closes, in time order. '
              'The first close anchors the running high and low but is not counted. '
              'Count each subsequent close strictly above all earlier closes in this window '
              'as an upward record, and each strictly below all earlier closes as a downward '
              'record. Equal retests count neither. Enter or retain long only when upward '
              f'count minus downward count is at least {fast}. Otherwise exit to cash, '
              'including warmup. Reset the record anchor to the first close of each rolling '
              'window. Apply only to subsequent returns; no latest-record or endpoint-drift requirement.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-30',
            source_type='original hypothesis',source_title='Universal Record Statistics of Random Walks and Levy Flights',
            source_url='https://arxiv.org/abs/0806.0057',author='Satya N. Majumdar and Robert M. Ziff',
            publication_date='2008-08-01',date_accessed='2026-11-30',
            original_vs_adapted='Original ETF timing hypothesis adapted from record-count statistics, not a trading-paper replication',
            source_category='Original hypothesis, verified statistical motivation',
            source_summary='The paper studies strict records in correlated random-walk paths and shows substantial record-count variation under its null assumptions.',
            source_access='ArXiv abstract and PDF record definition and random-walk assumptions accessed',
            source_status='Record imbalance, rolling anchors, the threshold of ten and ETF continuation are unvalidated adaptations. A record imbalance is not statistical significance or proof of alpha.',
            hypothesis='Repeated expansion of the upper price frontier relative to the lower frontier may reflect persistent buying pressure.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted finite positive closes',
            expected_favorable_conditions='Repeated upward frontier advances during persistent demand',
            expected_failure_conditions='Random record imbalance, stale accumulated records, rolling-anchor changes, abrupt crashes, ties and transaction costs',
            parameters={'fast':{'value':fast,'meaning':'Minimum upward minus downward record count, inclusive threshold'},
                        'slow':{'value':slow,'meaning':'Return intervals in the rolling window; uses slow plus one closes'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'bounce_relief':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close calculate {slow} log returns. Split the latest '
              f'{fast} returns from the preceding {slow-fast}, with no cross-boundary pair. '
              'In each segment form x=r[:-1] and y=r[1:], center each separately, and '
              'compute sum((x-mean(x))*(y-mean(y)))/(len(x)-1). Require both covariances '
              'strictly below -1e-24. Each bounce proxy is 2*sqrt(-covariance). Enter '
              'or retain long only if the recent proxy is strictly less than 0.75 times '
              'the older proxy. Otherwise exit to cash, including equality, unidentified '
              'covariance and warmup. Apply only to subsequent returns; no drift or latest-return-sign filter.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-29',
            source_type='original hypothesis',source_title='A Simple Implicit Measure of the Effective Bid-Ask Spread in an Efficient Market',
            source_url='https://doi.org/10.1111/j.1540-6261.1984.tb03897.x',author='Richard Roll',
            publication_date='1984-09',date_accessed='2026-11-29',
            original_vs_adapted='Original ETF timing hypothesis adapting the Roll covariance proxy to log returns and disjoint rolling segments, not a replication',
            source_category='Original hypothesis, verified microstructure motivation',
            source_summary='Under efficiency and stationarity assumptions, negative serial covariance of price changes relates to effective spread.',
            source_access='Publisher full-text method and assumptions accessed',
            source_status='Daily log-return covariance is an unverified liquidity proxy, not a quote, measured spread or permission to lower trading costs. Segment lengths, 25 percent contraction and timing are unvalidated adaptations.',
            hypothesis='A contraction in inferred trading friction may precede improved liquidity and subsequent ETF returns.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes; at least 21 returns per disjoint segment',
            expected_favorable_conditions='Easing temporary trading friction before prices incorporate improved liquidity',
            expected_failure_conditions='Return predictability unrelated to spreads, nonstationarity, noisy daily covariance, unidentified positive covariance, crashes and costs',
            parameters={'fast':{'value':fast,'meaning':'Number of recent completed log returns'},
                        'slow':{'value':slow,'meaning':'Total completed return window; older segment has slow minus fast returns'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'permutation_order':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close calculate {slow} log returns and every overlapping '
              'four-return ordering. Exclude patterns with any adjacent sorted gap <=1e-12; '
              'never jitter or fill ties. Require at least 96 usable patterns. Compute '
              'minus sum(p*log(p))/log(24) from relative ordering frequencies. Enter or '
              f'retain long only if entropy is strictly below {fast}/100 and the current '
              f'close exceeds the close {slow} bars earlier. Otherwise exit to cash, '
              'including equality, insufficient patterns and warmup. Apply only to subsequent returns.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-28',
            source_type='original hypothesis',source_title='Permutation Entropy: A Natural Complexity Measure for Time Series',
            source_url='https://doi.org/10.1103/PhysRevLett.88.174102',author='Christoph Bandt and Bernd Pompe',
            publication_date='2002-04-11',date_accessed='2026-11-28',
            original_vs_adapted='Original ETF trend-conditioning hypothesis using adapted ordinal entropy; not a trading-paper replication',
            source_category='Original hypothesis, verified statistical method',
            source_summary='Relative frequencies of neighboring-value orderings quantify temporal complexity.',
            source_access='Publisher abstract and February 18, 2002 manuscript PDF, definitions and normalized entropy discussion accessed',
            method_source_url='https://materias.df.uba.ar/dnla2019c1/files/2019/03/permutation_entropy.pdf',
            source_status='The source does not establish ETF alpha. Four returns, 96-pattern minimum, deterministic tie exclusion and 90 percent seed threshold are predeclared research choices, not significance tests.',
            hypothesis='Ordered rather than nearly uniform return patterns may identify positive trends with less noise and better subsequent cost-adjusted returns.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes; at least 96 strict four-return patterns',
            expected_favorable_conditions='Stable ordered return dynamics during positive drift',
            expected_failure_conditions='Order without directional predictability, regime shifts, overlapping-pattern dependence, finite-sample entropy bias, ties, sparse exposure and costs',
            parameters={'fast':{'value':fast,'meaning':'Strict normalized permutation entropy ceiling in percent'},
                        'slow':{'value':slow,'meaning':'Completed log-return window; embedding dimension fixed at four'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'tail_compensation':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close calculate {slow} log returns. Keep strictly negative '
              'returns as positive loss magnitudes and sort largest first. Require at least '
              f'{fast+1} losses. Gamma is the mean log magnitude of the largest {fast} losses '
              f'minus the log magnitude of loss rank {fast+1}. Enter or retain long only '
              'when gamma is strictly greater than 1/3. Otherwise exit to cash, including '
              'equality, tied-tail zero gamma, insufficient losses and warmup. Apply only '
              'to subsequent returns. No positive-drift filter.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-24',
            source_type='original hypothesis',source_title='Tail Risk and Asset Prices',
            source_url='https://doi.org/10.1093/rfs/hhu039',author='Bryan Kelly and Hao Jiang',
            publication_date='2014-06-16',date_accessed='2026-11-24',
            original_vs_adapted='Original single-ETF rolling tail-shape timing proxy inspired by cross-sectional tail-risk compensation research, not a replication',
            source_category='Original hypothesis, verified academic motivation',
            source_summary='The source estimates common tail risk from many stock returns and relates it to subsequent returns.',
            source_access='Publisher and NBER abstract retrieved; NBER full PDF access returned 403, no full-paper reading claimed',
            method_source_url='https://search.r-project.org/CRAN/refmans/ReIns/html/Hill.html',
            source_status='No cross-sectional common factor is estimated here. Fixed tail count, 1/3 threshold and daily timing are unvalidated adaptations; a finite sample does not prove a Pareto law or moment existence.',
            hypothesis='A heavier realized downside tail may proxy risk that subsequently earns compensation.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes and at least fast+1 negative returns',
            expected_favorable_conditions='Tail risk priced before compensation is realized',
            expected_failure_conditions='Continuing crashes, sparse extremes, threshold and sample bias, non-Pareto losses, single-ETF proxy mismatch and costs',
            parameters={'fast':{'value':fast,'meaning':'Number of largest losses used in Hill log-excess average'},
                        'slow':{'value':slow,'meaning':'Completed log-return window from which negative losses are selected'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'passage_speed':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close take {slow+1} closes. For every starting close '
              'with all ten subsequent closes inside that window, measure the first lag 1..10 '
              f'whose cumulative log return reaches +{fast}/100 and separately -{fast}/100. '
              'Assign 11 to a threshold not reached within ten bars. Include every eligible '
              'start, including both censored outcomes. Enter or retain long only when the '
              'sum of gain times is strictly smaller than the sum of loss times. Otherwise '
              'exit to cash, including equality and warmup. Apply only to subsequent returns.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-23',
            source_type='original hypothesis',source_title='Inverse Statistics in Economics: The gain-loss asymmetry',
            source_url='https://arxiv.org/abs/cond-mat/0211039',author='Mogens H. Jensen, Anders Johansen and Ingve Simonsen',
            publication_date='2002-11-02',date_accessed='2026-11-23',
            original_vs_adapted='Original rolling ETF timing hypothesis adapted from first-passage statistics; not a replication of the descriptive DJIA study',
            source_category='Original hypothesis, verified statistical motivation',
            source_summary='The paper compares waiting-time distributions for first reaching equal positive and negative log-return thresholds.',
            source_access='ArXiv abstract and PDF first-passage definition accessed',
            source_status='The source does not validate this trading rule. Fixed ten-bar censoring, rolling averages, raw undetrended prices and directional timing are adaptations.',
            hypothesis='A market where recent completed gains reach a fixed target faster than losses may have persistent favorable directional pressure.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes, no intrabar barrier fills assumed',
            expected_favorable_conditions='Persistent favorable first-passage asymmetry',
            expected_failure_conditions='Regime reversals, overlapping paths, censoring and horizon sensitivity, threshold scale mismatch and costs',
            parameters={'fast':{'value':fast,'meaning':'Symmetric cumulative log-return barrier in percentage points'},
                        'slow':{'value':slow,'meaning':'Completed return window; each historical start needs ten fully observed subsequent bars'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'median_block':
        fast,slow=row['fast'],row['slow']
        rule=(f'After {slow} completed returns, retain the newest {fast}*floor({slow}/{fast}) '
              f'log returns, discard the oldest remainder, and divide chronologically into {fast} '
              'equal nonoverlapping blocks. Compute each block arithmetic mean log return, '
              'then their median, averaging the two middle means for even block counts. '
              'Enter or retain long only if this median is strictly positive. Otherwise exit '
              'to cash, including zero and warmup. Apply target to subsequent returns only.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-22',
            source_type='original hypothesis',source_title='Mean estimation and regression under heavy-tailed distributions, a survey',
            source_url='https://arxiv.org/abs/1906.04280',author='Gabor Lugosi and Shahar Mendelson',
            publication_date='2019-06-10',date_accessed='2026-11-22',
            original_vs_adapted='Original ETF timing hypothesis using an adapted median-of-means estimator, not a trading-paper replication',
            source_category='Original hypothesis, verified statistical method',
            source_summary='A median across separate sample means reduces sensitivity to a minority of contaminated blocks.',
            source_access='ArXiv abstract and PDF median-of-means discussion accessed',
            source_status='Independent-sample statistical guarantees do not establish alpha or confidence bounds for dependent market returns.',
            hypothesis='Positive robust block drift may persist when ordinary cumulative returns are distorted by isolated shocks.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Persistent positive drift with a minority of contaminated blocks',
            expected_failure_conditions='Regime changes, dependent blocks, alignment sensitivity, missed rare gains, persistent losses and turnover costs',
            parameters={'fast':{'value':fast,'meaning':'Number of disjoint equal-size blocks, at least three'},
                        'slow':{'value':slow,'meaning':'Warmup return window; oldest remainder discarded to form equal blocks'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'bipower_gap':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close use {slow} log returns from {slow+1} closes. '
              'Scale returns by their maximum absolute magnitude. RV=sum(x*x); '
              f'BV=(pi/2)*{slow}/({slow}-1)*sum(abs(x[t]*x[t-1])). '
              f'Gap=max(0,1-BV/RV). Enter or retain long only when gap < {fast}/100 '
              'and final close exceeds first close. Otherwise exit to cash. Warmup and '
              'maximum absolute log return <=1e-12 are cash. Apply only to subsequent returns.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-21',
            source_type='original hypothesis',source_title='Power and Bipower Variation with Stochastic Volatility and Jumps',
            source_url='https://doi.org/10.1093/jjfinec/nbh001',
            author='Ole E. Barndorff-Nielsen and Neil Shephard',publication_date='2004-01',date_accessed='2026-11-21',
            original_vs_adapted='Original daily ETF timing proxy adapted from a high-frequency variation estimator, not a replication or jump test',
            source_category='Original hypothesis, verified academic method',
            source_summary='Adjacent absolute-return products can estimate continuous variation robustly to rare jumps under high-frequency asymptotic assumptions.',
            method_source_url='https://public.econ.duke.edu/~get/browse/courses/883/Spr16/COURSE-MATERIALS/Z_Papers/BNSJFEC2004.pdf',
            source_access='University-hosted published paper abstract, introduction and equations 1-3 accessed',
            source_status='Daily observations cannot establish the cited high-frequency jump decomposition. Threshold, finite-sample factor and directional timing are unvalidated adaptations.',
            hypothesis='Positive drift with little isolated-shock variation may persist more reliably than drift dominated by isolated large moves.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily proxy hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Persistent drift with diffuse variation',
            expected_failure_conditions='Clustered jumps evade filter, calm declines, abrupt reversals, daily sampling bias, costs and missing profitable jump continuation',
            parameters={'fast':{'value':fast,'meaning':'Maximum positive bipower deficit as percent of squared variation, strict threshold'},
                        'slow':{'value':slow,'meaning':'Completed log-return window length'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'fip_continuity':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close take {slow+1} closes spanning {slow} returns. '
              'Count strictly rising adjacent closes as up and strictly falling closes as down. '
              'Exact ties count as neither but remain in the denominator. Enter or retain long '
              f'only when the final close exceeds the first and 100*(up-down) > {fast}*{slow}. '
              'Otherwise exit to cash, including equality and insufficient history. '
              'Apply the target only to the subsequent return. No skipped month or short position.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-21',
            research_status='WITHDRAWN_DUPLICATE',duplicate_of='https://github.com/nikresh6/midas-quant-engine/pull/11',
            source_type='peer-reviewed paper',source_title='Frog in the Pan: Continuous Information and Momentum',
            source_url='https://doi.org/10.1093/rfs/hhu003',
            author='Zhi Da, Umit G. Gurun and Mitch Warachka',publication_date='2014-07',date_accessed='2026-11-21',
            original_vs_adapted='Adapted information-discreteness measure; original binary ETF time-series application, not a replication',
            source_category='Adapted from verified academic research',
            source_summary='Frequent gradual information may receive less attention; the paper measures continuity using return-sign frequencies conditional on cumulative returns.',
            method_source_url='https://business.uq.edu.au/sites/default/files/events/files/mitch-warachka-paper.pdf',
            source_access='Publisher abstract and university-hosted November 2011 manuscript introduction and equation 1 accessed',
            source_status='Published stock cross-sectional results do not validate ETF timing. Fixed threshold, shorter window, daily rebalancing and no skipped month are unproven adaptations.',
            hypothesis='Broad sign participation in positive cumulative returns may capture gradual underreaction more effectively than return magnitude alone.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Gradual gains from persistent underreaction',
            expected_failure_conditions='Sudden reversals, small frequent gains masking rare large losses, highly attended ETFs, changing regimes and turnover costs',
            parameters={'fast':{'value':fast,'meaning':'Minimum net up-minus-down session share in percentage points, strict threshold'},
                        'slow':{'value':slow,'meaning':'Number of completed returns in the sign and cumulative-return window'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'vol_stability':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close use {slow} simple returns from {slow+1} closes. '
              f'Compute sample standard deviation, denominator {fast-1}, for every '
              f'overlapping {fast}-return subwindow, giving {slow-fast+1} volatility '
              'estimates. Divide their population standard deviation by their mean. '
              'Enter or retain long only when this coefficient of variation is strictly '
              'below 0.25. Otherwise exit to cash, including warmup or mean volatility '
              '<=1e-12. Apply only to subsequent returns. No drift or volatility-level filter.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-20',
            source_type='original hypothesis',source_title='Unknown Unknowns: Uncertainty About Risk and Stock Returns',
            source_url='https://personal.eur.nl/vanbekkum/2018JFQA_unknown_unknowns.pdf',
            author='Guido Baltussen, Sjoerd van Bekkum and Bart van der Grient',publication_date='2018-08',date_accessed='2026-11-20',
            original_vs_adapted='Original realized-volatility ETF timing proxy inspired by option-implied stock uncertainty research; not a replication',
            source_category='Original hypothesis, verified peer-reviewed motivation',
            source_summary='The source studies future stock returns against dispersion in implied volatility normalized by its mean.',
            source_access='Author-hosted PDF abstract, introduction and measurement/data passages accessed',
            source_status='Historical rolling volatility is not expected option-implied volatility. OptionMetrics history unavailable here. No claim that the source validates ETF timing or the 0.25 cutoff.',
            hypothesis='More stable estimated risk may indicate a more favorable environment for long exposure than unstable estimated risk.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes; no options data used',
            expected_favorable_conditions='Persistent risk conditions without abrupt changes in volatility',
            expected_failure_conditions='Stable declines, sudden jumps after calm periods, overlapping-estimator artifacts, proxy mismatch and costs',
            parameters={'fast':{'value':fast,'meaning':'Return count in each rolling sample-volatility estimate'},
                        'slow':{'value':slow,'meaning':'Total return window containing slow-fast+1 overlapping volatility estimates'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'lskew_premium':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close use {slow} simple returns from {slow+1} closes. '
              'Sort returns and center/scale by their range. With zero-based rank j '
              'and n returns, calculate b0=mean(x), b1=mean(x*j/(n-1)), '
              'b2=mean(x*j*(j-1)/((n-1)*(n-2))). L2=2*b1-b0 and L3=6*b2-6*b1+b0. '
              f'Enter or retain long only when L3/L2 is strictly below -{fast}/100. '
              'Otherwise exit to cash, including warmup, constant windows or nonpositive '
              'L2. Apply only to subsequent returns. No trend or last-return condition.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-19',
            source_type='original hypothesis',source_title='Expected Idiosyncratic Skewness (economic motivation)',
            source_url='https://scholarsarchive.byu.edu/facpub/8929/',
            author='Brian H. Boyer, Todd Mitton and Keith Vorkink',publication_date='2010 journal issue; 2009 online',date_accessed='2026-11-19',
            original_vs_adapted='Original ETF time-series L-skewness rule inspired by stock skewness pricing; not a replication',
            source_category='Original hypothesis, verified peer-reviewed motivation and method documentation',
            source_summary='The abstract links higher expected idiosyncratic stock skewness with lower returns and cautions that lagged skewness alone forecasts poorly.',
            method_source_url='https://search.r-project.org/CRAN/refmans/EnvStats/html/lMoment.html',
            method_source_title='EnvStats lMoment documentation, unbiased L-moment estimators, citing Hosking (1990)',
            source_access='BYU author repository abstract and CRAN method formulas accessed',
            source_status='Total ETF return L-skewness is not expected idiosyncratic stock skewness. No literature support claimed for this timing rule or fixed threshold.',
            hypothesis='Negative distributional asymmetry may indicate compensation for unwanted tail risk; this ETF timing transfer is unproven.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Stable skewness pricing with recovery from asymmetric downside risk',
            expected_failure_conditions='Persistent crashes, poor skewness forecasts, wrong cross-sectional-to-time-series transfer, changing distributions and costs',
            parameters={'fast':{'value':fast,'meaning':'Magnitude of negative L-skewness entry threshold in hundredths'},
                        'slow':{'value':slow,'meaning':'Number of completed simple returns for L-moment estimation'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'wealth_consensus':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close use the last {slow} simple returns from {slow+1} '
              f'closes. Create {fast} equal-prior constant ETF/cash mixes with ETF weights '
              'evenly spaced from zero to one. For each mix sum log(1+weight*return) '
              'over the window, assuming zero-interest cash and frictionless virtual '
              'rebalancing. Normalize exponentiated log wealth after subtracting its '
              'maximum. Average ETF weights using these relative wealth weights. Enter '
              'or retain long only when this vote is strictly above 0.55; otherwise exit '
              'to cash, including warmup. Only subsequent returns earn the target. The '
              'virtual mixes are features, not traded portfolios or net performance.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-18',
            source_type='original hypothesis',source_title='Universal Portfolios (method source)',
            source_url='https://isl.stanford.edu/~cover/papers/universal_portfolios.pdf',
            author='Thomas M. Cover',publication_date='1996-10-23 (date on accessed manuscript)',date_accessed='2026-11-18',
            original_vs_adapted='Original finite-window binary ETF rule adapted from wealth-weighted constant rebalanced portfolios',
            source_category='Original trading hypothesis, verified author-hosted method',
            source_summary='The source averages constant rebalanced allocations using their accumulated historical wealth.',
            source_access='Stanford-hosted manuscript abstract and introduction including equations 1-6 accessed',
            source_status='Finite window, discrete expert grid and binary threshold change the method. Source asymptotic guarantees do not apply. No claimed ETF alpha.',
            hypothesis='Broad wealth support across fixed allocation experts may identify persistent risk-on opportunities more reliably than selecting a single hindsight winner.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Persistent gains with broad support for larger risky allocations',
            expected_failure_conditions='Regime reversals, sparse threshold crossings, hypothetical frictionless expert bias, missed mild trends and zero-interest cash assumptions',
            parameters={'fast':{'value':fast,'meaning':'Number of evenly spaced ETF/cash allocation experts including both endpoints'},
                        'slow':{'value':slow,'meaning':'Completed simple returns in each restarted expert wealth window'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'news_relief':
        fast,slow=row['fast'],row['slow']
        rule=(f'Use the last {slow} completed simple returns from {slow+1} closes. '
              'Regress each observed next squared return on an intercept and separate '
              f'negative/nonnegative lagged squared returns, requiring at least {fast} '
              'predictors of each sign. Scale predictor and response squares by the mean '
              'lagged square, which must exceed 1e-24. Require design rank three and '
              'current return magnitude no larger than the observed maximum in its sign '
              'branch. Enter or retain long only if window mean return is positive, '
              'intercept >=0, downside slope > upside slope >=0, and forecast next squared '
              'return is strictly between zero and 80% of mean fitted response squares. '
              'Otherwise exit to cash, including warmup or unavailable fits. Apply only '
              'to subsequent returns. The unknown next outcome is never fitted.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-17',
            source_type='original hypothesis',source_title='Measuring and Testing the Impact of News on Volatility (method source)',
            source_url='https://www.nber.org/papers/w3681',
            author='Robert F. Engle and Victor K. Ng',publication_date='1991-04',date_accessed='2026-11-17',
            original_vs_adapted='Original ETF risk-timing rule inspired by asymmetric news-impact research, not a replication',
            source_category='Original trading hypothesis, verified preprint abstract',
            source_summary='The authors compare how positive and negative news affect subsequent volatility and introduce news-impact diagnostics.',
            source_access='NBER indexed abstract and publisher indexed abstract/introduction accessed; direct NBER page and PDF returned 403',
            source_status='No full-paper replication. Raw returns proxy news; squared returns estimate second moments rather than centered innovation variance. Source does not validate this trading rule.',
            hypothesis='Avoiding forecast risk increases associated with negative shocks may improve risk-adjusted exposure when trailing drift is positive.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes; no text-news feed required',
            expected_favorable_conditions='Stable downside-asymmetric shock propagation and positive trailing drift',
            expected_failure_conditions='Unstable risk forecasts, jumps, sparse sign samples, wrong news proxy, reversed asymmetry, foregone rebounds and turnover',
            parameters={'fast':{'value':fast,'meaning':'Minimum completed predictors in EACH sign branch'},
                        'slow':{'value':slow,'meaning':'Trailing simple-return count, yielding slow minus one observed squared-return response pairs'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'threshold_response':
        fast,slow=row['fast'],row['slow']
        rule=(f'Use the last {slow} completed simple returns, requiring {slow+1} closes. '
              f'Construct {slow-1} observed lag-return/next-return pairs. Keep pairs whose '
              'lag is negative if the latest return is negative, otherwise nonnegative. '
              f'Require at least {fast} matching pairs, predictor centered sum of squares '
              '>1e-24, and latest return within their predictor range. Fit OLS with '
              'intercept and slope and forecast from the latest return. Enter or retain '
              'long only if forecast >0.0016. Otherwise exit to cash, including warmup '
              'and unavailable fits. Apply positions only to subsequent returns. The '
              'latest return is an observed response in the last fitted pair, but its '
              'unknown successor is never fitted. No threshold optimization or significance claim.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-16',
            source_type='original hypothesis',source_title='Inference in TAR Models (method source)',
            source_url='https://users.ssc.wisc.edu/~behansen/papers/snde_97.pdf',
            author='Bruce E. Hansen',publication_date='1997-04',date_accessed='2026-11-16',
            original_vs_adapted='Original ETF trading hypothesis adapted from two-regime threshold autoregression',
            source_category='Original trading hypothesis, verified peer-reviewed method',
            source_summary='The paper fits different autoregressive coefficients in regimes separated by a lagged observable threshold.',
            source_access='Author-hosted PDF abstract, introduction and sections 2.1-2.3 accessed',
            source_status='Source application is unemployment, not ETF alpha. This adaptation fixes the zero threshold and one-bar lag rather than estimating them.',
            hypothesis='Asymmetric return response after gains and losses may contain continuation or reversal information lost by a pooled linear model.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Stable asymmetric serial return dependence with enough observations in the current sign regime',
            expected_failure_conditions='Noisy conditional means, thin regimes, changing coefficients, outliers, a wrong zero boundary and turnover costs',
            parameters={'fast':{'value':fast,'meaning':'Minimum completed labeled pairs in the selected sign regime'},
                        'slow':{'value':slow,'meaning':'Trailing simple-return count, with slow minus one completed response pairs'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'latent_trend':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close, restart a two-state level/slope Kalman filter on '
              f'the last {slow+1} log closes. Initialize level at the first log close, slope '
              'zero and covariance R times identity. R is the sample variance of window '
              'log returns, floored at 1e-12. Transition is [[1,1],[0,1]], observation [1,0], '
              f'process covariance diag(0,R/{fast}^3), observation variance R. Process '
              'remaining closes with prediction and measurement updates only, no backward '
              'smoothing. Enter or retain long if final slope exceeds 0.0016 plus 1.645 '
              'times its model standard error. Otherwise exit to cash, including warmup. '
              'Apply positions only to subsequent returns. Plug-in uncertainty is not '
              'a calibrated probability of profit.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-15',
            source_type='original hypothesis',source_title='State space modeling: Local Linear Trends (method source)',
            source_url='https://www.statsmodels.org/stable/examples/notebooks/generated/statespace_local_linear_trend.html',
            author='statsmodels developers (documentation)',date_accessed='2026-11-15',
            original_vs_adapted='Original ETF trading hypothesis adapted from the documented local linear trend state equations',
            source_category='Original trading hypothesis, verified state-space method',
            source_summary='The documentation separates an observed series from a latent level and evolving slope, with explicit state and observation noise.',
            source_access='Official model equations and implementation documentation accessed',
            source_status='Documentation demonstrates a statistical method, not ETF profitability. This rule uses fixed variance ratios, not source maximum likelihood fitting.',
            hypothesis='Persistent latent price drift that exceeds model uncertainty may be more useful than raw trend signs.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Smooth persistent trends with locally stable noise',
            expected_failure_conditions='Abrupt reversals, jumps, correlated errors, misspecified variance ratios and underestimated parameter uncertainty',
            parameters={'fast':{'value':fast,'meaning':'Slope smoothness: slope-process variance is observation variance divided by fast cubed'},
                        'slow':{'value':slow,'meaning':'Return intervals in the restarted filter window, requiring slow plus one closes'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'rank_shift':
        fast,slow=row['fast'],row['slow']
        rule=(f'After a completed bar, form the last {slow} simple returns. Compare each '
              f'of the latest {fast} returns with each of the preceding {slow-fast} returns, '
              'using disjoint windows. Score one for a larger recent return, half for an '
              'exact tie, zero otherwise; average over all pairs. Enter or retain long '
              'only when this fraction is strictly above 0.60 and the median recent '
              'return is strictly positive. Exit to cash otherwise, including warmup. '
              'Apply the position only to subsequent returns. No significance or profit '
              'probability is implied by the pairwise fraction.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-14',
            source_type='original hypothesis',source_title='Combining Information, Probability of Superiority (method source)',
            source_url='https://www.nist.gov/system/files/documents/2017/05/09/combine-1.pdf',
            author='James Yen, NIST (method source)',publication_date='2002-09-26',date_accessed='2026-11-14',
            original_vs_adapted='Original ETF hypothesis using the documented pairwise rank effect size',
            source_category='Original trading hypothesis, verified statistical method',
            source_summary='NIST course notes define a pairwise probability-of-superiority estimate with half credit for ties.',
            source_access='PDF title and Probability of Superiority section, printed pages 102-105, accessed',
            source_status='The method source offers no ETF alpha evidence; 0.60 is a fixed research threshold, not a significance cutoff.',
            hypothesis='A broad relative improvement in daily returns may persist without requiring large outlier-driven mean gains.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Persistent broad upward distribution shift in returns',
            expected_failure_conditions='Short-lived shifts, volatility-only distribution changes, costly turnover, rare large losses and serial dependence',
            parameters={'fast':{'value':fast,'meaning':'Recent return count'},
                        'slow':{'value':slow,'meaning':'Total return count; slow minus fast is disjoint older reference count'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'variance_compensation':
        fast,slow=row['fast'],row['slow']
        rule=(f'Use the last {slow} completed simple returns. For each observed outcome with '
              f'{fast} preceding returns inside that window, compute their sample variance '
              f'with denominator {fast-1}, excluding the outcome. Fit OLS with an intercept '
              'from those lagged variances to observed next returns. Standardize predictors '
              'using only the fitted pairs. Forecast the next return from the variance of the '
              f'latest {fast} returns. Enter or retain long only when slope is positive, forecast '
              'exceeds 0.0016, and current variance lies within the fitted predictor range. '
              'Otherwise cash, including warmup or predictor standard deviation <=1e-12. '
              'Only subsequent returns earn the position.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-13',
            source_type='preprint',source_title='There is a Risk-Return Tradeoff After All',
            source_url='https://www.nber.org/papers/w10913',
            author='Eric Ghysels, Pedro Santa-Clara and Rossen Valkanov',
            publication_date='2004-11',date_accessed='2026-11-13',
            original_vs_adapted='Original daily ETF OLS adaptation, not replication of monthly mixed-data-sampling estimation',
            source_category='Adapted risk-compensation hypothesis',
            source_summary='The paper studies the conditional mean-variance relation of aggregate stock returns using daily data to forecast monthly variance.',
            source_access='Indexed NBER abstract retrieved by search; direct page returned 403; full paper not read',
            source_status='Aggregate monthly equity findings do not validate this daily ETF timing rule or a claim of statistical significance.',
            hypothesis='A locally positive relation between lagged variance and returns may identify periods with compensation for bearing risk.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Stable positive conditional risk-return relation with sufficient variance variation',
            expected_failure_conditions='Noisy conditional means, negative volatility feedback, changing risk prices, outliers and non-equity ETF exposures',
            parameters={'fast':{'value':fast,'meaning':'Strictly preceding return count for each sample-variance feature'},
                        'slow':{'value':slow,'meaning':'Total trailing returns, producing slow minus fast observed feature/outcome pairs'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'spell_hazard':
        fast,slow=row['fast'],row['slow']
        rule=(f'Use the last {slow} completed simple returns. A negative spell starts after a '
              'nonnegative return and ends on a nonnegative return. Exclude any spell whose '
              'start precedes the window. If the current return is negative, collect observed '
              'next returns after historical spells reached exactly the current age. Never '
              'label the current endpoint with its unknown next return. Enter or retain long '
              f'only with at least {fast} observed outcomes, (nonnegative outcomes + 1)/(count + 2) '
              'strictly above 0.60 and mean next return strictly above 0.0016. Otherwise exit '
              'to cash, including warmup and unknown starts. Apply only to subsequent returns.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-12',
            source_type='preprint',source_title='Hysteresis and Duration Dependence of Financial Crises in the US: Evidence from 1871-2016',
            source_url='https://arxiv.org/abs/1610.00259',author='Rui Menezes and Sonia Bentes',
            publication_date='2016-10-02',date_accessed='2026-11-12',
            original_vs_adapted='Original daily ETF discrete-spell rule; not the source monthly survival-model implementation',
            source_category='Adapted duration hypothesis',
            source_summary='The authors examine whether the probability of ending consecutive monthly declines depends on their duration.',
            source_access='arXiv abstract accessed; full paper not read',
            source_status='Monthly index findings do not validate daily ETF duration timing or these thresholds.',
            hypothesis='Selling pressure may exhaust at characteristic spell ages, allowing a positive next-bar outcome after costs.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Repeatable short-lived selling spells with enough historical age-matched outcomes',
            expected_failure_conditions='Sparse long spells, structural declines, changing hazard, large negative tails and turnover costs',
            parameters={'fast':{'value':fast,'meaning':'Minimum observed next-return outcomes at the same spell age'},
                        'slow':{'value':slow,'meaning':'Trailing completed return intervals for spell estimation'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'prospect_discount':
        fast,slow=row['fast'],row['slow']
        rule=(f'After {slow} return intervals, partition the latest {(slow//fast)*fast} intervals '
              f'into {slow//fast} nonoverlapping {fast}-bar simple returns ending at the decision close. '
              'Sort returns. Apply cumulative prospect value with curvature 0.88, loss multiplier '
              '2.25, gain weighting exponent 0.61 and loss exponent 0.69. Divide by the mean of '
              'absolute returns each raised to 0.88. Enter or retain long only when this normalized '
              'value is strictly below -1; otherwise cash. Flat windows and warmup stay cash. '
              'Positions apply only to subsequent returns. Ignore any oldest incomplete block.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-11',
            source_type='peer-reviewed paper',source_title='Prospect Theory and Stock Returns: An Empirical Test',
            source_url='https://nicholasbarberis.github.io/bmw17b.pdf',
            author='Nicholas Barberis, Abhiroop Mukherjee and Baolian Wang',
            publication_date='2016-11',date_accessed='2026-11-11',
            original_vs_adapted='Original ETF time-series adaptation; not the published stock cross-sectional strategy',
            source_category='Adapted behavioral hypothesis',
            source_summary='Investor demand for appealing historical distributions may depress their subsequent returns.',
            source_access='Author-hosted paper abstract and preference/empirical-definition sections accessed',
            source_status='Published monthly stock excess-return evidence does not validate raw-return ETF timing.',
            hypothesis='Unappealing return distributions may temporarily discourage demand and offer a subsequent return premium.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Temporary behavioral aversion followed by demand normalization',
            expected_failure_conditions='Persistent fundamental declines, no ETF behavioral discount, arbitrary zero reference, costs and unstable tails',
            parameters={'fast':{'value':fast,'meaning':'Completed return intervals per nonoverlapping outcome block'},
                        'slow':{'value':slow,'meaning':'Warmup and maximum trailing return window; discard incomplete oldest block'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'bayes_shift':
        fast,slow=row['fast'],row['slow']
        rule=(f'Use the last {slow} completed log returns. Compare no break with one break '
              f'at every split leaving at least {fast} returns on each side. Assume independent '
              f'Gaussian returns with fixed 1% bar standard deviation and segment-mean prior '
              f'N(0,0.0001/{fast}). Give no break half the prior mass and divide the remaining '
              'half equally among splits. Integrate segment means analytically. Enter or remain '
              'long only when posterior break probability exceeds 50% and mixture probability '
              'that the current mean exceeds 0.0016 is above 80%. Otherwise cash, including '
              'warmup. Apply positions only to subsequent returns. Probabilities depend on '
              'model assumptions and are not calibrated odds of trading profit.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-10',
            source_type='preprint',source_title='Bayesian Online Changepoint Detection',
            source_url='https://arxiv.org/abs/0710.3742',author='Ryan Prescott Adams and David J.C. MacKay',
            publication_date='2007-10-19',date_accessed='2026-11-10',
            original_vs_adapted='Original finite-window single-break ETF rule, not a replication of online run-length recursion',
            source_category='Adapted statistical hypothesis',
            source_summary='The paper models uncertainty about regime changes and the length of the current run.',
            source_access='arXiv abstract accessed, full paper not read',
            source_status='Methodological inspiration, no source claim of ETF profitability.',
            hypothesis='A newly established positive mean-return regime may persist long enough to cover costs.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory with same fixed scale',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Single persistent upward mean shift with approximately stable noise',
            expected_failure_conditions='Fat tails, varying volatility, multiple changes, short regimes, misspecified fixed scale and costs',
            parameters={'fast':{'value':fast,'meaning':'Minimum segment length and zero-mean prior precision in observation units'},
                        'slow':{'value':slow,'meaning':'Total trailing log-return intervals'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'ou_recovery':
        fast,slow=row['fast'],row['slow']
        rule=(f'Fit log-price AR(1) with intercept to the {slow} completed closes BEFORE '
              'the decision close. Require coefficient strictly between zero and one, '
              f'estimated half-life between 1 and {fast} bars, current log price more than '
              'one fitted stationary standard deviation below equilibrium, and forecast '
              'next-bar log gain above 0.0016. Enter or retain long only if all conditions '
              'hold; otherwise exit to cash. Degenerate fits and warmup stay cash. '
              'Signals earn only subsequent returns. This is not a stationarity test.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-09',
            source_type='preprint',source_title='Optimal Multiple Trading Times Under the Exponential OU Model with Transaction Costs',
            source_url='https://arxiv.org/abs/1504.04682',author='Tim Leung, Xin Li and Zheng Wang',
            publication_date='2015-04-18',date_accessed='2026-11-09',
            original_vs_adapted='Original rolling AR(1) ETF heuristic inspired by exponential OU modeling; not optimal stopping replication',
            source_category='Adapted model hypothesis',
            source_summary='The authors study trading thresholds under assumed exponential mean-reverting price dynamics with transaction costs.',
            source_access='arXiv abstract accessed; full paper not read',
            source_status='The source does not validate this ETF rule or its fitted parameters.',
            hypothesis='Locally stable equilibrium and sufficiently fast recovery may identify temporary price dislocations.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Consistently adjusted positive closes in chronological order',
            expected_favorable_conditions='Stable bounded price ranges with repeatable equilibrium recovery',
            expected_failure_conditions='Nonstationary ETF trends, biased AR estimates, shifting equilibrium, jumps and turnover costs',
            parameters={'fast':{'value':fast,'meaning':'Maximum estimated recovery half-life in bars'},
                        'slow':{'value':slow,'meaning':'Prior closes used for AR(1) estimation, excluding decision close'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'max_cooling':
        fast,slow=row['fast'],row['slow']
        rule=(f'At each completed close compute the last {slow} simple returns from {slow+1} closes. '
              f'Compare the maximum of the latest {fast} returns with the median of all '
              f'overlapping {fast}-return window maxima in the preceding {slow-fast} returns. '
              'Enter or remain long only when the recent maximum is strictly positive and '
              'strictly below that historical median. Otherwise exit to cash, including ties '
              'and insufficient history. Apply positions to subsequent returns only.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-08',
            source_type='preprint',source_title='Maxing Out: Stocks as Lotteries and the Cross-Section of Expected Returns',
            source_url='https://www.nber.org/papers/w14804',
            author='Turan G. Bali, Nusret Cakici and Robert F. Whitelaw',
            publication_date='2009-03',date_accessed='2026-11-08',
            original_vs_adapted='Original ETF time-series rule inspired by stock cross-sectional MAX evidence',
            source_category='Adapted research hypothesis',
            source_summary='The working-paper abstract reports lower subsequent returns for stocks with larger prior-month maximum daily returns.',
            source_access='Verified NBER abstract through search retrieval; full paper not read',
            source_status='ETF timing adaptation is unproven and is not the published stock portfolio.',
            hypothesis='Avoiding relatively elevated positive jumps may reduce exposure to transient exuberance.',
            mechanism=rule,entry_exit=rule,timeframe='Completed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered consistently adjusted positive closes',
            expected_favorable_conditions='Transient positive-jump demand followed by normalization',
            expected_failure_conditions='Broad ETFs lack lottery demand; volatility contraction proxy, crashes without positive jumps, missed rebounds and costs',
            parameters={'fast':{'value':fast,'meaning':'Recent maximum-return window and reference subwindow length'},
                        'slow':{'value':slow,'meaning':'Total return intervals, including recent and preceding reference segment'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'harmonic_phase':
        fast,slow=row['fast'],row['slow']
        rule=(f'Using the last {slow} completed log closes, fit an intercept, linear trend '
              f'and sine/cosine pair with fixed period {fast} bars. Enter or stay long only '
              'when adding the cycle reduces trend-only squared error by at least 35% '
              'and the fitted next-bar log-price increase exceeds 0.0016. Exit to cash '
              'otherwise. Flat or purely linear log-price windows and insufficient history '
              'stay cash. Apply signals only to subsequent returns. The forecast compares '
              'two fitted prices, not a guaranteed change from the actual last close.')
        return dict(identity=row['key'],family_id=family,variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-07',
            source_type='original hypothesis',
            source_title='MiDAS fixed harmonic phase, motivated by NIST sinusoidal modeling',
            source_url='https://www.itl.nist.gov/div898/handbook/eda/section3/spectrum.htm',
            author='MiDAS research; statistical method documented by NIST/SEMATECH',
            publication_date=None,date_accessed='2026-11-07',
            original_vs_adapted='Original ETF rule adapting standard harmonic regression',
            source_category='Original research hypothesis',
            source_url_scope='Statistical method, not evidence of profitable ETF cycles',
            source_summary='NIST describes cyclic structure and removal of trend before frequency analysis.',
            source_status='Unproven trading adaptation. Fixed frequency, no spectral peak selection.',
            hypothesis='Repeating liquidity demand may create locally persistent phases; price data alone cannot identify its cause.',
            mechanism=rule,entry_exit=rule,timeframe='Closed bars; daily hypothesis, hourly exploratory',
            markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Ordered adjusted closes; regular trading-bar index',
            expected_favorable_conditions='Stable approximately periodic fluctuations with persistent phase and amplitude',
            expected_failure_conditions='Cycle drift, jumps, noise fitting, missing sessions, trends and execution costs',
            parameters={'fast':{'value':fast,'meaning':'Fixed cycle period in completed bars'},
                        'slow':{'value':slow,'meaning':'Trailing closes used for local regression'}},
            verified=True,external_attribution_verified=True,expectations_are_hypotheses=True,
            parent=lineage.get('parent') if lineage else None,lineage=lineage)
    if family == 'extrema_recency':
        fast, slow = row['fast'], row['slow']
        rule = (
            f'Within the last {slow + 1} completed closes, find the most recent maximum '
            f'and minimum, including today. Enter or remain long when the maximum is '
            f'no more than {fast} bars old and the minimum is at least {slow}/2 bars '
            'older than the maximum. Otherwise exit to cash. Tied extremes use their '
            'most recent occurrence. Flat windows and insufficient history stay cash. '
            'Apply the decision only to subsequent returns; next-close execution delay '
            'must be tested separately from idealized close-to-close accounting.')
        return dict(
            identity=row['key'], family_id=family, variant_id=f'{family}:{fast}:{slow}',
            created_on=lineage['created_on'] if lineage else '2026-11-06',
            source_type='original hypothesis',
            source_title='MiDAS closing-extrema recency gap, adapted from Chande Aroon',
            source_url='https://store.traders.com/-v13-c09-thetime-pdf.html',
            source_url_scope='Verified publisher excerpt for the motivating indicator, not this trading rule',
            source_category='Original ETF rule adapted from a published technical indicator',
            author='MiDAS research; motivating indicator by Tushar S. Chande',
            publication_date=None, date_accessed='2026-11-06',
            original_vs_adapted='Adapted timing concept; original close-only entry/exit thresholds',
            source_summary='Chande describes measuring elapsed time since recent highs and lows.',
            source_access='Publisher excerpt accessed; paid full article not accessed',
            hypothesis='Fresh highs accompanied by older lows may identify persistent upward price discovery.',
            mechanism=rule, entry_exit=rule, verified=True, external_attribution_verified=True,
            source_status='Unproven ETF adaptation. No profitability claim from the cited article.',
            timeframe='Completed bars. Daily ETF hypothesis; hourly use is exploratory and separately scored.',
            markets='SPY, QQQ, IWM, TLT, GLD',
            data_requirements='Ordered completed positive closes, consistent corporate-action adjustment',
            expected_favorable_conditions='Persistent rising markets that renew highs without renewed lows',
            expected_failure_conditions='Choppy reversals, stale extrema falling out of the window, gaps and costs',
            parameters={'fast':{'value':fast,'meaning':'Maximum age of the most recent highest close'},
                        'slow':{'value':slow,'meaning':'Intervals in the inclusive slow+1-close extrema window'}},
            expectations_are_hypotheses=True, parent=lineage.get('parent') if lineage else None,
            lineage=lineage)
    if family == 'ordinal_lift':
        fast,slow=row['fast'],row['slow']
        rule=(f'Rank the last three completed close-to-close returns. In the preceding {slow} '
              f'labeled patterns, require at least {fast} with the same strict ordering. '
              'Enter long only if (matched up bars + 1)/(matches + 2) exceeds both 55% and '
              'the up-bar fraction of the whole window plus 10 percentage points. Exit to '
              'cash whenever any condition fails, including a tied current pattern or warmup.')
        return dict(identity=row['key'],variant_id=f'{family}:{fast}:{slow}',family_id=family,
                    created_on=lineage['created_on'] if lineage else '2026-11-05',
                    source_type='peer-reviewed paper',source_category='adapted ordinal encoding',
                    source_title='Permutation Entropy: A Natural Complexity Measure for Time Series',
                    source_url='https://doi.org/10.1103/PhysRevLett.88.174102',
                    author='Christoph Bandt and Bernd Pompe',publication_date='2002-04-11',
                    date_accessed='2026-11-05',verified=True,external_attribution_verified=True,
                    source_status='Adapted rank encoding. The ETF trading rule is original to MiDAS.',
                    source_summary='The paper encodes time-series structure by ordering neighboring values.',
                    hypothesis='The ordering of recent returns predicts up-bar frequency beyond market drift.',
                    mechanism=rule,entry_exit=rule,timeframe='Closed bars; daily ETF research, hourly unvalidated',
                    markets='SPY, QQQ, IWM, TLT, GLD',data_requirements='Chronological positive ETF closes',
                    expected_favorable_conditions='Repeating short-term return patterns with stable payoffs',
                    expected_failure_conditions='Unstable patterns, large rare losses, or turnover costs',
                    parent=lineage.get('parent') if lineage else None,lineage=lineage,
                    parameters={'fast':{'value':fast,'meaning':'Minimum matching historical patterns'},
                                'slow':{'value':slow,'meaning':'Number of completed next-bar outcomes'}},
                    expectations_are_hypotheses=True)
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
