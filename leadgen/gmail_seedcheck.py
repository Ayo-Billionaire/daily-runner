"""Inbox placement check (3 Dec 2026, Ayo "go on 5"). Runs in the evening summary job, after the day's sends.

For every placement test email (Send queue Kind 'seed', status sent, last 4 days) with no result yet, it logs into that
test inbox over IMAP and looks for the subject in the inbox and in the spam folder. It writes one row per test to the
"Seed results" tab. A test found in spam writes "pause: seed spam <date>" into Sender control column B for that account,
so the planner stops it the next day (Ayo clears the cell to resume). Missing after 2 days is reported, never paused.

Logins come from the secret SEED_IMAP (JSON list of {"addr","host","user","pass"}; Yahoo and Zoho need an app password).
A test inbox with no login is left for a manual check: type inbox or spam in its Result cell.
PUBLIC REPO: prints counts only.
"""
import datetime as dt, email.header, imaplib, json, os, site, sys

sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheetstore as S, sheet
from gmail_plan import control, ensure_tab, CONTROL, QUEUE

TAB = 'Seed results'
HEAD = ['Queue id', 'Account', 'Seed', 'Sent at (UTC)', 'Result', 'Folder', 'Checked at (UTC)', 'Note']
SPAM_NAMES = ('spam', 'junk', 'bulk')


def log(*a):
    print('PUBLIC:', *a, flush=True)


def logins():
    try:
        return {x['addr'].lower(): x for x in json.loads(os.environ.get('SEED_IMAP') or '[]')}
    except ValueError:
        log('SEED_IMAP is not valid JSON')
        return {}


def folders(M):
    out = []
    for raw in M.list()[1] or []:
        line = raw.decode(errors='ignore')
        name = line.split(' "/" ')[-1].split(' "." ')[-1].strip().strip('"')
        low = line.lower()
        if name.upper() == 'INBOX' or any(n in low for n in SPAM_NAMES):
            out.append(name)
    return out


def find(M, subject, sender):
    words = subject.replace('"', '')[:60]
    for f in folders(M):
        if M.select('"' + f + '"', readonly=True)[0] != 'OK':
            continue
        typ, ids = M.search(None, 'FROM', '"' + sender + '"', 'SUBJECT', '"' + words + '"')
        if typ == 'OK' and ids and ids[0].split():
            return ('spam' if any(n in f.lower() for n in SPAM_NAMES) else 'inbox'), f
    return None, ''


def main():
    accts, paused, seeds = control()
    ensure_tab(TAB, HEAD)
    done = {f.get('Queue id') for _r, f in S.rows(TAB) if (f.get('Result') or '') in ('inbox', 'spam')}
    pending = {f.get('Queue id'): r for r, f in S.rows(TAB) if (f.get('Result') or '') not in ('inbox', 'spam')}
    now = dt.datetime.utcnow()
    since = (now - dt.timedelta(days=4)).strftime('%Y-%m-%d')
    tests = [f for _r, f in S.rows(QUEUE) if f.get('Kind') == 'seed' and f.get('Status') == 'sent'
             and (f.get('Sent at (UTC)') or '') >= since and f.get('Id') not in done]
    L, conns, stats = logins(), {}, {'inbox': 0, 'spam': 0, 'missing': 0, 'no login': 0}
    new_rows, spam_accts = [], []
    for t in tests:
        seed, acct = t['To'].lower(), t['From'].lower()
        res, folder, note = None, '', ''
        if seed not in L:
            res, note = 'check by hand', 'no IMAP login for this test inbox'
            stats['no login'] += 1
        else:
            try:
                if seed not in conns:
                    c = L[seed]
                    conns[seed] = imaplib.IMAP4_SSL(c['host'], 993)
                    conns[seed].login(c['user'], c['pass'])
                res, folder = find(conns[seed], t.get('Subject', ''), acct)
            except Exception as e:
                res, note = 'check by hand', 'login failed: ' + type(e).__name__
            if res is None:
                sent = dt.datetime.fromisoformat(t['Sent at (UTC)'].replace('Z', ''))
                res = 'missing' if now - sent > dt.timedelta(days=2) else 'not arrived yet'
            if res in stats:
                stats[res] += 1
        if res == 'spam':
            spam_accts.append(acct)
        row = [t['Id'], acct, seed, t['Sent at (UTC)'], res, folder, now.strftime('%Y-%m-%dT%H:%MZ'), note]
        if t['Id'] in pending:
            sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(TAB, 'A' + pending[t['Id']].split('|')[1]) +
                        '?valueInputOption=RAW', {'values': [row]})
        else:
            new_rows.append(row)
    for c in conns.values():
        try:
            c.logout()
        except Exception:
            pass
    if new_rows:
        sheet._call('POST', sheet.API + S.SID + '/values/' + sheet._rng(TAB, 'A1') + ':append?valueInputOption=RAW',
                    {'values': new_rows})
    # every spam result not acted on yet pauses its account, typed by hand or found over IMAP
    DRY = '--dry' in sys.argv
    queue, to_pause, mark = S.rows(QUEUE), set(), []
    for r, f in S.rows(TAB):
        if (f.get('Result') or '').strip().lower() == 'spam' and 'pause applied' not in (f.get('Note') or ''):
            to_pause.add((f.get('Account') or '').lower()); mark.append((r, f.get('Note') or ''))
    pulled = 0
    for acct in to_pause:
        if acct not in accts:
            continue
        rows = [qr for qr, f in queue if (f.get('From') or '').lower() == acct and f.get('Status') == 'queued']
        pulled += len(rows)
        if DRY:
            continue
        if acct not in paused:
            # pull back what this account still has queued: follow ups wait for the resume, first emails go back to the pool
            for qr in rows:
                sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(QUEUE, 'I' + qr.split('|')[1]) +
                            '?valueInputOption=RAW', {'values': [['missed']]})
            sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(CONTROL, 'B' + str(5 + accts.index(acct))) +
                        '?valueInputOption=RAW', {'values': [['pause: seed spam ' + now.strftime('%Y-%m-%d')]]})
    if not DRY:
        for r, note in mark:
            sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(TAB, 'H' + r.split('|')[1]) +
                        '?valueInputOption=RAW', {'values': [[(note + ' | pause applied').strip(' |')]]})
    spam_accts = list(to_pause)
    log(f"{'DRY: would pause' if DRY else 'paused'} {len(to_pause)} account(s), queued emails pulled back {pulled}")
    log(f"placement tests checked {len(tests)} | inbox {stats['inbox']} | spam {stats['spam']} | missing {stats['missing']}"
        f" | no login {stats['no login']} | accounts paused now {len(set(spam_accts))}")
    return stats, len(set(spam_accts))


if __name__ == '__main__':
    main()
