"""Contacted ledger (3 Dec 2026, Ayo "go"): one tab that lists every person we have already reached, so nobody gets a
second first email. The writer and the Gmail sender both refuse any lead found here (see `blocked`).

Sources, read fresh on every run (the tab is rebuilt, never hand edited):
  1. sheet tab Sent (the Lumina campaigns, 184 rows on 3 Dec)
  2. the noqodepro mailboxes' Sent folders on Hostinger (addresses from PRIVATE_CONFIG `mailboxes`)
  3. sheet tab Never Contact (said no, asked to be removed): blocked forever
  4. sheet tabs Replied No / Replied Yes
  5. DMs the DM sender really sent (state sent.json, status sent): channel dm
  6. optional local JSON files of browser sent Gmail emails (--extra file.json ...); also any rows a sender appends
     itself to tab Gmail Sent (Email, Business, Sent on, From)

Rules for `blocked(lead)`: Never Contact = always; an email first contact within COOLDOWN_DAYS = blocked (60, TASKS step 3);
after the cool down the lead may only get a follow up, never a new first email, so the writer still skips them.

Run: python3 contacted.py [--extra a.json b.json]   prints counts only (public repo).
"""
import argparse, datetime as dt, json, os, re, site, sys

sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dmsender'))
import sheet

SID = os.environ.get('LEAD_SHEET_ID', '1yfEid4GSL6QuSMENqyLqhn1Vy1Pga6OA_xorsNla31Q')
TAB = 'Contacted'
HEAD = ['Email', 'Website', 'Business', 'Channel', 'First contacted', 'Last contacted', 'Times', 'Sources', 'Never contact']
COOLDOWN_DAYS = 60
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def site_key(u):
    u = (u or '').lower().strip()
    u = re.sub(r'^https?://', '', u).replace('www.', '')
    return u.split('/')[0].split('?')[0]


def read_all(tab):
    try:
        v = sheet._call('GET', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1:ZZ')).get('values', [])
    except Exception:
        return []
    if not v:
        return []
    h = v[0]
    return [{h[i]: (r[i] if i < len(r) else '') for i in range(len(h))} for r in v[1:]]


def day(s):
    m = re.search(r'\d{4}-\d{2}-\d{2}', s or '')
    return m.group(0) if m else ''


class Ledger:
    def __init__(self):
        self.rows = {}      # key -> row dict; key = email, else site:<domain>

    def add(self, email='', website='', business='', channel='email', when='', source='', never=False):
        emails = [e.lower().strip('.') for e in EMAIL_RE.findall(email or '')] or ['']
        for e in emails:
            biz = re.sub(r'\W+', ' ', (business or '').lower()).strip()
            k = e or ('site:' + site_key(website) if site_key(website) else '') or ('biz:' + biz if biz else '')
            if not k:
                continue
            r = self.rows.setdefault(k, {'Email': e, 'Website': site_key(website), 'Business': business, 'channels': set(),
                                         'dates': [], 'sources': set(), 'never': False})
            r['Website'] = r['Website'] or site_key(website)
            r['Business'] = r['Business'] or business
            r['channels'].add(channel)
            if day(when):
                r['dates'].append(day(when))
            r['sources'].add(source)
            r['never'] = r['never'] or never

    def table(self):
        out = []
        for r in sorted(self.rows.values(), key=lambda r: (r['Email'] or '~' + r['Website'])):
            d = sorted(r['dates'])
            out.append([r['Email'], r['Website'], r['Business'], ', '.join(sorted(r['channels'])), d[0] if d else '',
                        d[-1] if d else '', str(max(len(d), 1)), ', '.join(sorted(r['sources'])), 'YES' if r['never'] else ''])
        return out


def build(extra=()):
    L = Ledger()
    for r in read_all('Sent'):
        L.add(r.get('Email'), r.get('Website'), r.get('Business'), 'email' if r.get('Email') else 'dm',
              r.get('Sent on') or r.get('Airtable created'), 'Sent tab')
    for t in ('Replied No', 'Replied Yes'):
        for r in read_all(t):
            L.add(r.get('Email'), r.get('Website'), r.get('Business'), 'email', r.get('Sent on') or r.get('Airtable created'), t)
    for r in read_all('Never Contact'):
        L.add(' '.join([r.get('Email', ''), r.get('Other emails', '')]), '', r.get('Business') or r.get('Name'), 'never',
              r.get('Date'), 'Never Contact', never=True)
    for r in read_all('Gmail Sent'):
        L.add(r.get('Email'), r.get('Website'), r.get('Business'), 'email', r.get('Sent on'), 'Gmail Sent')
    n_mb = 0
    try:
        import leadgen as LG, mboxlib as MB
        for mb in LG.config().get('mailboxes', []):
            M = MB.connect(mb)
            for addr, hits in MB.sent_to(M, 400).items():
                L.add(addr, '', '', 'email', hits[0][0].isoformat() if hits[0][0] else '', 'noqodepro Sent')
                if len(hits) > 1 and hits[-1][0]:
                    L.add(addr, '', '', 'email', hits[-1][0].isoformat(), 'noqodepro Sent')
            M.logout(); n_mb += 1
    except Exception as e:
        print('PUBLIC: mailboxes not read:', type(e).__name__)
    try:
        import common
        for v in common.load('sent.json', {}).values():
            if v.get('status') == 'sent':
                L.add('', '', v.get('business', ''), 'dm ' + v.get('platform', ''), v.get('date'), 'DM sender')
    except Exception as e:
        print('PUBLIC: DM state not read:', type(e).__name__)
    for f in extra:
        d = json.load(open(f))
        items = d.values() if isinstance(d, dict) else d
        for x in items:
            L.add(x.get('to') or x.get('email'), x.get('website', ''), x.get('business', ''), 'email',
                  x.get('sent_on') or x.get('date') or dt.date.today().isoformat(), 'Gmail (browser)')
    return L, n_mb


def write(L):
    have = {s['properties']['title']: s['properties']['sheetId']
            for s in sheet._call('GET', sheet.API + SID + '?fields=sheets(properties(sheetId,title))')['sheets']}
    rows = L.table()
    if TAB not in have:
        sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'addSheet': {'properties': {
            'title': TAB, 'gridProperties': {'rowCount': len(rows) + 500, 'columnCount': len(HEAD), 'frozenRowCount': 1}}}}]})
    else:
        sheet._call('POST', sheet.API + SID + '/values/' + sheet._rng(TAB, 'A1:Z') + ':clear', {})
        sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'updateSheetProperties': {
            'properties': {'sheetId': have[TAB], 'gridProperties': {'rowCount': len(rows) + 500, 'columnCount': len(HEAD)}},
            'fields': 'gridProperties.rowCount,gridProperties.columnCount'}}]})
    sheet._call('PUT', sheet.API + SID + '/values/' + sheet._rng(TAB, 'A1') + '?valueInputOption=RAW', {'values': [HEAD] + rows})
    back = read_all(TAB)
    return len(rows), len(back)


def index():
    """Read the Contacted tab once: (emails, websites, businesses, never_emails) for fast checks."""
    rows = read_all(TAB)
    em = {r['Email']: r for r in rows if r.get('Email')}
    ws = {r['Website']: r for r in rows if r.get('Website')}
    bz = {re.sub(r'\W+', ' ', r['Business'].lower()).strip(): r for r in rows if r.get('Business')}
    return em, ws, bz


def blocked(lead, idx, today=None):
    """Reason string if this lead must NOT get a first email, else ''."""
    em, ws, bz = idx
    hits = []
    for e in EMAIL_RE.findall(lead.get('Email', '') or ''):
        if e.lower() in em:
            hits.append(em[e.lower()])
    if site_key(lead.get('Website')) in ws:
        hits.append(ws[site_key(lead.get('Website'))])
    b = re.sub(r'\W+', ' ', (lead.get('Business') or '').lower()).strip()
    if b and b in bz:
        hits.append(bz[b])
    for h in hits:
        if h.get('Never contact') == 'YES':
            return 'never contact: ' + (h.get('Sources') or '')
    for h in hits:
        if 'email' in h.get('Channel', '') or 'never' in h.get('Channel', ''):
            return f"already emailed {h.get('Last contacted') or ''} ({h.get('Sources')}): follow ups only, no new first email"
    return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--extra', nargs='*', default=[])
    a = ap.parse_args()
    L, n_mb = build(a.extra)
    n, back = write(L)
    ch = {}
    for r in L.rows.values():
        for c in r['channels']:
            ch[c] = ch.get(c, 0) + 1
    print(f'PUBLIC: Contacted rows {n}, read back {back}, mailboxes read {n_mb}, by channel {json.dumps(ch, sort_keys=True)}, '
          f'never contact {sum(r["never"] for r in L.rows.values())}')
    if back != n:
        sys.exit('read back mismatch')


if __name__ == '__main__':
    main()
