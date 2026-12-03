"""One-off: merge the copied 'From Airtable: <tab>' rows into the matching Coach Leads tab (3 Dec 2026, Ayo: combine them).

Lead tabs: header becomes sheet.COLS (unchanged, first) + every extra Airtable field on the right, so the finder's
append() keeps working. Airtable rows land under the finder rows with Source record ID = Airtable id. Rows whose
Website or Email is already in the tab are skipped. After a read back that finds every Airtable id, the
'From Airtable' copy tab is deleted. Sent / Replied No / Replied Yes copies are renamed (no finder tab exists for them);
the empty Relationship Circle copy is deleted.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet

SID = os.environ.get('LEAD_SHEET_ID', '1yfEid4GSL6QuSMENqyLqhn1Vy1Pga6OA_xorsNla31Q')
SKIP = {'Airtable record ID', 'Airtable created'}


def norm(u):
    return (u or '').lower().strip().replace('https://', '').replace('http://', '').replace('www.', '').strip('/')


def tabs():
    return {s['properties']['title']: s['properties']['sheetId']
            for s in sheet._call('GET', sheet.API + SID + '?fields=sheets(properties(sheetId,title))')['sheets']}


def main():
    have = tabs()
    for tab in sheet.TABS:
        src = 'From Airtable: ' + tab
        if src not in have:
            print(tab, 'no copy tab, skipped'); continue
        at = sheet.read(SID, src)
        head = sheet._call('GET', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1:ZZ1')).get('values', [[]])[0]
        assert head[:len(sheet.COLS)] == sheet.COLS, f'{tab} header changed: {head[:12]}'
        extra = [k for k in (at[0].keys() if at else []) if k not in SKIP and k not in sheet.COLS and k not in head]
        new_head = head + extra
        cur = sheet.read(SID, tab)
        seen_w = {norm(r.get('Website')) for r in cur if r.get('Website')}
        seen_e = {(r.get('Email') or '').lower() for r in cur if r.get('Email')}
        rows, skipped = [], 0
        for r in at:
            if (r.get('Website') and norm(r['Website']) in seen_w) or (r.get('Email') and r['Email'].lower() in seen_e):
                skipped += 1; continue
            m = {c: r.get(c, '') for c in new_head}
            m['Found on'] = (r.get('Airtable created') or '')[:10]
            m['Source record ID'] = r['Airtable record ID']
            rows.append([str(m.get(c, '') or '')[:45000] for c in new_head])
        need = len(cur) + len(rows) + 50
        sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'updateSheetProperties': {
            'properties': {'sheetId': have[tab], 'gridProperties': {'columnCount': len(new_head) + 2, 'rowCount': max(need, 1000)}},
            'fields': 'gridProperties.columnCount,gridProperties.rowCount'}}]})
        sheet._call('PUT', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1') + '?valueInputOption=RAW', {'values': [new_head]})
        for i in range(0, len(rows), 200):
            sheet._call('POST', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1') +
                        ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS', {'values': rows[i:i + 200]})
        back = sheet.read(SID, tab)
        ids = {b.get('Source record ID') for b in back}
        missing = [r['Airtable record ID'] for r in at if r['Airtable record ID'] not in ids]
        print(f'{tab}: finder rows {len(cur)} + Airtable {len(rows)} (skipped as duplicate {skipped}) = {len(back)} | missing {len(missing) - skipped}')
        if len(missing) == skipped:
            sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'deleteSheet': {'sheetId': have[src]}}]})
            print('  copy tab removed')
    have = tabs()
    reqs = []
    for name in ['Sent', 'Replied No', 'Replied Yes']:
        if 'From Airtable: ' + name in have and name not in have:
            reqs.append({'updateSheetProperties': {'properties': {'sheetId': have['From Airtable: ' + name], 'title': name}, 'fields': 'title'}})
    if 'From Airtable: Relationship Circle' in have and not sheet.read(SID, 'From Airtable: Relationship Circle'):
        reqs.append({'deleteSheet': {'sheetId': have['From Airtable: Relationship Circle']}})
    if reqs:
        sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': reqs})
    print('TABS NOW:', {t: len(sheet.read(SID, t)) for t in tabs()})


if __name__ == '__main__':
    main()
