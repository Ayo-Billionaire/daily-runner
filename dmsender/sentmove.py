"""Sent table (22 Nov 2026). A lead whose email is in a live Lumina campaign and/or whose DM has been sent moves to the `Sent` table.

A row moves only when EVERY channel it has is done:
  email done = its address sits in an active Lumina campaign list
  DM done    = `Approve DM` is ticked (the 12:35 sync ticks it once every platform of that coach is sent or skipped)
A row with a pending channel stays put. Moving gives a row a new record id, so a DM that is still waiting would lose its place.

Copy first, verify the copies by Original record ID, only then delete the originals. The Sent row keeps the original table
and id, like the Replied tables do.

  python3 dmsender/sentmove.py            DRY: counts only
  python3 dmsender/sentmove.py --yes      moves them
PUBLIC REPO: only counts are printed."""
import json, os, sys, urllib.parse
from common import CFG, _at, airtable_rows, load
import tick

YES = '--yes' in sys.argv
FIELDS = ['Business', 'City', 'Email', 'Website', 'Instagram', 'Facebook', 'LinkedIn', 'Draft subject', 'Draft email', 'Cold DM',
          'Approve DM', 'Scheduled on', 'DM status', 'Do not contact', 'Version', 'DM version']
KEEP = ['Business', 'City', 'Email', 'Website', 'Instagram', 'Facebook', 'LinkedIn', 'Draft subject', 'Draft email', 'Cold DM', 'Version', 'DM version']
LONG = {'Draft email', 'Cold DM'}


def log(*a):
    print('PUBLIC:', *a, flush=True)


def sent_table_id(create=True):
    base = CFG['airtable']['base']
    for t in _at('GET', f'meta/bases/{base}/tables')['tables']:
        if t['name'] == 'Sent':
            return t['id']
    if not create or not YES:
        return None
    fields = [{'name': 'Business', 'type': 'singleLineText'}] + \
             [{'name': n, 'type': 'multilineText' if n in LONG else 'singleLineText'} for n in KEEP[1:]] + \
             [{'name': n, 'type': 'singleLineText'} for n in ('Channel', 'Sent on', 'Campaign', 'Original table', 'Original record ID')]
    t = _at('POST', f'meta/bases/{base}/tables', {'name': 'Sent', 'fields': fields})
    log('created Sent table')
    return t['id']


def campaign_membership():
    """email -> (campaign id first 8, launch date) for every active Lumina campaign, this tick's campaign included."""
    s, camps = tick.lumina('GET', '/api/campaigns')
    camps = camps if isinstance(camps, list) else camps.get('campaigns', [])
    out = {}
    for c in camps:
        if c.get('status') != 'active':
            continue
        for lid in c.get('leadListIds') or []:
            s, d = tick.lumina('GET', f'/api/leads?listId={lid}&limit=1000')
            for r in (d if isinstance(d, list) else d.get('leads') or d.get('items') or []):
                e = (r.get('email') or '').lower()
                if e:
                    out[e] = (c['id'][:8], (c.get('launchedAt') or '')[:10])
    return out


def run():
    a = CFG['airtable']
    rows, calls = airtable_rows(FIELDS)
    member = campaign_membership()
    sent_dm = load('sent.json', {})
    dm_date = {}
    for v in sent_dm.values():
        if v.get('status') == 'sent':
            dm_date[v['rid']] = max(dm_date.get(v['rid'], ''), v.get('date', ''))
    ready = []
    for r in rows:
        f = r['f']
        em = (f.get('Email') or '').strip().lower()
        has_dm = bool((f.get('Cold DM') or '').strip() and (f.get('Instagram') or f.get('Facebook')))
        if not em and not has_dm:
            continue
        if em and em not in member:
            continue
        if has_dm and not f.get('Approve DM') and not f.get('Do not contact'):
            continue
        # 28 Nov: a lead with Instagram or Facebook but no DM yet waits here for the DM writer routine, which reads only the
        # lead tables. It moves once the writer marks it skipped, or the coach is marked Do not contact.
        dm_st = (f.get('DM status') or '').strip()
        if (f.get('Instagram') or f.get('Facebook')) and not has_dm and not (dm_st.startswith(('skipped', 'stopped')) or f.get('Do not contact')):
            continue
        chan = '+'.join(x for x, on in (('email', bool(em)), ('DM', has_dm)) if on)
        camp, launched = member.get(em, ('', ''))
        when = max(launched, dm_date.get(r['id'], '')) or ''
        ready.append({'r': r, 'channel': chan, 'campaign': camp, 'sent_on': when})
    log('rows read', len(rows), '| ready to move to Sent', len(ready), '| Airtable calls', calls)
    if not YES or not ready:
        if not YES:
            log('DRY RUN, nothing changed')
        return
    base = a['base']
    if os.environ.get('LEAD_SHEET_ID'):
        ok = to_sheet(ready)
    else:
        ok = to_airtable(ready, base)
    # 3. delete the originals (frees room in the full Airtable base)
    by = {}
    for p in ok:
        by.setdefault(p['r']['tid'], []).append(p['r']['id'])
    for t, ids in by.items():
        for i in range(0, len(ids), 10):
            _at('DELETE', f'{base}/{t}?' + urllib.parse.urlencode([('records[]', x) for x in ids[i:i + 10]]))
    log('moved to Sent:', len(ok))


# 3 Dec 2026 (Ayo: "we are now using google sheet"): the lead base is over Airtable's 1,000 record cap, so creating Sent rows
# there failed every tick (422 TOO_MANY_RECORDS_IN_BASE). Sent rows now go to a `Sent` tab in the Coach Leads sheet.
SENT_COLS = KEEP + ['Channel', 'Sent on', 'Campaign', 'Original table', 'Original record ID']


def to_sheet(ready):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'leadgen'))
    import sheet
    sid = os.environ['LEAD_SHEET_ID']
    meta = sheet._call('GET', sheet.API + sid + '?fields=sheets(properties(title))')
    if 'Sent' not in {s['properties']['title'] for s in meta.get('sheets', [])}:
        sheet._call('POST', sheet.API + sid + ':batchUpdate', {'requests': [{'addSheet': {'properties': {'title': 'Sent'}}}]})
    head = (sheet._call('GET', sheet.API + sid + '/values/' + sheet._rng('Sent', 'A1:Z1')).get('values') or [[]])[0]
    if not head:
        head = SENT_COLS
        sheet._call('PUT', sheet.API + sid + '/values/' + sheet._rng('Sent', 'A1') + '?valueInputOption=RAW', {'values': [head]})
        log('created Sent tab in the sheet')
    # The tab copied from Airtable on 2 Dec has its own column order (it starts with Airtable record ID + created): write by name.
    missing = [c for c in SENT_COLS if c not in head]
    if missing:
        raise RuntimeError(f'Sent tab lacks columns {missing}; originals NOT touched')
    have = {x.get('Original record ID') for x in sheet.read(sid, 'Sent')}
    vals = []
    for p in ready:
        if p['r']['id'] in have:          # copied by an earlier tick whose delete step failed: do not copy twice
            continue
        f = p['r']['f']
        row = {k: f.get(k, '') for k in KEEP}
        row.update({'Channel': p['channel'], 'Sent on': p['sent_on'], 'Campaign': p['campaign'],
                    'Original table': p['r']['table'], 'Original record ID': p['r']['id']})
        vals.append([str(row.get(c, '') or '')[:45000] for c in head])
    if vals:
        sheet._call('POST', sheet.API + sid + '/values/' + sheet._rng('Sent', 'A1')
                    + ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS', {'values': vals})
    have = {x.get('Original record ID') for x in sheet.read(sid, 'Sent')}
    ok = [p for p in ready if p['r']['id'] in have]
    log('copies verified in the sheet Sent tab:', len(ok), 'of', len(ready))
    if len(ok) != len(ready):
        raise RuntimeError(f'only {len(ok)} of {len(ready)} copies verified; originals NOT deleted')
    return ok


def to_airtable(ready, base):
    tid = sent_table_id()
    # 1. copy
    for i in range(0, len(ready), 10):
        recs = []
        for p in ready[i:i + 10]:
            f = p['r']['f']
            fields = {k: f[k] for k in KEEP if f.get(k)}
            fields.update({'Channel': p['channel'], 'Sent on': p['sent_on'], 'Campaign': p['campaign'],
                           'Original table': p['r']['table'], 'Original record ID': p['r']['id']})
            recs.append({'fields': fields})
        _at('POST', f'{base}/{tid}', body={'records': recs})
    # 2. verify every copy exists
    have, off = set(), None
    while True:
        q = {'pageSize': 100, 'fields[]': ['Original record ID']}
        if off:
            q['offset'] = off
        j = _at('GET', f'{base}/{tid}', query=q)
        have |= {x['fields'].get('Original record ID') for x in j['records']}
        off = j.get('offset')
        if not off:
            break
    ok = [p for p in ready if p['r']['id'] in have]
    log('copies verified in Sent:', len(ok), 'of', len(ready))
    if len(ok) != len(ready):
        raise RuntimeError(f'only {len(ok)} of {len(ready)} copies verified; originals NOT deleted')
    return ok


if __name__ == '__main__':
    run()
