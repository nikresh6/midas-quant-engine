"""A short, factual activity log. Entries are only written for recorded changes."""
KEY = 'v5:feed'
LIMIT = 120


def publish(store, session, now, rows):
    if not rows:
        return
    current = store.get_state(KEY) or {'items': []}
    fresh = [{'session': session, 'at': now.isoformat(), **r} for r in rows]
    known = {(i['session'], i['kind'], i['title']) for i in current['items']}
    fresh = [r for r in fresh if (r['session'], r['kind'], r['title']) not in known]
    if fresh:
        store.set_state(KEY, {'items': (fresh+current['items'])[:LIMIT], 'updated_at': now.isoformat()})
