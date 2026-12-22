"""Real browser check of the v5 terminal on synthetic local data. No credentials, no orders."""
import os
from playwright.sync_api import sync_playwright

BASE = os.environ.get('MIDAS_SMOKE_BASE', 'http://127.0.0.1:3000')
AUTH = {'username': 'fixture', 'password': os.environ.get('MIDAS_DASHBOARD_PASSWORD', 'v5-local-demo')}
PAGES = {'Today': None, 'Funds': 'Funds', 'Markets': 'SPY', 'Ideas': 'Ideas', 'Evidence': 'Evidence', 'System': 'System'}

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('MIDAS_CHROMIUM') or None)
    anonymous = p.request.new_context()
    for path in ('/', '/api/v5/overview', '/api/v5/laboratory', '/api/v5/market/SPY'):
        assert anonymous.get(BASE+path).status == 401, path
    anonymous.dispose()
    for width, height in ((1440, 900), (390, 844)):
        context = browser.new_context(viewport={'width': width, 'height': height}, http_credentials=AUTH)
        data = context.request.get(BASE+'/api/v5/overview')
        assert data.ok and data.headers['cache-control'] == 'no-store'
        assert data.json()['fixture']['synthetic'] is True, 'smoke must only run on the synthetic database'
        assert context.request.get(BASE+'/api/v5/jobs').status == 400
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(BASE)
        page.get_by_text('Demonstration data.').wait_for(timeout=30000)
        nav = page.get_by_role('navigation', name='Main')
        def fits(where):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{width} {where}: overflow'
        for level in ('Simple', 'Analyst', 'Math'):
            page.get_by_role('group', name='Depth of explanation').get_by_role('button', name=level).click()
            for name, heading in PAGES.items():
                nav.get_by_role('button', name=name).click()
                if heading:
                    page.get_by_role('heading', name=heading, level=1).wait_for()
                fits(f'{level} {name}')
        # Fund views, then a recorded trade opened from the list.
        nav.get_by_role('button', name='Funds').click()
        for view in ('Company', 'Intraday', 'ETF'):
            page.get_by_role('group', name='Fund', exact=True).get_by_role('button', name=view).click()
            page.wait_for_timeout(350); fits(view)
        page.locator('.fills button').last.click()
        drawer = page.get_by_role('dialog', name='Trade detail')
        drawer.get_by_role('heading', name='Why').wait_for()
        assert 'Forward simulation' in drawer.inner_text()
        page.keyboard.press('Escape'); drawer.wait_for(state='hidden')
        # The chart answers the pointer, and each market loads its own bars.
        nav.get_by_role('button', name='Markets').click()
        for symbol in ('QQQ', 'GLD', 'SPY'):
            page.get_by_role('group', name='Market', exact=True).get_by_role('button', name=symbol).click()
            page.locator(f'.price-host[aria-label^="{symbol} "] canvas').first.wait_for()
        last = page.locator('.readout-date').inner_text()
        page.locator('.price-host').scroll_into_view_if_needed()
        box = page.locator('.price-host').bounding_box()
        page.mouse.move(box['x']+box['width']*.3, box['y']+box['height']*.4)
        page.wait_for_function('d => document.querySelector(".readout-date").textContent !== d', arg=last)
        # Ideas: filter, open, go back in history.
        nav.get_by_role('button', name='Ideas').click()
        page.get_by_role('group', name='Show').get_by_role('button', name='Passed').click()
        page.locator('.ideas-list li button').first.click()
        page.get_by_role('heading', name='Every test it had to pass').wait_for()
        fits('idea'); page.go_back(); page.get_by_role('heading', name='Ideas', level=1).wait_for()
        for tab in ('Learning', 'Attempts', 'Rules'):
            nav.get_by_role('button', name='Evidence').click()
            page.get_by_role('group', name='Evidence view').get_by_role('button', name=tab).click()
            page.wait_for_timeout(350); fits(tab)
        # Clicks faster than the page animation: the last one wins and nothing is reported as an error.
        page.evaluate('''() => document.querySelectorAll('nav[aria-label="Main"] button').forEach(b => b.click())''')
        page.get_by_role('heading', name='System', level=1).wait_for()
        # Search by keyboard, and a theme that survives a reload.
        page.keyboard.press('Control+k'); page.keyboard.type('Gold'); page.keyboard.press('Enter')
        page.get_by_role('heading', name='GLD', level=1).wait_for()
        page.get_by_role('button', name='Switch to light theme').click()
        page.wait_for_function('document.documentElement.dataset.theme === "light"'); page.reload()
        page.get_by_role('button', name='Switch to dark theme').wait_for()
        assert not errors, errors
        context.close()
    browser.close()
print('v5 browser smoke passed: desktop and mobile, three depths, trade detail, charts, ideas, search, themes.')
