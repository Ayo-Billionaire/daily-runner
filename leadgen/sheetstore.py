"""Read and write lead rows in the Coach Leads sheet the way the scripts used to with Airtable (3 Dec 2026: Airtable base
is full, Ayo "go" to move everything to the sheet).

A row id is "<tab>|<row number>". Rows are only ever appended at the bottom (finder) and never deleted by code, so a row
number read in a run stays right for that run. Writers re-check the row's Website/Email before writing (`patch`) so a
hand edit that moved rows cannot make one lead's research land on another lead.
"""
import os, re, site, sys

sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheet

SID = os.environ.get('LEAD_SHEET_ID', '1yfEid4GSL6QuSMENqyLqhn1Vy1Pga6OA_xorsNla31Q')
LEAD_TABS = ('Email and Socials', 'Email Only', 'Socials Only (no email)')
_meta = {}


def col_letter(i):
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _tabs():
    if not _meta:
        for s in sheet._call('GET', sheet.API + SID + '?fields=sheets(properties(sheetId,title,gridProperties))')['sheets']:
            p = s['properties']
            _meta[p['title']] = p
    return _meta


def header(tab):
    v = sheet._call('GET', sheet.API + SID + '/values/' + sheet._rng(tab, '1:1')).get('values', [[]])
    return v[0] if v else []


def rows(tab):
    """[(row id, {column: value})] for every data row."""
    v = sheet._call('GET', sheet.API + SID + '/values/' + sheet._rng(tab, 'A1:ZZ')).get('values', [])
    if not v:
        return []
    h = v[0]
    out = []
    for n, r in enumerate(v[1:], start=2):
        out.append((f'{tab}|{n}', {h[i]: (r[i] if i < len(r) else '') for i in range(len(h))}))
    return out


def ensure_columns(tab, names):
    """Add any missing columns at the right end of the header. Returns the header after."""
    h = header(tab)
    miss = [c for c in names if c not in h]
    if miss:
        p = _tabs()[tab]
        need = len(h) + len(miss)
        if p['gridProperties'].get('columnCount', 26) < need:
            sheet._call('POST', sheet.API + SID + ':batchUpdate', {'requests': [{'updateSheetProperties': {
                'properties': {'sheetId': p['sheetId'], 'gridProperties': {'columnCount': need + 5}},
                'fields': 'gridProperties.columnCount'}}]})
            p['gridProperties']['columnCount'] = need + 5
        sheet._call('PUT', sheet.API + SID + '/values/' + sheet._rng(tab, col_letter(len(h)) + '1') + '?valueInputOption=RAW',
                    {'values': [miss]})
        h = h + miss
    return h


def _norm(s):
    return re.sub(r'^https?://(www\.)?', '', (s or '').lower()).strip('/ ')


def patch(updates, guard=True):
    """updates: [(row id, {column: value}, identity dict or None)]. Writes only the given cells. Returns the ids written.
    With guard, the row's Website and Email are re-read and must match the identity read earlier, else that row is skipped."""
    by_tab = {}
    for rid, fields, ident in updates:
        tab, n = rid.rsplit('|', 1)
        by_tab.setdefault(tab, []).append((int(n), fields, ident or {}, rid))
    done = set()
    for tab, ups in by_tab.items():
        h = ensure_columns(tab, sorted({c for _n, f, _i, _r in ups for c in f}))
        now = dict((int(r.split('|')[1]), f) for r, f in rows(tab)) if guard else {}
        data = []
        for n, fields, ident, rid in ups:
            if guard and ident:
                cur = now.get(n, {})
                if _norm(cur.get('Website')) != _norm(ident.get('Website')) or (cur.get('Email') or '').lower() != (ident.get('Email') or '').lower():
                    print('PUBLIC: row moved since it was read, not written')
                    continue
            for c, val in fields.items():
                data.append({'range': f"'{tab}'!{col_letter(h.index(c))}{n}", 'values': [[str(val if val is not None else '')[:45000]]]})
            done.add(rid)
        for k in range(0, len(data), 500):
            sheet._call('POST', sheet.API + SID + '/values:batchUpdate', {'valueInputOption': 'RAW', 'data': data[k:k + 500]})
    return done
