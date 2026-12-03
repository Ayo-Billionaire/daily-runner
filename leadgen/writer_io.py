"""Sheet side of the cloud email writer (3 Dec 2026, Ayo "lets do the writer rebuild"). The writing itself is done by the
scheduled Claude task; this script only reads leads, gates drafts and writes results, so the rules live in code.

  python3 writer_io.py pull  --limit 20 --out leads.json     leads that may get a first email (private file, never commit)
  python3 writer_io.py check drafts.json --out results.json   email_gate + fact_check on every draft, prints PASS/FAIL lines
  python3 writer_io.py push  drafts.json results.json         PASS drafts -> sheet (Approve left empty for Ayo);
                                                              leads listed in drafts.json "needs_look" -> Needs a look tab

pull takes a lead only when: Email set, Enriched on set, Writer status empty, and contacted.blocked() says '' (never
contacted, not on Never Contact). drafts.json = {"drafts": [{row, to, subject, body, angle, source_line, source_link,
book_title?, claims: [...]}], "needs_look": [{row, to, reasons}]}. push re-runs both gates itself; nothing that fails
reaches the sheet. PUBLIC REPO: prints counts and lead numbers only, never names or addresses.
"""
import argparse, datetime as dt, json, os, site, sys

sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheetstore as S, contacted as C, email_gate as G, fact_check as F, sheet

TABS = ('Email and Socials', 'Email Only')
FIELDS = ['Business', 'City', 'Website', 'Email', 'Instagram', 'Facebook', 'LinkedIn', 'Owner first name', 'Site summary',
          'Site ideas', 'Latest IG posts', 'Last IG post date', 'IG post link', 'Latest FB posts', 'Last FB post date',
          'FB post link', 'Latest LinkedIn posts', 'Last LinkedIn post date', 'LinkedIn post link', 'Newest post platform',
          'Newest post date', 'Rewrite note', 'Denied email']
OUT_COLS = ['Draft subject', 'Draft email', 'Angle', 'Source line', 'Source link', 'Claims JSON', 'Fact check',
            'Writer status', 'Approve']
NEEDS = 'Needs a look'
NEEDS_HEAD = ['Row', 'Business', 'Email', 'Reasons', 'Date']


def today():
    return dt.datetime.utcnow().strftime('%Y-%m-%d')


def pull(limit, out):
    idx = C.index()
    leads, seen, skipped = [], 0, 0
    for tab in TABS:
        for rid, f in S.rows(tab):
            if not f.get('Email') or not f.get('Enriched on') or f.get('Writer status'):
                continue
            seen += 1
            if C.blocked(f, idx):
                skipped += 1
                continue
            if len(leads) < limit:
                leads.append({'row': rid, **{k: f.get(k, '') for k in FIELDS}})
    json.dump(leads, open(out, 'w'), indent=1)
    print(f'PUBLIC: waiting {seen} | already contacted, skipped {skipped} | taken {len(leads)} -> {out}')


def gate(drafts):
    res = {}
    batch = G.check_batch(drafts)
    for d in drafts:
        probs = G.check(d)
        probs += [x.split(': ', 1)[1] if ': ' in x else x for x in F.check(d)]
        res[d['row']] = probs
    return res, batch


def check(path, out):
    d = json.load(open(path))
    drafts = d.get('drafts', [])
    res, batch = gate(drafts)
    for i, x in enumerate(drafts, 1):
        print(('PASS ' if not res[x['row']] else 'FAIL ') + f"draft {i} ({x['row']})")
        for m in res[x['row']]:
            print('    ', m)
    for _b, m in batch:
        print('BATCH', m)
    json.dump({'rows': res, 'batch': [m for _b, m in batch]}, open(out, 'w'), indent=1)
    n = sum(not v for v in res.values())
    print(f'\nPUBLIC: {n} of {len(drafts)} PASS, batch problems {len(batch)}')


def push(path, _results):
    d = json.load(open(path))
    drafts = d.get('drafts', [])
    res, batch = gate(drafts)      # never trust an old results file
    if batch:
        print('PUBLIC: batch problems, nothing written:', '; '.join(m for _b, m in batch))
        sys.exit(1)
    rows = {}
    for tab in TABS:
        for rid, f in S.rows(tab):
            rows[rid] = f
    ups, written = [], 0
    for x in drafts:
        if res[x['row']]:
            continue
        f = rows.get(x['row'], {})
        if (f.get('Email') or '').lower() != (x.get('to') or '').lower():
            print('PUBLIC: row and address do not match, skipped one draft')
            continue
        ups.append((x['row'], {'Draft subject': x['subject'], 'Draft email': x['body'], 'Angle': x.get('angle', ''),
                               'Source line': x.get('source_line', ''), 'Source link': x.get('source_link', ''),
                               'Claims JSON': json.dumps(x.get('claims', []), ensure_ascii=False),
                               'Fact check': 'PASS ' + today(), 'Writer status': 'drafted ' + today(), 'Approve': ''},
                    {'Website': f.get('Website'), 'Email': f.get('Email')}))
    done = S.patch(ups)
    written = len(done)
    needs = d.get('needs_look', [])
    if needs:
        have = {s['properties']['title'] for s in sheet._call('GET', sheet.API + S.SID + '?fields=sheets(properties(title))')['sheets']}
        if NEEDS not in have:
            sheet._call('POST', sheet.API + S.SID + ':batchUpdate', {'requests': [{'addSheet': {'properties': {'title': NEEDS}}}]})
            sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(NEEDS, 'A1') + '?valueInputOption=RAW', {'values': [NEEDS_HEAD]})
        vals = [[n['row'], rows.get(n['row'], {}).get('Business', ''), n.get('to', ''), ' | '.join(n.get('reasons', []))[:4000], today()]
                for n in needs]
        sheet._call('POST', sheet.API + S.SID + '/values/' + sheet._rng(NEEDS, 'A1') + ':append?valueInputOption=RAW',
                    {'values': vals})
        S.patch([(n['row'], {'Writer status': 'needs a look ' + today()}, {'Website': rows.get(n['row'], {}).get('Website'),
                                                                           'Email': rows.get(n['row'], {}).get('Email')})
                 for n in needs if n['row'] in rows])
    # read back
    back = {}
    for tab in TABS:
        for rid, f in S.rows(tab):
            back[rid] = f
    ok = sum(1 for rid, fl, _i in ups if back.get(rid, {}).get('Draft email') == fl['Draft email'])
    print(f'PUBLIC: drafts written {written}, read back equal {ok}, failed gates {sum(bool(v) for v in res.values())}, '
          f'needs a look {len(needs)}')
    if ok != written:
        sys.exit('read back mismatch')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['pull', 'check', 'push'])
    ap.add_argument('files', nargs='*')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    if a.cmd == 'pull':
        pull(a.limit, a.out or 'leads.json')
    elif a.cmd == 'check':
        check(a.files[0], a.out or 'results.json')
    else:
        push(a.files[0], a.files[1] if len(a.files) > 1 else '')


if __name__ == '__main__':
    main()
