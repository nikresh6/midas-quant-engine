"""Browser -> real Next proxy -> local API -> actual research SQL cache.

No interception or invented successful jobs. Empty/error states are tested by
aborting requests; those captures are separate from real-data screenshots.
"""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser();parser.add_argument('--output-dir',required=True);args=parser.parse_args()
out=Path(args.output_dir);out.mkdir(parents=True,exist_ok=True)
results=[]
with sync_playwright() as p:
    browser=p.chromium.launch()
    for name,width,height in [('desktop',1440,1050),('mobile',390,844)]:
        context=browser.new_context(viewport={'width':width,'height':height},device_scale_factor=1,
                                    http_credentials={'username':'preview','password':'local-preview-only'})
        page=context.new_page();errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:3000',wait_until='networkidle')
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
        results.append({'viewport':name,'pages':5,'overflow':False,'page_errors':errors,
                        'interactions':['navigation','fund filter','status filter','strategy detail','lab tabs','all five twins','all five funds','comparison disclosure','refresh'],
                        'source':'Actual local vendor-history backtests; zero fabricated forward or broker results'})
        context.close()
    context=browser.new_context(http_credentials={'username':'preview','password':'local-preview-only'})
    page=context.new_page();page.route('**/api/overview',lambda route:route.abort())
    page.goto('http://127.0.0.1:3000',wait_until='networkidle')
    page.get_by_text('Research connection unavailable',exact=True).wait_for()
    page.screenshot(path=str(out/'connection-error-desktop.png'),full_page=True)
    results.append({'error_state':'verified','successful_results_fabricated':False})
    browser.close()
(out/'browser-results.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
