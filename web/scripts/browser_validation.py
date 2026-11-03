"""Browser -> real Next proxy -> local API -> actual research SQL cache.

No interception or invented successful jobs. Empty/error states are tested by
aborting requests; those captures are separate from real-data screenshots.
"""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser();parser.add_argument('--output-dir',required=True);parser.add_argument('--base-url',default='http://127.0.0.1:3000');args=parser.parse_args()
out=Path(args.output_dir);out.mkdir(parents=True,exist_ok=True)
results=[]
with sync_playwright() as p:
    browser=p.chromium.launch()
    for name,width,height in [('desktop',1440,1050),('mobile',390,844)]:
        context=browser.new_context(viewport={'width':width,'height':height},device_scale_factor=1,
                                    http_credentials={'username':'preview','password':'local-preview-only'})
        payload=context.request.get(args.base_url+'/api/overview').json()
        # Rendering an empty state is insufficient release acceptance. Require
        # the actual persisted research that the five pages promise to display.
        rows=payload.get('strategies') or []
        assert len(rows)>=105 and all(r.get('research_quality') for r in rows)
        assert all(len((payload.get('market_state') or {}).get(s,{}).get('matches',[]))==5
                   for s in ['SPY','QQQ','IWM','TLT','GLD'])
        stress=payload.get('stress_review') or {}
        coverage=stress.get('coverage') or []
        assert len(coverage)>=105
        completed={t['strategy_key']:t for t in stress.get('tasks',[]) if t['status']=='completed'}
        assert all(x['strategy_key'] in completed for x in coverage if x['eligible'])
        assert all(t['result']['simulations']==10000 and t['result']['independent_observations_added']==0
                   for t in completed.values())
        assert payload['paper_execution_enabled'] is False
        page=context.new_page();errors=[];failed_assets=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('response',lambda r:failed_assets.append(r.url) if '/_next/static/' in r.url and r.status>=400 else None)
        page.goto(args.base_url,wait_until='networkidle')
        page.locator('.connection-dot.positive').wait_for()
        for tab in ['Overview','Strategies','Research lab','Market conditions','System']:
            page.get_by_role('navigation',name='Workspace').get_by_role('button',name=tab).click()
            page.get_by_role('heading',name=tab,exact=True).wait_for()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'{name} {tab} overflows'
            page.screenshot(path=str(out/f'{tab.lower().replace(" ","-")}-{name}.png'),full_page=True)
            if tab=='Strategies':
                page.get_by_label('Filter by fund').select_option('SPY')
                assert page.locator('tbody tr').count()>0
                page.locator('.row-link').first.click()
                page.get_by_role('heading',name='Trading rules & rationale').wait_for()
                page.screenshot(path=str(out/f'strategy-detail-{name}.png'),full_page=True)
                page.get_by_role('button',name='Back to leaderboard',exact=False).click()
                page.get_by_label('Filter by strategy status').select_option('Retired')
                page.get_by_text('No strategies match',exact=False).wait_for()
                page.get_by_label('Filter by strategy status').select_option('All statuses')
            if tab=='Research lab':
                for view in ['Experiments','Improvements','Activity']:
                    page.get_by_role('tab',name=view,exact=True).click()
                    assert page.get_by_role('tab',name=view,exact=True).get_attribute('aria-selected')=='true'
                    if view=='Experiments':
                        page.locator('summary').filter(has_text='eligibility details').click()
                        page.get_by_text('training entries:',exact=False).first.wait_for()
                        page.screenshot(path=str(out/f'stress-eligibility-{name}.png'),full_page=True)
            if tab=='Market conditions':
                twins=page.get_by_role('group',name='Choose historical twin').get_by_role('button')
                assert twins.count()==5
                for i in range(5):twins.nth(i).click()
                for fund in ['QQQ','IWM','TLT','GLD','SPY']:
                    page.get_by_label('Historical twin fund').select_option(fund)
                    assert twins.count()==5
                page.locator('summary').filter(has_text='Compare the full fingerprints').click()
                page.screenshot(path=str(out/f'market-comparison-{name}.png'),full_page=True)
        page.get_by_role('button',name='Refresh research data').click()
        page.get_by_role('button',name='Refresh research data').wait_for(state='visible')
        assert not errors,errors
        assert not failed_assets,failed_assets
        results.append({'viewport':name,'pages':5,'overflow':False,'page_errors':errors,
                        'interactions':['navigation','fund filter','status filter','strategy detail','lab tabs','all five twins','all five funds','comparison disclosure','refresh'],
                        'source':'Actual local vendor-history backtests; zero fabricated forward or broker results'})
        context.close()
    context=browser.new_context(http_credentials={'username':'preview','password':'local-preview-only'})
    page=context.new_page();page.route('**/api/overview',lambda route:route.abort())
    page.goto(args.base_url,wait_until='networkidle')
    page.get_by_text('Research connection unavailable',exact=True).wait_for()
    page.screenshot(path=str(out/'connection-error-desktop.png'),full_page=True)
    results.append({'error_state':'verified','successful_results_fabricated':False})
    browser.close()
(out/'browser-results.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
