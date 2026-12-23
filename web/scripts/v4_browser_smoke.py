"""Synthetic local browser smoke; real proxy and API, no production credentials or orders."""
import os
from playwright.sync_api import sync_playwright
BASE=os.environ.get('MIDAS_SMOKE_BASE','http://127.0.0.1:3000')
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('MIDAS_CHROMIUM') or None)
    anonymous=p.request.new_context()
    assert anonymous.get(BASE+'/api/overview').status==401
    assert anonymous.get(BASE+'/api/research/audit?kind=ensemble&key=SPY').status==401
    anonymous.dispose()
    for width,height in ((1440,1000),(390,844)):
        context=browser.new_context(viewport={'width':width,'height':height},http_credentials={'username':'fixture','password':os.environ.get('MIDAS_DASHBOARD_PASSWORD','v4-local-smoke')})
        result=context.request.get(BASE+'/api/overview')
        assert result.ok, result.text()
        data=result.json()
        assert data['paper_execution_enabled'] is False
        assert data['experimental_funds']['presentation_version']=='fund-overview-v4'
        assert len(result.body())<5_000_000
        assert result.headers.get('cache-control')=='no-store'
        assert context.request.get(BASE+'/api/research/audit?kind=forward&key=quant&session=2026-02-31').status==400
        assert context.request.get(BASE+'/api/research/audit?kind=ensemble&key=SPY').status==404
        page=context.new_page();errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/classic',wait_until='domcontentloaded')
        page.locator('.connection-dot.positive').wait_for(timeout=30000)
        page.get_by_role('navigation',name='Workspace').get_by_role('button',name='Paper funds').click()
        page.get_by_role('heading',name='Research capital').wait_for()
        for family in ('Alternative data','ETF research'):
            page.get_by_role('button',name=family,exact=False).first.click()
            nav=page.get_by_role('navigation',name='Fund views')
            for tab in ('Overview','Signals','Research','Learning','Sources'):
                nav.get_by_role('button',name=tab,exact=True).click()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),f'{width} {family} {tab}: overflow'
                if tab=='Signals' and family=='Alternative data':
                    page.get_by_label('Search signals').fill('RTX')
                    page.locator('.v4-event-link').filter(has_text='Synthetic fixture only').click()
                    page.get_by_role('region',name='Signal evidence').wait_for()
                    page.get_by_role('button',name='Close',exact=True).click()
                if tab=='Research':
                    page.get_by_role('button',name='Load recorded audit').last.click()
                    page.get_by_text('Recorded signals',exact=True).wait_for()
            nav.get_by_role('button',name='Overview',exact=True).click()
            page.get_by_label('Portfolio',exact=True).select_option('alternative-risk-v1' if family=='Alternative data' else 'etf-ensemble-risk-v1')
            page.get_by_role('heading',name='Risk-managed alternative' if family=='Alternative data' else 'Risk-managed ensemble',exact=True).wait_for()
        assert not errors,errors
        context.close()
    browser.close()
print('Synthetic browser smoke passed: desktop/mobile, all fund views, authenticated audit, no execution.')
