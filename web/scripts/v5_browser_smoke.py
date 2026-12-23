"""Real browser check of the v5 site on synthetic local data. No credentials, no orders."""
import os
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('MIDAS_SMOKE_BASE', 'http://127.0.0.1:3000')
AUTH = {'username': 'fixture', 'password': os.environ.get('MIDAS_DASHBOARD_PASSWORD', 'v5-local-demo')}
PAGES = {'Home': 'Your two funds', 'Alt data': 'Alt data fund', 'ETFs': 'ETF fund', 'Learn': 'What MiDAS has worked out', 'Lab': 'Experiments'}
LESSONS = {'Do two good signs beat one?': 3, 'Why luck looks like skill': 0, 'How a trend strategy works': 0, 'When is a guess worth acting on?': 0}
LAB = ('Relationships', 'Decisions', 'Rule tests', 'Market model', 'Attempts', 'System', 'Experiments')

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('MIDAS_CHROMIUM') or None)
    anonymous = p.request.new_context()
    for path in ('/', '/api/v5/overview', '/api/v5/laboratory', '/api/v5/relationships', '/api/v5/market/SPY'):
        assert anonymous.get(BASE+path).status == 401, path
    anonymous.dispose()
    for width, height, motion in ((1440, 900, 'no-preference'), (390, 844, 'reduce')):
        context = browser.new_context(viewport={'width': width, 'height': height}, http_credentials=AUTH, reduced_motion=motion)
        data = context.request.get(BASE+'/api/v5/overview')
        assert data.ok and data.headers['cache-control'] == 'no-store'
        assert data.json()['fixture']['synthetic'] is True, 'smoke must only run on the synthetic database'
        assert context.request.get(BASE+'/api/v5/jobs').status == 400
        held = data.json()['thesis']['main'][0]
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(BASE)
        page.get_by_text('Demonstration data.').wait_for(timeout=30000)
        nav = page.get_by_role('navigation', name='Main')
        body = page.locator('.page')

        def fits(where):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{width} {where}: overflow'

        def open_page(name):
            nav.get_by_role('button', name=name, exact=True).click()
            expect(body).to_contain_text(PAGES[name])

        for level in ('Simple', 'Analyst', 'Math'):
            page.get_by_role('group', name='Depth of explanation').get_by_role('button', name=level).click()
            for name in PAGES:
                open_page(name); fits(f'{level} {name}')
        # A holding opens its thesis: the short case, the connections, then the timeline.
        open_page('Alt data')
        page.locator('.holdings button', has_text=held['symbol']).first.click()
        for heading in ('Why it looked worth buying', 'What would prove it wrong', 'How the story unfolded', 'What MiDAS knows, and how sure it is'):
            page.get_by_role('heading', name=heading).wait_for()
        for group in ('Facts', 'Supported', 'Possible', 'Against', 'Unknown'):
            expect(page.locator('.groups')).to_contain_text(group)
        nodes = page.locator('.links button.node')
        if nodes.count() > 1:
            nodes.nth(1).click(); expect(nodes.nth(1)).to_have_attribute('aria-pressed', 'true')
        step = lambda: page.locator('.rail-steps [aria-current="step"]').inner_text()
        last = step(); page.get_by_role('button', name='Back', exact=True).click()
        assert step() != last, 'the timeline must step back'
        fits('thesis'); page.go_back(); expect(body).to_contain_text('What it owns')
        # The feed filters to events with more than one kind of evidence.
        page.get_by_role('group', name='Show').get_by_role('button', name='More than one sign').click()
        rows = page.locator('.feed li'); rows.first.wait_for()
        assert all('Seen with' in t for t in rows.all_inner_texts()), 'every row here must name its other evidence'
        # Each fund says who has run it, what limits it, and how its old rules have done since.
        for name, text in (('Home', 'Did changing strategy help?'), ('Alt data', 'Who has run it'), ('ETFs', 'Same-day trading, earning its place')):
            open_page(name); expect(body).to_contain_text(text)
        assert data.json()['funds']['quant']['strategy']['id'] == 'adaptive-etf-v5' and len(data.json()['funds']['quant']['strategies']) == 2
        # Every market and every strategy draws its own chart, and it answers the pointer and the keyboard.
        open_page('ETFs')
        lenses = page.get_by_role('group', name='Strategy to show').get_by_role('button')
        for symbol in ('QQQ', 'GLD', 'SPY'):
            page.get_by_role('group', name='Market', exact=True).get_by_role('button', name=symbol).click()
            page.locator('.desk-chart canvas').wait_for(); fits(symbol)
        for i in range(lenses.count()):
            lenses.nth(i).click(); expect(lenses.nth(i)).to_have_attribute('aria-pressed', 'true'); fits(f'strategy {i}')
        lenses.nth(1).click()
        chart = page.locator('.desk-chart canvas'); chart.scroll_into_view_if_needed(); box = chart.bounding_box()
        shown = page.locator('.readout').inner_text()
        page.mouse.move(box['x']+box['width']*.3, box['y']+box['height']*.4)
        page.wait_for_function('d => document.querySelector(".readout").innerText !== d', arg=shown)
        # Lessons respond to the reader.
        open_page('Learn'); lessons = page.get_by_role('navigation', name='Lessons')
        for name, choices in LESSONS.items():
            lessons.get_by_role('button', name=name).click()
            page.get_by_role('heading', name=name, level=1).wait_for(); fits(name)
            if choices:
                group = page.get_by_role('group', name='What could be true').get_by_role('button')
                seen = set()
                for i in range(choices):
                    group.nth(i).click(); expect(group.nth(i)).to_have_attribute('aria-pressed', 'true'); seen.add(page.locator('.verdict, .lesson').first.inner_text())
                assert len(seen) == choices, 'each choice must explain something different'
        # The lab keeps every earlier view, and a trade still opens its record.
        open_page('Lab'); tabs = page.get_by_role('navigation', name='Lab sections')
        for name in LAB:
            tabs.get_by_role('button', name=name).click()
            page.get_by_role('heading', name=name, level=1).wait_for(); page.wait_for_timeout(300); fits(name)
        page.locator('.fills button').last.click()
        drawer = page.get_by_role('dialog', name='Trade detail'); drawer.get_by_role('heading', name='Why').wait_for()
        assert 'Forward simulation' in drawer.inner_text()
        page.keyboard.press('Escape'); drawer.wait_for(state='hidden')
        # Links saved before the redesign, fast clicks, keyboard search, and a theme that survives a reload.
        page.goto(BASE+'/#/markets/GLD'); expect(page.get_by_role('heading', level=1)).to_contain_text('Gold')
        page.evaluate('''() => document.querySelectorAll('nav[aria-label="Main"] button').forEach(b => b.click())''')
        page.get_by_role('heading', name='Experiments', level=1).wait_for()
        page.keyboard.press('Control+k'); page.keyboard.type('Gold'); page.keyboard.press('Enter')
        expect(page.get_by_role('heading', level=1)).to_contain_text('Gold')
        page.get_by_role('button', name='Switch to light theme').click()
        page.wait_for_function('document.documentElement.dataset.theme === "light"'); page.reload()
        page.get_by_role('button', name='Switch to dark theme').wait_for()
        assert not errors, errors
        context.close()
    browser.close()
print('v5 browser smoke passed: desktop and mobile, three depths, a thesis, the feed, charts, lessons, lab, search, themes.')
