"""Coach Leads Google Sheet (2 Dec 2026, Ayo: "a standard looking google sheet so we have endless amount").

The Airtable lead base hit the free plan's 1,000 record cap (1,030 rows, every new row refused), so new leads go to a Google
Sheet with one tab per lead type. Airtable stays as history: the finder still reads it so it never adds a lead twice.

Auth: service account lead-scraper-sheets (shared as Editor on the sheet). Key JSON comes from env GOOGLE_SA_KEY (a GitHub
secret) or a key file path in GOOGLE_SA_KEY_FILE. Only the cryptography package is needed (already installed in the runner).
"""
import base64, json, os, time, urllib.parse, urllib.request

COLS = ['Found on', 'Business', 'City', 'Website', 'Email', 'Instagram', 'Facebook', 'LinkedIn', 'Last posted',
        'Claude cross-check', 'Source record ID']
TABS = ['Email and Socials', 'Email Only', 'Socials Only (no email)']
API = 'https://sheets.googleapis.com/v4/spreadsheets/'
_tok = {'v': '', 'exp': 0}


def _key():
    raw = os.environ.get('GOOGLE_SA_KEY', '').strip()
    if not raw and os.environ.get('GOOGLE_SA_KEY_FILE'):
        raw = open(os.path.expanduser(os.environ['GOOGLE_SA_KEY_FILE'])).read()
    if not raw:
        raise RuntimeError('no GOOGLE_SA_KEY')
    if not raw.startswith('{'):            # 3 Dec: cloud environment variables take one line, so the key may come base64 encoded
        import base64
        raw = base64.b64decode(raw).decode()
    return json.loads(raw)


def _token():
    if _tok['v'] and time.time() < _tok['exp'] - 60:
        return _tok['v']
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    k = _key()
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=')
    now = int(time.time())
    head = b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
    claim = b64(json.dumps({'iss': k['client_email'], 'scope': 'https://www.googleapis.com/auth/spreadsheets',
                            'aud': 'https://oauth2.googleapis.com/token', 'iat': now, 'exp': now + 3600}).encode())
    pk = serialization.load_pem_private_key(k['private_key'].encode(), password=None)
    sig = b64(pk.sign(head + b'.' + claim, padding.PKCS1v15(), hashes.SHA256()))
    body = urllib.parse.urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                                   'assertion': (head + b'.' + claim + b'.' + sig).decode()}).encode()
    d = json.loads(urllib.request.urlopen(urllib.request.Request('https://oauth2.googleapis.com/token', data=body), timeout=30).read())
    _tok.update(v=d['access_token'], exp=now + int(d.get('expires_in', 3600)))
    return _tok['v']


def _call(method, url, body=None):
    for n in range(4):
        try:
            req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                         headers={'Authorization': 'Bearer ' + _token(), 'Content-Type': 'application/json'})
            return json.loads(urllib.request.urlopen(req, timeout=60).read() or b'{}')
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and n < 3:
                time.sleep(10 * (n + 1))
                continue
            raise RuntimeError(f'Sheets {method} HTTP {e.code}: {e.read().decode()[:200]}')


def _rng(tab, cells):
    return urllib.parse.quote(f"'{tab}'!{cells}", safe='')


def ensure(sid):
    """Creates the lead tabs with a bold, frozen header row once; leaves existing tabs alone."""
    meta = _call('GET', API + sid + '?fields=sheets(properties(sheetId,title))')
    have = {s['properties']['title']: s['properties']['sheetId'] for s in meta.get('sheets', [])}
    add = [t for t in TABS if t not in have]
    if add:
        r = _call('POST', API + sid + ':batchUpdate', {'requests': [{'addSheet': {'properties': {'title': t}}} for t in add]})
        for rep in r.get('replies', []):
            p = rep['addSheet']['properties']
            have[p['title']] = p['sheetId']
    reqs = []
    for t in TABS:
        head = _call('GET', API + sid + '/values/' + _rng(t, 'A1:Z1')).get('values', [[]])
        if not head or not head[0]:
            _call('PUT', API + sid + '/values/' + _rng(t, 'A1') + '?valueInputOption=RAW', {'values': [COLS]})
            reqs += [{'repeatCell': {'range': {'sheetId': have[t], 'startRowIndex': 0, 'endRowIndex': 1},
                                     'cell': {'userEnteredFormat': {'textFormat': {'bold': True}}}, 'fields': 'userEnteredFormat.textFormat.bold'}},
                     {'updateSheetProperties': {'properties': {'sheetId': have[t], 'gridProperties': {'frozenRowCount': 1}},
                                                'fields': 'gridProperties.frozenRowCount'}}]
    if 'Sheet1' in have and len(have) > 1:          # the empty default tab of a new spreadsheet
        first = _call('GET', API + sid + '/values/' + _rng('Sheet1', 'A1:B2')).get('values')
        if not first:
            reqs.append({'deleteSheet': {'sheetId': have['Sheet1']}})
    if reqs:
        _call('POST', API + sid + ':batchUpdate', {'requests': reqs})


def read(sid, tab):
    """All rows of a tab as dicts keyed by the header row."""
    v = _call('GET', API + sid + '/values/' + _rng(tab, 'A1:Z')).get('values', [])
    if not v:
        return []
    head = v[0]
    return [{head[i]: (row[i] if i < len(row) else '') for i in range(len(head))} for row in v[1:]]


def append(sid, tab, rows):
    """Appends lead dicts as rows (RAW, so text starting with - or = stays text). Returns the count Sheets reports written."""
    if not rows:
        return 0
    vals = [[str(L.get(c, '') or '')[:45000] for c in COLS] for L in rows]
    r = _call('POST', API + sid + '/values/' + _rng(tab, 'A1') + ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS',
              {'values': vals})
    return int(r.get('updates', {}).get('updatedRows', 0))
