"""Cold email evening report (3 Dec 2026, Ayo "go on 5"). Weekdays in the summary job, after gmail_seedcheck.py.

Emails Ayo one plain report: per sending account, emails sent today and in the last 7 days, real replies and bounces
in the last 7 days, the reply rate, the latest placement test result and any pause. A falling reply rate or a spam test
is the earliest sign an account is in trouble. PUBLIC REPO: the log prints counts only; names go only in the email.
"""
import datetime as dt, os, site, sys

sys.path.insert(0, site.getusersitepackages())
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, '..', 'dmsender'))
import sheetstore as S
from gmail_plan import control, QUEUE
from common import email   # dmsender/common.py (Resend)


def main():
    accts, paused, seeds = control()
    now = dt.datetime.utcnow()
    today, since = now.strftime('%Y-%m-%d'), (now - dt.timedelta(days=7)).strftime('%Y-%m-%d')
    q = [f for _r, f in S.rows(QUEUE)]
    seed_ids = {f.get('Id') for f in q if f.get('Kind') == 'seed'}
    gsent = [f for _r, f in S.rows('Gmail Sent') if f.get('Kind') != 'seed' and f.get('Queue id') not in seed_ids]
    rep = []
    try:
        rep = [f for _r, f in S.rows('Gmail Replies') if (f.get('Received (UTC)') or '') >= since]
    except Exception:
        pass
    seedres = {}
    try:
        for _r, f in S.rows('Seed results'):
            seedres[(f.get('Account') or '').lower()] = f      # last row wins = newest
    except Exception:
        pass
    lines, tot = [], {'today': 0, 'week': 0, 'replies': 0, 'bounces': 0, 'queued': 0}
    for a in accts:
        mine = [f for f in q if (f.get('From') or '').lower() == a and f.get('Kind') != 'seed']
        st = [f for f in gsent if (f.get('From') or '').lower() == a]     # every send, hand sent ones too
        d = sum(1 for f in st if (f.get('Sent on') or '').startswith(today))
        w = sum(1 for f in st if (f.get('Sent on') or '') >= since)
        qd = sum(1 for f in mine if f.get('Status') == 'queued')
        r = sum(1 for f in rep if (f.get('Account') or '').lower() == a and f.get('Kind') == 'reply')
        b = sum(1 for f in rep if (f.get('Account') or '').lower() == a and f.get('Kind') == 'bounce')
        rate = f'{100 * r / w:.0f}%' if w else 'n/a'
        sr = seedres.get(a)
        seed = f"{sr.get('Result')} ({(sr.get('Sent at (UTC)') or '')[:10]})" if sr else 'no test yet'
        flag = '  PAUSED' if a in paused else ''
        lines.append(f"{a.split('@')[0]:16} today {d} | 7 days {w} | replies {r} ({rate}) | bounces {b} | queued {qd} | test: {seed}{flag}")
        for k, v in (('today', d), ('week', w), ('replies', r), ('bounces', b), ('queued', qd)):
            tot[k] += v
    nofrom = [f for f in gsent if not (f.get('From') or '').strip()]     # logged by hand, sending account not recorded
    if nofrom:
        nd = sum(1 for f in nofrom if (f.get('Sent on') or '').startswith(today))
        nw = sum(1 for f in nofrom if (f.get('Sent on') or '') >= since)
        lines.append(f"{'(account not logged)':16} today {nd} | 7 days {nw}")
        tot['today'] += nd; tot['week'] += nw
    rate = f"{100 * tot['replies'] / tot['week']:.0f}%" if tot['week'] else 'n/a'
    head = [f"Sent today: {tot['today']}", f"Last 7 days: {tot['week']} sent, {tot['replies']} replies ({rate}), {tot['bounces']} bounces",
            f"Still queued: {tot['queued']}", f"Paused accounts: {len(paused)}" + (' (clear column B in Sender control to resume)' if paused else ''),
            f"Test inboxes listed: {len(seeds)}", '']
    warn = [f"SPAM TEST: {a.split('@')[0]} landed in spam and is paused" for a in accts
            if seedres.get(a, {}).get('Result') == 'spam']
    subject = (f"Cold email ALERT: {len(warn)} account(s) in spam" if warn else
               f"Cold email: {tot['today']} sent today, {tot['replies']} replies this week")
    body = '\n'.join(warn + ([''] if warn else []) + head + lines)
    if '--dry' in sys.argv:
        print(subject); print(body)
    else:
        email(subject, body)
    print(f"PUBLIC: report sent today {tot['today']} | week {tot['week']} | replies {tot['replies']} | bounces {tot['bounces']} | paused {len(paused)}")


if __name__ == '__main__':
    main()
