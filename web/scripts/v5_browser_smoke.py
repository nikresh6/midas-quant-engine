"""Real browser check of the v5 site on synthetic local data. No credentials, no orders."""
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('MIDAS_SMOKE_BASE', 'http://127.0.0.1:3000')
AUTH = {'username': 'fixture', 'password': os.environ.get('MIDAS_DASHBOARD_PASSWORD', 'v5-local-demo')}
PAGES = {'Overview': 'Your three funds', 'Alternative Data': 'It reads public records', 'Balanced ETF': 'balances it by risk', 'Adaptive Quant': 'ten ETFs with six trading strategies', 'Research Lab': 'held up at least partly'}
FUNDS = ('Alternative Data', 'Balanced ETF', 'Adaptive Quant')
LESSONS = {'Do two good signs beat one?': 3, 'Why luck looks like skill': 0, 'How a trend strategy works': 0, 'When is a guess worth acting on?': 0}
RECORDS = ('Patterns in company records', 'Every relationship test', 'Yes and no', 'Timing rules on old prices', 'The five-ETF timing desk', 'Market model', 'Every attempt', 'System')

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('MIDAS_CHROMIUM') or None)
    anonymous = p.request.new_context()
    for path in ('/', '/api/v5/overview', '/api/v5/laboratory', '/api/v5/relationships', '/api/v5/market/SPY', '/api/v5/signals', '/api/v5/balance', '/api/v5/quant', '/api/v5/quant/SPY'):
        assert anonymous.get(BASE+path).status == 401, path
    anonymous.dispose()
    # MIDAS_SMOKE_WIDTH=390 checks one size, so both can run side by side.
    sizes = [v for v in ((1440, 900, 'no-preference'), (390, 844, 'reduce')) if os.environ.get('MIDAS_SMOKE_WIDTH', str(v[0])) == str(v[0])]
    assert sizes, 'unknown width'
    for width, height, motion in sizes:
        context = browser.new_context(viewport={'width': width, 'height': height}, http_credentials=AUTH, reduced_motion=motion)
        data = context.request.get(BASE+'/api/v5/overview')
        assert data.ok and data.headers['cache-control'] == 'no-store'
        assert data.json()['fixture']['synthetic'] is True, 'smoke must only run on the synthetic database'
        assert context.request.get(BASE+'/api/v5/jobs').status == 400
        held = data.json()['thesis']['main'][0]
        context.set_default_timeout(12000); page = context.new_page()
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

        for name in PAGES:
            open_page(name); page.wait_for_timeout(400); fits(name)
        # Every fund answers the same five questions, explains itself, and hides the detail until asked.
        for name in FUNDS:
            open_page(name)
            for heading in ('What it owns, and why', 'What it is doing', 'What has it learned?', 'Its safety rules'):
                page.get_by_role('heading', name=heading).wait_for()
            page.get_by_role('button', name='Explain strategy').click(); expect(page.locator('.explain li').first).to_be_visible(); fits(f'{name} explained')
            more = page.get_by_role('button', name='View detailed analysis').first
            more.wait_for(); before = body.inner_text(); more.click()
            page.get_by_role('button', name='Hide detailed analysis').first.wait_for(); assert len(body.inner_text()) > len(before), name; fits(f'{name} in detail')
        # An order is a plan before the open, today's trade after it, and late only when the record is overdue.
        plan = data.json(); orders = plan['funds']['alternative']['pending']; decided = next(iter(orders.values()))['session']
        due = next(r for r in plan['sessions'] if r['date'] > decided)
        clock = context.new_page()
        clock.clock.install()
        for time, title, state in (('08:00', "Planned for today's open", 'Not traded yet'), ('12:45', "Today's trades", 'Price not saved yet'), ('21:00', "Today's trades", 'Record is late')):
            clock.clock.set_fixed_time(datetime.fromisoformat(f"{due['date']}T{time}").replace(tzinfo=ZoneInfo('America/New_York')))
            clock.goto(BASE+'/#/alt'); clock.reload(); line = clock.locator('.order-state').first
            expect(line).to_contain_text(title); expect(line).to_contain_text(state); expect(clock.locator('.values-from').first).to_contain_text('Values are from')
        clock.close()
        # A holding opens its thesis: the short case, the connections, then the timeline.
        open_page('Alternative Data')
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
        # Connected records can be stepped through without a mouse, and nothing claims a cause.
        page.get_by_role('group', name='Companies with more than one kind of record').get_by_role('button').first.click()
        tie = page.locator('.link-detail'); first = tie.inner_text(); step_on = tie.get_by_role('button', name='Next connection')
        if step_on.count():
            step_on.click(); page.wait_for_function('t => document.querySelector(".link-detail").innerText !== t', arg=first)
        expect(body).to_contain_text('Close in time does not mean one caused the other')
        # A source that is down says why, in plain words.
        expect(page.locator('.sources li', has_text='Defence announcements')).to_contain_text('refuses automated readers'); expect(page.locator('.sources li', has_text='Award notices').last).to_contain_text('Working')
        f = data.json()['funds']
        assert f['quant']['strategy']['id'] == 'adaptive-etf-v5' and len(f['quant']['strategies']) == 2 and f['adaptive']['since'] > f['quant']['history'][0]['session']
        # The balanced fund shows each holding's own chart.
        open_page('Balanced ETF')
        for symbol in ('GLD', 'SPY'):
            page.get_by_role('group', name='Holding').get_by_role('button', name=symbol).click(); page.locator('canvas').first.wait_for(); fits(symbol)
        # Every ETF and strategy draws its own chart, which answers the pointer and can be taught line by line.
        open_page('Adaptive Quant'); expect(page.locator('.board li')).to_have_count(10)
        page.locator('.board li button').first.click()
        lenses = page.get_by_role('group', name='Strategy').get_by_role('button')
        for symbol in ('XLE', 'TLT', 'QQQ'):
            page.get_by_role('group', name='ETF').get_by_role('button', name=symbol).click()
            expect(page.get_by_role('heading', name=f'What each strategy sees in {symbol}')).to_be_visible(); page.locator('.desk-chart canvas').wait_for(); fits(symbol)
        assert lenses.count() == 6
        for i in range(6):
            lenses.nth(i).click(); expect(lenses.nth(i)).to_have_attribute('aria-pressed', 'true')
            page.get_by_role('button', name='Explain this strategy').click(); teach = page.locator('.teach'); taught = teach.inner_text()
            teach.get_by_role('button', name='Next').click(); page.wait_for_function('t => document.querySelector(".teach").innerText !== t', arg=taught); fits(f'strategy {i}')
        lenses.nth(0).click(); page.locator('.teach').wait_for(state='hidden'); page.wait_for_timeout(500)  # the page change is animated
        chart, shown = page.locator('.desk-chart canvas'), page.locator('.readout').inner_text(); box = chart.bounding_box()
        chart.hover(position={'x': box['width']*.3, 'y': box['height']*.4})  # waits for the page to stop moving
        page.wait_for_function('d => document.querySelector(".readout").innerText !== d', arg=shown)
        # Similar moments hide the future until asked, and say how little they are worth.
        moments = page.get_by_role('group', name='Similar moments').get_by_role('button'); assert moments.count() >= 3
        moments.nth(1).click(); expect(body).to_contain_text('Guess first')
        page.get_by_role('button', name='Reveal what happened next').click(); expect(page.locator('.moment-after')).to_contain_text('three months later')
        expect(body).to_contain_text('not a forecast'); fits('similar moments')
        # The lab answers in plain words and opens its reasons. Lessons respond to the reader.
        open_page('Research Lab'); tabs = page.get_by_role('navigation', name='Lab sections')
        question = page.locator('.questions button[aria-expanded]').first; question.click(); expect(question).to_have_attribute('aria-expanded', 'true'); fits('a finding')
        tabs.get_by_role('button', name='Lessons').click(); lessons = page.get_by_role('navigation', name='Lessons')
        for name, choices in LESSONS.items():
            lessons.get_by_role('button', name=name).click()
            page.get_by_role('heading', name=name, level=1).wait_for(); fits(name)
            if choices:
                group = page.get_by_role('group', name='What could be true').get_by_role('button')
                seen = set()
                for i in range(choices):
                    group.nth(i).click(); expect(group.nth(i)).to_have_attribute('aria-pressed', 'true'); seen.add(page.locator('.verdict, .lesson').first.inner_text())
                assert len(seen) == choices, 'each choice must explain something different'
        # Every earlier record is still here, and a trade still opens its own.
        for name in RECORDS:
            tabs.get_by_role('button', name='All records').click()
            page.locator('.record-list button', has_text=name).first.click()
            page.get_by_role('heading', name=name, level=1).wait_for(); page.wait_for_timeout(300); fits(name)
        tabs.get_by_role('button', name='Experiments').click()
        page.locator('.fills button').last.click()
        drawer = page.get_by_role('dialog', name='Trade detail'); drawer.get_by_role('heading', name='Why').wait_for()
        assert 'Forward simulation' in drawer.inner_text()
        page.keyboard.press('Escape'); drawer.wait_for(state='hidden')
        # Links saved before the redesign, fast clicks, keyboard search, and a theme that survives a reload.
        page.goto(BASE+'/#/markets/GLD'); expect(page.get_by_role('group', name='Holding').get_by_role('button', name='GLD')).to_have_attribute('aria-pressed', 'true')
        page.evaluate('''() => document.querySelectorAll('nav[aria-label="Main"] button').forEach(b => b.click())''')
        expect(body).to_contain_text(PAGES['Research Lab'])
        page.keyboard.press('Control+k'); page.keyboard.type('Gold'); page.keyboard.press('Enter')
        expect(page.get_by_role('heading', level=1)).to_contain_text('Gold')
        page.get_by_role('button', name='Switch to light theme').click()
        page.wait_for_function('document.documentElement.dataset.theme === "light"'); page.reload()
        page.get_by_role('button', name='Switch to dark theme').wait_for()
        assert not errors, errors
        context.close()
    browser.close()
print('v5 browser smoke passed: desktop and mobile, three funds, a thesis, connections, ten ETFs, similar moments, findings, lessons, records, search, themes.')
