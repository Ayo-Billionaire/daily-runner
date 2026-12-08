"""Relationship Circle on Threads (30 Nov 2026). Two jobs, both through the phone exit node with the saved login:
  read : for coaches due today or tomorrow, save their newest own posts and any signal back (follows you, activity
         mentions) to their Airtable row, so the writer routine can plan the next touch.
  act  : carry out each row's `Plan today` (like / comment / follow), confirm each on the page, log it, set the next date.
Usage: python circle.py read|act [--limit N] [--dry-run]
Public repo: names and texts only go to run.log, which is encrypted; PUBLIC: lines carry counts."""
import argparse, json, os, random, re, subprocess, sys, tempfile, time, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
from common import STATE, state_key, load, _at, now, today, commit  # noqa: E402

ME = 'ayo_deshina'
LIVE_STAGES = {'Warming', 'Talking', 'Conversation'}
STOP_TEXT = re.compile(r"try again later|we restrict certain activity|action blocked|temporarily blocked|we limit how often|"
                       r"your account has been (locked|disabled|suspended)|confirm it.s you|help us confirm|suspicious (activity|login)", re.I)
# 1 Dec: bare "suspicious" stopped a read on a coach's post ("spaciousness can feel suspicious"); keep phrases specific.
SHOTS = os.path.join(ROOT, 'shots')
os.makedirs(SHOTS, exist_ok=True)


class Stop(Exception):
    pass


class NoLogin(Exception):
    """The runner browser has no Threads login yet (owner runs login_once.py once)."""


def conf():
    """Base and table ids live encrypted in state/circle.enc (public repo)."""
    c = load('circle', None)
    if not c:
        raise SystemExit('state/circle.enc missing')
    return c


def table_path():
    c = conf()
    return f"{c['base']}/{c['table']}"


def rows():
    out, off = [], None
    while True:
        q = {'pageSize': 100}
        if off:
            q['offset'] = off
        res = _at('GET', table_path(), query=q)
        out += res['records']
        off = res.get('offset')
        if not off:
            return out


def patch(updates):
    """updates: list of (record_id, fields). Batches of 10 = one API call each."""
    for i in range(0, len(updates), 10):
        chunk = [{'id': rid, 'fields': f} for rid, f in updates[i:i + 10]]
        _at('PATCH', table_path(), {'records': chunk, 'typecast': True})


def handle_of(f):
    m = re.search(r'threads\.com/@([^/?#]+)', f.get('Threads', ''))
    return m.group(1) if m else None


def due(f, days_ahead=0):
    nt = f.get('Next touch')
    return nt and nt <= (now().date() + dt.timedelta(days=days_ahead)).isoformat()


# ---------- browser ----------

def browser(p):
    from send import ua_for
    launch = {'headless': True, 'args': ['--disable-blink-features=AutomationControlled']}
    if os.environ.get('DM_PROXY'):
        launch['proxy'] = {'server': os.environ['DM_PROXY']}
    br = p.chromium.launch(**launch)
    enc = os.path.join(STATE, 'browser.enc')
    saved = json.loads(state_key().decrypt(open(enc, 'rb').read()))
    if not any(c['domain'].lstrip('.') == 'threads.com' and c['name'] in ('ds_user_id', 'sessionid') for c in saved.get('cookies', [])):
        br.close()
        raise NoLogin()
    ctx = br.new_context(user_agent=ua_for(br), viewport={'width': 1440, 'height': 900}, locale='en-US', storage_state=saved)

    def keep():
        with open(enc, 'wb') as fh:
            fh.write(state_key().encrypt(json.dumps(ctx.storage_state()).encode()))
    return br, ctx, keep


def check_page(page):
    txt = page.inner_text('body')[:3000]
    if STOP_TEXT.search(txt) or re.search(r'/login|/challenge|/checkpoint', page.url):
        shot(page, 'stop')
        raise Stop('Threads shows a block or login: ' + page.url)
    if re.search(r'Continue with Instagram|Log in or sign up for Threads', txt):
        shot(page, 'loggedout')
        raise Stop('Threads is logged out in the runner browser')


def shot(page, name):
    try:
        page.screenshot(path=os.path.join(SHOTS, f'{now():%H%M%S}-{name}.png'))
    except Exception:
        pass


class LinkDown(Exception):
    """The phone link (Tailscale exit node, SOCKS proxy) failed on every try."""


NET_ERR = re.compile(r'net::ERR_(SOCKS|PROXY|CONNECTION|TUNNEL|TIMED_OUT|NETWORK|INTERNET|NAME_NOT_RESOLVED|EMPTY_RESPONSE)')


def goto(page, url, wait_time=True, tries=4, pause=20):
    # 2 Dec 2026: the 1 Dec 19:30 check died on one net::ERR_SOCKS_CONNECTION_FAILED (phone link blip).
    # A network error is retried (wait 20 s, 40 s, 60 s); only then LinkDown. Opening a page twice clicks nothing.
    for n in range(1, tries + 1):
        try:
            page.goto(url, wait_until='domcontentloaded', timeout=60000)
            break
        except Exception as e:
            if not NET_ERR.search(str(e)) and 'Timeout' not in type(e).__name__:
                raise
            print(f'link error on try {n} of {tries}: {str(e).splitlines()[0][:120]}')
            if n == tries:
                raise LinkDown(str(e).splitlines()[0][:200])
            time.sleep(pause * n)
    if wait_time:
        try:
            page.wait_for_selector('time', timeout=15000)
        except Exception:
            pass
    try:
        page.wait_for_load_state('networkidle', timeout=15000)  # 30 Nov: a click before the page settled did not register
    except Exception:
        pass
    page.wait_for_timeout(2500)
    check_page(page)


def has_icon(page, name):
    return page.evaluate("(n) => [...document.querySelectorAll('svg title')].some(t => t.textContent === n)", name)


def click_icon(page, name, last=False):
    """Real mouse click on the button around the first (or last) svg titled `name`. Returns False if none."""
    box = page.evaluate("""([n, last]) => { const all = [...document.querySelectorAll('svg')].filter(x => x.querySelector('title')?.textContent === n);
        const s = last ? all[all.length - 1] : all[0]; const b = s && (s.closest('[role=button]') || s);
        if (!b) return null; b.scrollIntoView({block: 'center'}); const r = b.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2}; }""", [name, last])
    if not box:
        return False
    page.wait_for_timeout(500)
    box = page.evaluate("""([n, last]) => { const all = [...document.querySelectorAll('svg')].filter(x => x.querySelector('title')?.textContent === n);
        const s = last ? all[all.length - 1] : all[0]; const b = s && (s.closest('[role=button]') || s);
        const r = b.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; }""", [name, last])
    page.mouse.click(box['x'], box['y'])
    return True


JS_POSTS = """(h) => {
  const ps = [...document.querySelectorAll('time')].map(t => { const a = t.closest('a');
    return {at: t.getAttribute('datetime'), href: a ? a.getAttribute('href') : null}; })
    .filter(p => p.href && p.href.startsWith('/@' + h + '/post/') && !p.href.includes('/media'));
  const seen = new Set(); const out = [];
  ps.sort((a, b) => b.at.localeCompare(a.at));
  for (const p of ps) { if (!seen.has(p.href)) { seen.add(p.href); out.push(p); } }
  return out; }"""


def post_text(page):
    txt = page.inner_text('body')
    i = txt.find('Thread')
    j = txt.find('Reply to ', i)
    body = txt[i:j if j > 0 else i + 900]
    body = re.sub(r'\n+', ' | ', body)
    return body[:700]


# ---------- read ----------

def run_read(a):
    from playwright.sync_api import sync_playwright
    recs = [r for r in rows() if r['fields'].get('Stage') in LIVE_STAGES and due(r['fields'], 1)]
    recs.sort(key=lambda r: r['fields'].get('Next touch', ''))  # 1 Dec: due today first, so tomorrow's rows never crowd them out
    recs = recs[:a.limit]
    print(f'PUBLIC: read {len(recs)} coaches')
    if a.dry_run or not recs:
        for r in recs:
            print('DRY read', handle_of(r['fields']))
        return
    updates = []
    with sync_playwright() as p:
        br, ctx, keep = browser(p)
        page = ctx.new_page()
        try:
            goto(page, 'https://www.threads.com/activity', wait_time=False)
            page.wait_for_timeout(3000)
            activity = page.inner_text('body')
            for r in recs:
                f, h = r['fields'], handle_of(r['fields'])
                if not h:
                    continue
                goto(page, f'https://www.threads.com/@{h}')
                head = page.inner_text('body')[:1500]
                posts = page.evaluate(JS_POSTS, h)[:3]
                full = []
                for ps in posts:
                    goto(page, 'https://www.threads.com' + ps['href'])
                    full.append({'href': ps['href'], 'at': ps['at'], 'text': post_text(page)})
                    page.wait_for_timeout(random.randint(1500, 4000))
                fields = {'Latest posts': json.dumps({'read_at': now().isoformat(timespec='minutes'), 'posts': full}, ensure_ascii=False)}
                sig = f.get('Signals log', '')
                new = []
                if 'Follows you' in head and 'follows you' not in sig:
                    new.append('follows you back')
                if h in activity:
                    k = activity.find(h)
                    snippet = re.sub(r'\s+', ' ', activity[max(0, k - 20):k + 160])
                    if snippet[:60] not in sig:
                        new.append('activity: ' + snippet)
                if new:
                    fields['Signals log'] = (sig + '\n' + '\n'.join(f'{today()} {x}' for x in new)).strip()
                    fields['Signals back'] = int(f.get('Signals back') or 0) + len(new)
                    if f.get('Stage') == 'Warming':
                        fields['Stage'] = 'Talking'
                updates.append((r['id'], fields))
                print('READ', h, len(full), 'posts', 'signals', new)
                page.wait_for_timeout(random.randint(3000, 8000))
        finally:
            keep()
            br.close()
            commit('circle read')
    patch(updates)
    print(f'PUBLIC: saved {len(updates)} rows')


# ---------- act ----------

def gate_ok(handle, their, reply):
    """Same gate as every hand written comment: ~/.claude/skills/replies/reply_gate.py, copied to circle/."""
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh:
        json.dump([{'platform': 'threads', 'who': handle, 'their': their, 'reply': reply, 'question_reason': ''}], fh)
    res = subprocess.run([sys.executable, os.path.join(HERE, 'reply_gate.py'), fh.name], capture_output=True, text=True)
    print('GATE', res.stdout.strip()[-300:])
    return res.returncode == 0


def like(page, href):
    goto(page, 'https://www.threads.com' + href)
    if has_icon(page, 'Unlike'):
        return 'already liked'
    for attempt in range(2):
        # The first Like icon on a post page is the main post (checked in Chrome on 30 Nov).
        if not click_icon(page, 'Like'):
            break
        page.wait_for_timeout(2500)
        if has_icon(page, 'Unlike'):
            return 'liked'
        page.wait_for_timeout(3000)
    shot(page, 'likefail')
    raise RuntimeError('like did not register')


def _norm(s):
    return re.sub(r'\s+', ' ', s.replace('’', "'")).lower()


def my_reply_exists(page, text):
    """1 Dec: two live comments were missed on the post page in the cloud browser (replies not rendered).
    Our own Replies tab lists every reply we made, newest first: check there too."""
    key = _norm(text[:40])
    if key in _norm(page.inner_text('body')):
        return True
    try:
        page.goto(f'https://www.threads.com/@{ME}/replies', wait_until='domcontentloaded', timeout=60000)
        page.wait_for_timeout(5000)
        for _ in range(4):
            if key in _norm(page.inner_text('body')):
                return True
            page.mouse.wheel(0, 2500)
            page.wait_for_timeout(1500)
    except Exception:
        pass
    return False


def comment(page, href, text):
    goto(page, 'https://www.threads.com' + href)
    if my_reply_exists(page, text):
        return 'already commented'
    goto(page, 'https://www.threads.com' + href)
    box = page.locator('[contenteditable="true"]').last
    box.scroll_into_view_if_needed()
    box.click()
    page.wait_for_timeout(600)
    page.keyboard.type(text, delay=random.randint(35, 90))
    page.wait_for_timeout(800)
    # The send arrow sits in the reply box: the nearest button around the box whose icon title is "Reply" (read 30 Nov).
    sent = page.evaluate("""() => { const box = [...document.querySelectorAll('[contenteditable=true]')].pop(); let c = box;
        for (let k = 0; k < 8 && c; k++) { c = c.parentElement;
          const b = [...c.querySelectorAll('[role=button]')].find(x => [...x.querySelectorAll('svg title')].some(t => t.textContent === 'Reply'));
          if (b) { const r = b.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; } } return null; }""")
    if sent:
        page.mouse.click(sent['x'], sent['y'])
    if not sent:
        shot(page, 'nosend')
        raise RuntimeError('send button not found')
    page.wait_for_timeout(5000)
    page.reload(wait_until='domcontentloaded')
    page.wait_for_timeout(4000)
    page.mouse.wheel(0, 4000)
    page.wait_for_timeout(2000)
    if not my_reply_exists(page, text):
        shot(page, 'commentfail')
        raise RuntimeError('comment not visible after posting')
    return 'commented'


def follow_state(page):
    """First Follow/Following button on a profile page is the header one (checked 30 Nov). Waits up to 12 s for it."""
    for _ in range(12):
        t = page.evaluate("""() => { const b = [...document.querySelectorAll('[role=button]')].map(e => e.innerText.trim())
            .find(t => t === 'Follow' || t === 'Following' || t === 'Follow back'); return b || null; }""")
        if t:
            return t
        page.wait_for_timeout(1000)
    return None


def follow(page, h):
    goto(page, f'https://www.threads.com/@{h}')
    if follow_state(page) == 'Following':
        return 'already following'
    page.locator('[role="button"]', has_text=re.compile(r'^Follow( back)?$')).first.click()
    page.wait_for_timeout(3000)
    if follow_state(page) == 'Following':
        return 'followed'
    # 30 Nov: two follows were reported failed but showed Following on the profile: re-read after a reload.
    page.reload(wait_until='domcontentloaded')
    page.wait_for_timeout(4000)
    if follow_state(page) == 'Following':
        return 'followed'
    shot(page, 'followfail')
    raise RuntimeError('follow did not register')


MAX_POST_AGE_DAYS = 14  # 8 Dec 2026: likes on July and October posts looked like a bot digging through a profile


def post_too_old(act, today):
    """True when the action has no post date or the post is older than MAX_POST_AGE_DAYS."""
    try:
        at = dt.date.fromisoformat(str(act.get('at', ''))[:10])
    except ValueError:
        return True
    return (today - at).days > MAX_POST_AGE_DAYS


def drop_stale_plans(recs, dry):
    """8 Dec 2026 (Ayo: "ensure that there are no mistakes"): a plan made on an earlier day (phone offline, run failed)
    is never carried out later. It is cleared so the next writer run plans that person again under the current rules."""
    today, keep_recs = now().date(), []
    for r in recs:
        f = r['fields']
        try:
            made = json.loads(f['Plan today']).get('made', '')
        except Exception:
            made = ''
        if made == today.isoformat():
            keep_recs.append(r)
            continue
        print('STALE plan dropped', handle_of(f), 'made', made or 'unknown')
        if not dry:
            patch([(r['id'], {'Plan today': '', 'Touch log': (f.get('Touch log', '') + '\n' + f"{today} stale plan from {made or 'an earlier day'} dropped, not carried out (cloud)").strip()})])
    return keep_recs


def run_act(a):
    from playwright.sync_api import sync_playwright
    recs = [r for r in rows() if r['fields'].get('Plan today') and r['fields'].get('Stage') in LIVE_STAGES and due(r['fields'])]
    recs = drop_stale_plans(recs, a.dry_run)
    random.shuffle(recs)
    recs = recs[:a.limit]
    print(f'PUBLIC: act {len(recs)} coaches')
    if a.dry_run or not recs:
        for r in recs:
            print('DRY act', handle_of(r['fields']), r['fields']['Plan today'][:300])
        return
    done = 0
    with sync_playwright() as p:
        br, ctx, keep = browser(p)
        page = ctx.new_page()
        try:
            for n, r in enumerate(recs):
                f, h = r['fields'], handle_of(r['fields'])
                try:
                    plan = json.loads(f['Plan today'])
                except Exception:
                    print('BAD PLAN', h)
                    continue
                lines = []
                # 1 Dec: each action stands alone, so a failed comment no longer skips the follow after it.
                for act in plan.get('actions', []):
                    kind = act.get('type')
                    if kind in ('like', 'comment') and post_too_old(act, now().date()):
                        lines.append(f"{kind} SKIPPED, post older than {MAX_POST_AGE_DAYS} days or undated: {act.get('href')}")
                        continue
                    try:
                        if kind == 'like':
                            lines.append(f"{like(page, act['href'])} {act['href']}")
                        elif kind == 'comment':
                            if not gate_ok(h, act.get('their', ''), act['text']):
                                lines.append(f"comment REFUSED by gate on {act['href']}")
                                continue
                            lines.append(f"{comment(page, act['href'], act['text'])} on {act['href']}: '{act['text']}'")
                        elif kind == 'follow':
                            # 8 Dec 2026 (Ayo: "dont follow. Just likes and comments"): follow actions are ignored.
                            continue
                    except Stop:
                        raise
                    except Exception as e:
                        lines.append(f'FAILED {kind}: {e}')
                    page.wait_for_timeout(random.randint(4000, 12000))
                tday = now().date()
                if lines and all(' SKIPPED,' in l for l in lines):
                    patch([(r['id'], {'Plan today': '', 'Touch log': (f.get('Touch log', '') + '\n' + f"{tday} " + '; '.join(lines) + ' (cloud)').strip()})])
                    print('ALL SKIPPED', h, lines)
                    continue
                if lines and all(l.startswith('FAILED') for l in lines):
                    # Nothing happened on Threads: keep the plan and the date so the next run retries it.
                    patch([(r['id'], {'Touch log': (f.get('Touch log', '') + '\n' + f"{tday} " + '; '.join(lines) + ' (cloud, will retry)').strip()})])
                    print('ACT FAILED, kept plan', h, lines)
                    continue
                fields = {'Touch log': (f.get('Touch log', '') + '\n' + f"{tday} " + '; '.join(lines) + ' (cloud)').strip(),
                          'Touches': int(f.get('Touches') or 0) + (0 if all(l.startswith('FAILED') or ' SKIPPED,' in l or 'REFUSED' in l for l in lines) else 1),
                          'Last touch': tday.isoformat(),
                          'Next touch': (tday + dt.timedelta(days=int(plan.get('next_days', 3)))).isoformat(),
                          'Plan today': ''}
                if plan.get('next_move'):
                    fields['Next move'] = plan['next_move']
                patch([(r['id'], fields)])
                done += 1
                print('ACT', h, lines)
                if n < len(recs) - 1:
                    time.sleep(random.randint(70, 200))
        finally:
            keep()
            br.close()
            commit('circle act')
    print(f'PUBLIC: acted on {done}')


def run_check(a):
    """READ ONLY test (1 Dec): replays the detectors on every touch logged today, clicks nothing.
    Each logged like must show Unlike, each logged comment must be found by my_reply_exists, a made-up
    text must NOT be found, and the follow button must match the log. Exit 1 on any mismatch."""
    from playwright.sync_api import sync_playwright
    day = a.day or now().date().isoformat()
    every = rows()
    recs = [r for r in every if r['fields'].get('Last touch') == day]
    print(f'PUBLIC: check {len(recs)} coaches touched {day}')
    ok = bad = 0
    report = []

    def res(good, what):
        nonlocal ok, bad
        ok, bad = ok + good, bad + (not good)
        line = ('PASS ' if good else 'MISMATCH ') + what
        print(line)
        report.append(line)
    # 1 Dec: a coach due today that the act runs never touched (phone offline, run cancelled) is a mismatch too.
    for r in every:
        f = r['fields']
        if f.get('Stage') in LIVE_STAGES and f.get('Next touch') and f['Next touch'] <= day and f.get('Last touch') != day:
            res(False, f"due {f['Next touch']} but NOT touched today: {handle_of(f)} (plan {'ready' if f.get('Plan today') else 'missing'})")
    with sync_playwright() as p:
        br, ctx, keep = browser(p)
        page = ctx.new_page()
        try:
            fake_done = False
            downs = 0  # 2 Dec: coaches in a row lost to the phone link; at 2 the rest are listed as not checked
            for r in recs:
                f, h = r['fields'], handle_of(r['fields'])
                if downs >= 2:
                    res(False, f'NOT CHECKED {h}: phone link stayed down')
                    continue
                line = [l for l in f.get('Touch log', '').splitlines() if l.startswith(day)][-1]
                try:
                    for href in re.findall(r"liked (/@[^\s;]+)", line):
                        goto(page, 'https://www.threads.com' + href)
                        res(has_icon(page, 'Unlike'), f'like {h} {href}')
                    for href, text in re.findall(r"commented on (/@\S+?): '(.+?)'", line):
                        goto(page, 'https://www.threads.com' + href)
                        res(my_reply_exists(page, text), f'comment found {h} {href}')
                        if not fake_done:
                            goto(page, 'https://www.threads.com' + href)
                            res(not my_reply_exists(page, 'Zebra lighthouse marmalade test sentence never posted'), 'made-up text NOT found')
                            fake_done = True
                    # 8 Dec 2026: no follows any more, so the follow button is only checked when a follow was logged.
                    if re.search(r'\bfollowed\b|already following', line):
                        goto(page, f'https://www.threads.com/@{h}')
                        got = follow_state(page)
                        res(got == 'Following', f'follow {h} want Following got {got}')
                    downs = 0
                except LinkDown as e:
                    downs += 1
                    res(False, f'NOT CHECKED {h}: phone link dropped ({e})')
        finally:
            keep()
            br.close()
    print(f'PUBLIC: check passed {ok}, mismatched {bad}')
    if a.no_email:
        sys.exit(1 if bad else 0)
    from common import email, run_link
    notc = sum(1 for l in report if l.startswith('MISMATCH NOT CHECKED'))
    probs = bad - notc
    subj = f'Threads circle check {day}: ' + (
        f'all {ok} passed ({len(recs)} coaches touched)' if not bad else
        (f'{probs} PROBLEM(S), ' if probs else '') + f'{ok} passed'
        + (f', {notc} coach(es) not checked (phone link dropped)' if notc else ''))
    body = ('Daily read-only check of every touch the circle logged today, read back on Threads.\n'
            + ('"NOT CHECKED" means the phone link (Tailscale) dropped, not that the touch is missing.\n' if notc else '')
            + '\n'
            + '\n'.join(sorted(report, key=lambda l: not l.startswith('MISMATCH'))) + '\n\nRun: ' + run_link())
    if not email(subj, body):
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('job', choices=['read', 'act', 'check', 'intake'])
    ap.add_argument('--day', default='')
    ap.add_argument('--no-email', action='store_true')
    ap.add_argument('--limit', type=int, default=12)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    try:
        if a.job == 'intake':      # 2 Dec 2026: read-only finder that adds coaches from the lead sheet and Threads search
            import intake
            intake.run_intake(a)
        else:
            {'read': run_read, 'act': run_act, 'check': run_check}[a.job](a)
    except NoLogin:
        print('PUBLIC: waiting for Threads login (run login_once.py once on the Mac)')
        return
    except Stop as e:
        print('STOP', e)
        print('PUBLIC: stopped by a Threads block or login')
        sys.exit(3)
    except LinkDown as e:
        print('LINKDOWN', e)
        print('PUBLIC: stopped, the phone link dropped and did not come back')
        sys.exit(4)


if __name__ == '__main__':
    main()
