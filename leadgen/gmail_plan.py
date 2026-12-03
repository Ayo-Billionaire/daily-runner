"""Gmail send planner (3 Dec 2026, Ayo "start building the gmail sender"). Runs once each weekday before the send window.

Picks every draft that passes both gates (Ayo 3 Dec: "let them go out. no need for approval"; Approve no/hold/deny = skip), gives each one a Scouting Gmail account and a random time
inside today's window, and writes them to the Send queue tab. The Apps Script in each account (gmail/sender.gs) sends
only its own queued rows when their time comes, then writes back. Nothing is sent from here.

Rules (TASKS.md, agreed with Ayo 3 Dec):
  1. No approval tick needed (Ayo 3 Dec). Every draft gets the shape gate AND the live fact check again at plan time,
     every time (a mistake costs a lot); a FAIL marks Fact check FAIL + Writer status needs a look, never queued.
     Approve set to no / hold / deny / x out = Ayo stopped it, skipped.
  2. contacted.blocked() must be '' (never contacted, not Never Contact, no reply), checked again here.
  3. Ramp per account per weekday: week of 30 Nov 1, 7 Dec 2, 14 Dec 3, 21 Dec 5, 28 Dec 8, 4 Jan 12, then 15.
     Every queued row of the day (follow ups too) counts; follow ups were queued first, first emails fill what is left.
     Hold: bounces over 3 percent of the last 7 days' sends keeps last week's number.
  4. Random minute between 15:00 and 19:30 Lagos (UTC+1), at least 25 minutes between two sends of one account,
     Monday to Friday only.
PUBLIC REPO: prints counts only.

  python3 gmail_plan.py           plan today
  python3 gmail_plan.py --dry     show counts, write nothing
"""
import argparse, datetime as dt, json, os, random, re, site, sys

sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sheetstore as S, contacted as C, fact_check as F, email_gate as G, sheet, gmail_followups as FU

CONTROL = 'Sender control'   # B1 on/off switch; A5:A14 = the sending Gmail accounts in order (private: never in this public repo)
TABS = ('Email and Socials', 'Email Only')
QUEUE = 'Send queue'
QHEAD = ['Id', 'Kind', 'Lead row', 'To', 'From', 'Subject', 'Body', 'Send at (UTC)', 'Status', 'Sent at (UTC)',
         'Message id', 'Thread id', 'Planned on', 'Note']
RAMP_START = dt.date(2026, 11, 30)
RAMP = [1, 2, 3, 5, 8, 12]
CAP = 15
WINDOW = (15 * 60, 19 * 60 + 30)    # Lagos minutes
GAP = 25
LAGOS = dt.timedelta(hours=1)
HOLD = {'no', 'n', 'hold', 'deny', 'denied', 'stop', 'false', '0'}


def log(*a):
    print('PUBLIC:', *a, flush=True)


def control():
    """Sender control: A5:A14 accounts with B = pause note (any text starting 'pause' stops that account);
    A16 'Seed inboxes', A17 down = our own test inboxes on other providers (3 Dec, Ayo "go on 5")."""
    v = sheet._call('GET', sheet.API + S.SID + '/values/' + sheet._rng(CONTROL, 'A5:B40')).get('values', [])
    acc, paused, seeds, in_seeds = [], set(), [], False
    for r in v:
        a = (r[0] if r else '').strip().lower()
        if a.startswith('seed inboxes'):
            in_seeds = True; continue
        if '@' not in a:
            continue
        if in_seeds:
            seeds.append(a); continue
        acc.append(a)
        if len(r) > 1 and r[1].strip().lower().startswith('pause'):
            paused.add(a)
    if not acc:
        sys.exit('no sending accounts listed in Sender control A5')
    return acc, paused, seeds


def accounts():
    return control()[0]


def ensure_tab(title, head):
    have = {s['properties']['title'] for s in sheet._call('GET', sheet.API + S.SID + '?fields=sheets(properties(title))')['sheets']}
    if title not in have:
        sheet._call('POST', sheet.API + S.SID + ':batchUpdate', {'requests': [{'addSheet': {'properties': {
            'title': title, 'gridProperties': {'frozenRowCount': 1}}}}]})
        sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(title, 'A1') + '?valueInputOption=RAW', {'values': [head]})
    return S.ensure_columns(title, head)


def ramp_cap(day, bounce_hold):
    wk = max(0, (day - RAMP_START).days // 7)
    if bounce_hold:
        wk = max(0, wk - 1)
    return RAMP[wk] if wk < len(RAMP) else CAP


def pass_date(fc):
    m = re.match(r'PASS (\d{4}-\d{2}-\d{2})', fc or '')
    return dt.date.fromisoformat(m.group(1)) if m else None


def plan_seeds(queue, day, now, accts, seeds, times, nid):
    """Inbox placement test (3 Dec, Ayo "go on 5"): once per ISO week (first send day the planner runs), every active
    account sends its latest real first email to one of our own test inboxes, rotated. Not counted in the ramp cap.
    gmail_seedcheck.py reads where it landed; a spam landing pauses the account."""
    if not seeds:
        return []
    wk = day.isocalendar()[:2]
    done = set()
    latest, any_first = {}, None
    for _r, f in queue:
        acct = (f.get('From') or '').lower()
        try:
            d = dt.date.fromisoformat((f.get('Send at (UTC)') or '')[:10])
        except ValueError:
            continue
        if f.get('Kind') == 'seed' and d.isocalendar()[:2] == wk and not (f.get('Status') or '').startswith(('cancel', 'fail')):
            done.add(acct)
        if f.get('Kind') == 'first' and f.get('Status') == 'sent':
            latest[acct] = f; any_first = f
    rows = []
    for i, acct in enumerate(accts):
        src = latest.get(acct) or any_first
        if acct in done or not src:
            continue
        to = seeds[(i + wk[1]) % len(seeds)]
        for _try in range(200):
            m = random.randint(*WINDOW)
            if all(abs(m - t) >= GAP for t in times[acct]):
                break
        else:
            continue
        utc = dt.datetime.combine(day, dt.time(m // 60, m % 60)) - LAGOS
        if utc < now + dt.timedelta(minutes=10):
            continue
        times[acct].append(m)
        rows.append([f'q{nid:04d}', 'seed', '', to, acct, src.get('Subject', ''), src.get('Body', ''),
                     utc.strftime('%Y-%m-%dT%H:%MZ'), 'queued', '', '', '', day.isoformat(), 'placement test'])
        nid += 1
    log(f'placement test emails queued {len(rows)} (seed inboxes {len(seeds)})')
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--date', default='')       # testing only
    a = ap.parse_args()
    now = dt.datetime.utcnow()
    day = dt.date.fromisoformat(a.date) if a.date else (now + LAGOS).date()
    if day.weekday() >= 5:
        log('weekend, nothing planned'); return
    ensure_tab(QUEUE, QHEAD)
    # 3 Dec 2026 (Ayo "pause all scheduled emails"): the B1 off switch stops planning too, not only sending
    b1 = sheet._call('GET', sheet.API + S.SID + '/values/' + sheet._rng(CONTROL, 'B1')).get('values', [['']])[0][0]
    if str(b1).strip().upper() != 'TRUE':
        log('sender switch is off (Sender control B1), nothing planned'); return
    ALL, paused, seeds = control()
    ACCOUNTS = [x for x in ALL if x not in paused]
    if paused:
        log(f'accounts paused (Sender control column B): {len(paused)}')
    queue = S.rows(QUEUE)
    # bounce hold over the last 7 days
    since = now - dt.timedelta(days=7)
    sent7 = [f for _r, f in queue if f.get('Status') == 'sent' and f.get('Kind') != 'seed' and (f.get('Sent at (UTC)') or '') >= since.strftime('%Y-%m-%d')]
    bounces = [f for _r, f in queue if f.get('Status') == 'bounced' and (f.get('Sent at (UTC)') or '') >= since.strftime('%Y-%m-%d')]
    hold = bool(sent7) and len(bounces) / max(1, len(sent7) + len(bounces)) > 0.03
    cap = ramp_cap(day, hold)
    # load per account today (Lagos day) from every row that will or did go out today
    load, times = {x: 0 for x in ACCOUNTS}, {x: [] for x in ACCOUNTS}
    queued_to = set()
    for _r, f in queue:
        st = f.get('Status', '')
        if st.startswith('cancel') or st.startswith('fail') or st.startswith('missed'):
            continue
        queued_to.add((f.get('To') or '').lower())
        try:
            t = dt.datetime.fromisoformat((f.get('Send at (UTC)') or '').replace('Z', ''))
        except ValueError:
            continue
        acct = (f.get('From') or '').lower()
        if (t + LAGOS).date() == day and acct in load:
            load[acct] += 1
            times[acct].append((t + LAGOS).hour * 60 + (t + LAGOS).minute)
    # follow ups first (they take the day's slots before new first emails): same account, same thread
    lead_rows = {rid: f for tab in TABS for rid, f in S.rows(tab)}
    # 3 Dec: a first email that was never sent (over 3 hours late, or pulled back when its account was paused) goes back
    # to the pool: the lead is drafted again and the queue row is marked so it is not handled twice.
    back, marks = [], []
    for qr, f in queue:
        if f.get('Kind') == 'first' and f.get('Status') == 'missed' and f.get('Lead row') in lead_rows:
            lf = lead_rows[f['Lead row']]
            if (lf.get('Writer status') or '').startswith('queued') and (lf.get('Email') or '').lower() not in queued_to:
                back.append((f['Lead row'], {'Writer status': 'drafted, back after a missed send ' + day.isoformat()},
                             {'Website': lf.get('Website'), 'Email': lf.get('Email')}))
                lf['Writer status'] = 'drafted, back after a missed send'
            marks.append(qr)
    if back and not a.dry:
        S.patch(back)
        for qr in marks:
            sheet._call('PUT', sheet.API + S.SID + '/values/' + sheet._rng(QUEUE, 'I' + qr.split('|')[1]) +
                        '?valueInputOption=RAW', {'values': [['missed, back in pool']]})
    if back:
        log(f'first emails back in the pool after a missed send: {len(back)}')
    stop = set()
    for tab, cols in (('Gmail Replies', ('Email', 'From')), ('Replied Yes', ('Email', 'From')), ('Replied No', ('Email', 'From'))):
        try:
            for _r, f in S.rows(tab):
                if tab == 'Gmail Replies' and (f.get('Kind') or 'reply') not in ('reply', 'bounce'):
                    continue
                for c in cols:
                    stop |= {e.lower() for e in C.EMAIL_RE.findall(f.get(c) or '')}
        except Exception:
            pass
    for _r, f in S.rows('Contacted'):
        if f.get('Never contact') == 'YES' and f.get('Email'):
            stop.add(f['Email'].strip().lower())
    fus, fn = FU.due(queue, day, stop, lead_rows, HOLD)
    page = FU.page_ok() if any(x['kind'] == 'fu1' for x in fus) else True
    if not page:
        log('follow up 1 held today: a fact it states is missing from the live page')
        fus = [x for x in fus if x['kind'] != 'fu1']
    fu_rows = []
    nid = len(queue) + 1
    for x in fus:
        acct = x['from']
        if acct not in load or load[acct] >= cap:
            continue
        for _try in range(200):
            m = random.randint(*WINDOW)
            if all(abs(m - t) >= GAP for t in times[acct]):
                break
        else:
            continue
        utc = dt.datetime.combine(day, dt.time(m // 60, m % 60)) - LAGOS
        if utc < now + dt.timedelta(minutes=10):
            continue
        load[acct] += 1
        times[acct].append(m)
        fu_rows.append([f'q{nid:04d}', x['kind'], x['lead_row'], x['to'], acct, 'Re: ' + x['subject'], x['body'],
                        utc.strftime('%Y-%m-%dT%H:%MZ'), 'queued', '', '', x['thread'], day.isoformat(), ''])
        nid += 1
    log(f"follow ups: due {fn['due']} | queued {len(fu_rows)} | stopped (replied, bounced, hold) {fn['stopped']} | not due yet {fn['not yet']} | no thread id {fn['no thread']}")
    if fu_rows and not a.dry:
        sheet._call('POST', sheet.API + S.SID + '/values/' + sheet._rng(QUEUE, 'A1') + ':append?valueInputOption=RAW',
                    {'values': fu_rows})
        queue = S.rows(QUEUE)
    seed_rows = plan_seeds(queue, day, now, ACCOUNTS, seeds, times, max(len(queue) + 1, nid))
    nid += len(seed_rows)
    if seed_rows and not a.dry:
        sheet._call('POST', sheet.API + S.SID + '/values/' + sheet._rng(QUEUE, 'A1') + ':append?valueInputOption=RAW',
                    {'values': seed_rows})
        queue = S.rows(QUEUE)
    room = sum(max(0, cap - n) for n in load.values())
    log(f'cap per account today {cap}{" (held, bounces)" if hold else ""} | already queued today {sum(load.values())} | room {room}')
    if not room:
        return
    idx = C.index()
    picks, refact, failed_fc = [], 0, []
    for tab in TABS:
        for rid, f in S.rows(tab):
            if (f.get('Approve') or '').strip().lower() in HOLD or not f.get('Draft email'):
                continue
            if not (f.get('Writer status') or '').startswith('drafted'):
                continue
            em = (f.get('Email') or '').strip().lower()
            if em in queued_to or C.blocked(f, idx):
                continue
            d = {'row': rid, 'to': em, 'subject': f.get('Draft subject', ''), 'body': f.get('Draft email', '')}
            if G.check(d):
                failed_fc.append((rid, 'shape gate: ' + '; '.join(G.check(d))[:300], f)); continue
            if True:   # live fact check every time, no approval behind it any more
                refact += 1
                d['claims'] = json.loads(f.get('Claims JSON') or '[]')
                d['angle'] = f.get('Angle', '')
                errs = F.check(d)
                if errs:
                    failed_fc.append((rid, 'FAIL ' + day.isoformat() + ': ' + ' | '.join(errs)[:300], f)); continue
                f['Fact check'] = 'PASS ' + day.isoformat()
            picks.append((rid, f, d))
    random.shuffle(picks)
    rows_out, lead_ups = [], []
    nid = max(len(queue) + 1, nid)
    for rid, f, d in picks:
        free = [x for x in ACCOUNTS if load[x] < cap]
        if not free:
            break
        acct = min(free, key=lambda x: (load[x], random.random()))
        for _try in range(200):
            m = random.randint(*WINDOW)
            if all(abs(m - t) >= GAP for t in times[acct]):
                break
        else:
            continue
        lagos = dt.datetime.combine(day, dt.time(m // 60, m % 60))
        utc = lagos - LAGOS
        if utc < now + dt.timedelta(minutes=10):     # never plan into the past
            continue
        load[acct] += 1
        times[acct].append(m)
        rows_out.append([f'q{nid:04d}', 'first', rid, d['to'], acct, d['subject'], d['body'], utc.strftime('%Y-%m-%dT%H:%MZ'),
                         'queued', '', '', '', day.isoformat(), ''])
        nid += 1
        lead_ups.append((rid, {'Writer status': f'queued {day.isoformat()}', 'Fact check': f['Fact check']},
                         {'Website': f.get('Website'), 'Email': f.get('Email')}))
    for rid, why, f in failed_fc:
        lead_ups.append((rid, {'Fact check': why if why.startswith('FAIL') else f.get('Fact check', ''),
                               'Writer status': 'needs a look ' + day.isoformat()},
                         {'Website': f.get('Website'), 'Email': f.get('Email')}))
    log(f'approved and ready {len(picks)} | fact checks re run {refact} | failed checks {len(failed_fc)} | queued now {len(rows_out)}')
    if a.dry:
        return
    if rows_out:
        sheet._call('POST', sheet.API + S.SID + '/values/' + sheet._rng(QUEUE, 'A1') + ':append?valueInputOption=RAW',
                    {'values': rows_out})
    if lead_ups:
        S.patch(lead_ups)
    back = {f.get('Id') for _r, f in S.rows(QUEUE)}
    ok = sum(1 for r in rows_out if r[0] in back)
    log(f'queue rows read back {ok} of {len(rows_out)}')
    if ok != len(rows_out):
        sys.exit('read back mismatch')


if __name__ == '__main__':
    main()
