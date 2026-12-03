"""One-off: copy every table of the Cold Outreach Airtable base into the Coach Leads sheet (3 Dec 2026, Ayo "go").

Each Airtable table becomes its own tab "From Airtable: <table>" holding EVERY field plus the Airtable record id, so
nothing is lost. Airtable is only read, never changed. Re-running skips a tab that already holds the same row count.

Run: AIRTABLE_TOKEN=... AIRTABLE_BASE=... GOOGLE_SA_KEY_FILE=~/.secrets/lead-scraper-sheets.json python3 airtable_copy.py
"""
import json, os, sys, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet

BASE = os.environ['AIRTABLE_BASE']  # kept out of the public repo
SID = os.environ.get('LEAD_SHEET_ID', '1yfEid4GSL6QuSMENqyLqhn1Vy1Pga6OA_xorsNla31Q')
H = {'Authorization': 'Bearer ' + os.environ['AIRTABLE_TOKEN']}


def at(path):
    return json.load(urllib.request.urlopen(urllib.request.Request('https://api.airtable.com/v0/' + path, headers=H), timeout=60))


def rows_of(tid):
    out, off = [], None
    while True:
        d = at(f'{BASE}/{tid}?pageSize=100' + (f'&offset={off}' if off else ''))
        out += d['records']
        off = d.get('offset')
        if not off:
            return out


def cell(v):
    if v is None:
        return ''
    if isinstance(v, (list, dict)):
        v = json.dumps(v, ensure_ascii=False)
    return str(v)[:45000]


def main():
    meta = at(f'meta/bases/{BASE}/tables')['tables']
    have = {s['properties']['title'] for s in sheet._call('GET', sheet.API + SID + '?fields=sheets(properties(title))')['sheets']}
    report = []
    for tb in meta:
        recs = rows_of(tb['id'])
        tab = f"From Airtable: {tb['name']}"[:99]
        head = ['Airtable record ID', 'Airtable created'] + [f['name'] for f in tb['fields']]
        if tab in have:
            n = len(sheet.read(SID, tab))
            if n == len(recs):
                report.append((tb['name'], len(recs), n, 'already copied'))
                continue
            raise SystemExit(f'{tab} exists with {n} rows but Airtable has {len(recs)}; stop, check by hand')
        sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'addSheet': {'properties': {
            'title': tab, 'gridProperties': {'rowCount': max(len(recs) + 10, 50), 'columnCount': len(head) + 2, 'frozenRowCount': 1}}}}]})
        vals = [head] + [[r['id'], r.get('createdTime', '')] + [cell(r['fields'].get(f['name'])) for f in tb['fields']] for r in recs]
        for i in range(0, len(vals), 200):
            sheet._call('POST', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1') +
                        ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS', {'values': vals[i:i + 200]})
        back = sheet.read(SID, tab)
        ids_ok = {b['Airtable record ID'] for b in back} == {r['id'] for r in recs}
        report.append((tb['name'], len(recs), len(back), 'OK' if ids_ok and len(back) == len(recs) else 'MISMATCH'))
    for name, a, s, st in report:
        print(f'{name}: Airtable {a} | sheet {s} | {st}')
    print('TOTAL Airtable', sum(r[1] for r in report), '| sheet', sum(r[2] for r in report))


if __name__ == '__main__':
    main()
