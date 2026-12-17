"""X circle (8 Dec 2026, Ayo: "yes, build it"). The same people as the Threads circle, on X: likes and replies only,
no follows, no DMs. Jobs:
  xfind  : find each live circle row's X account with TwitterAPI.io (no browser). Accepted only on proof: their X
           profile links to the same website, or their recent tweets repeat their own Threads posts. Writes X + X find note.
  xread  : newest own tweets (no replies, retweets or quotes) of rows due on X, via TwitterAPI.io, into X latest posts.
  xact   : carry out X plan today in the runner browser (saved X login, phone exit node). Daily caps ramp by week
           (Ayo 8 Dec): week 1 20 likes / 5 replies, week 2 30/8, week 3 45/12, week 4 on 60/15, shared over the day's runs,
           minutes apart. Any X warning, label, lock or check stops X: state x_pause is set and the run fails (email).
  xcheck : READ ONLY: every like logged that day shows as liked, every reply is found.
Public repo: names and texts only go to run.log (encrypted); PUBLIC: lines carry counts."""
import argparse, json, math, os, random, re, sys, time, urllib.parse, urllib.request, urllib.error, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import circle as C  # noqa: E402
from common import STATE, state_key, load, save, now, today, commit  # noqa: E402

ME = 'ayo_deshina'
API = 'https://api.twitterapi.io/twitter/'
RAMP = [(7, 20, 5), (14, 30, 8), (21, 45, 12), (10 ** 6, 60, 15)]  # (days since start <, likes a day, replies a day)
SLOTS_UTC = [14, 15, 17, 19]  # xact runs (clock/worker.js); a run shares what is left of the day over the runs left
MAX_POST_AGE_DAYS = 14
X_STOP = re.compile(r"your account is (temporarily )?locked|account (has been )?(locked|suspended)|we.ve temporarily limited|"
                    r"unusual activity|automated behavior|verify (it.s you|your identity)|are you a robot|"
                    r"prove you.re (a )?human|caution: this account", re.I)


class Paused(Exception):
    pass


# ---------- TwitterAPI.io (about $0.00015 a call; a full day of reads for 60 people is under one cent) ----------

def api(path, **q):
    key = os.environ.get('TWITTERAPI_IO_KEY', '')
    if not key:
        raise SystemExit('TWITTERAPI_IO_KEY missing')
    url = API + path + '?' + urllib.parse.urlencode(q)
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'X-API-Key': key}), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and n < 3:
                time.sleep(5 * (n + 1))
                continue
            raise
        except urllib.error.URLError:
            if n < 3:
                time.sleep(5 * (n + 1))
                continue
            raise


def host(u):
    u = (u or '').strip().lower()
    if not u:
        return ''
    if '://' not in u:
        u = 'https://' + u
    h = urllib.parse.urlparse(u).netloc.split(':')[0]
    return h[4:] if h.startswith('www.') else h


def expand(u):
    """t.co links: follow the redirect once, read only the final address."""
    if not u or 't.co/' not in u:
        return u or ''
    try:
        req = urllib.request.Request(u, method='HEAD', headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.geturl()
    except Exception:
        return u


def profile_site(user):
    """Their own link from X's profile data (entities.url expanded_url), plus the full bio. ('', '') when none."""
    d = (api('user/info', userName=user) or {}).get('data') or {}
    urls = ((d.get('entities') or {}).get('url') or {}).get('urls') or []
    site = (urls[0].get('expanded_url') if urls else '') or ''
    return site, d.get('description') or ''


def own_tweets(user, n=5):
    """Newest own tweets: not replies, retweets or quotes. Returns [{'href','at','text','id'}] newest first."""
    res = api('user/last_tweets', userName=user)
    tw = ((res.get('data') or {}).get('tweets')) or []
    out = []
    for t in tw:
        if t.get('isReply') or t.get('retweeted_tweet') or t.get('isQuote') or t.get('type') != 'tweet':
            continue
        try:
            at = dt.datetime.strptime(t['createdAt'], '%a %b %d %H:%M:%S %z %Y').astimezone(dt.timezone.utc)
        except Exception:
            continue
        out.append({'id': t['id'], 'href': f"/{user}/status/{t['id']}", 'at': at.strftime('%Y-%m-%dT%H:%M:%SZ'),
                    'text': (t.get('text') or '')[:700]})
    out.sort(key=lambda x: x['at'], reverse=True)
    return out[:n]


def words(s):
    return [w for w in re.findall(r"[a-z']+", (s or '').lower())]


def shares_run(a, b, k=6):
    """True when a and b share k words in a row (a tweet repeating their own Threads post)."""
    wa, wb = words(a), words(b)
    grams = {' '.join(wa[i:i + k]) for i in range(len(wa) - k + 1)}
    return any(' '.join(wb[i:i + k]) in grams for i in range(len(wb) - k + 1))


def x_handle(f):
    m = re.search(r'(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})', f.get('X', '') or '')
    return m.group(1) if m else None


# ---------- xfind ----------

def candidates(f):
    names = set()
    for src in (C.handle_of(f), re.search(r'instagram\.com/([^/?#]+)', f.get('Instagram', '') or '')):
        h = src.group(1) if hasattr(src, 'group') else src
        if h and re.fullmatch(r'[A-Za-z0-9_]{1,15}', h):
            names.add(h)
    out = {}
    for h in names:
        try:
            d = (api('user/info', userName=h) or {}).get('data') or {}
            if d.get('userName'):
                out[d['userName'].lower()] = {'user': d['userName'], 'name': d.get('name', ''), 'url': d.get('url', ''),
                                              'bio': d.get('description', ''), 'loc': d.get('location', '')}
        except Exception:
            pass
    q = re.sub(r'\(.*?\)', '', f.get('Coach', '')).strip()
    if q:
        try:
            for u in (api('user/search', query=q).get('users') or [])[:6]:
                un = u.get('screen_name') or u.get('username')
                if un:
                    out.setdefault(un.lower(), {'user': un, 'name': u.get('name', ''), 'url': u.get('url', ''),
                                                'bio': u.get('description', ''), 'loc': u.get('location', '')})
        except Exception:
            pass
    return list(out.values())


def proof(f, cand, tweets):
    """Return the proof line, or '' when this account cannot be shown to be theirs."""
    site = host(f.get('Website'))
    if site and site not in ('linktr.ee', 'linkedin.com', 'instagram.com', 'facebook.com', 'beacons.ai', 'stan.store'):
        if site in (cand['bio'] or '').lower() or host(profile_site(cand['user'])[0]) == site:
            return f'profile links to {site}'
    try:
        th = [p.get('text', '') for p in json.loads(f.get('Latest posts') or '{}').get('posts', [])]
    except Exception:
        th = []
    for t in tweets:
        for p in th:
            if shares_run(t['text'], p):
                return 'a tweet repeats their Threads post'
    return ''


def name_hit(f, cand):
    """Cheap pre check before any tweet is fetched: the X name or handle shares a real word with their name."""
    toks = {t for t in words(re.sub(r'\(.*?\)', '', f.get('Coach', ''))) if len(t) >= 4 and t not in ('coach', 'coaching', 'career', 'services')}
    hay = ' '.join(words(cand['name'] + ' ' + cand['user']))
    return any(t in hay for t in toks)


def find_one(f):
    """Returns (cand, tweets, why) or None."""
    site = host(f.get('Website'))
    cands = candidates(f)
    for cand in cands:  # pass 1: profile links to their site (no tweet fetch needed for the proof)
        if site and site not in ('linktr.ee', 'linkedin.com', 'instagram.com', 'facebook.com', 'beacons.ai', 'stan.store') and \
                (site in (cand['bio'] or '').lower() or host(profile_site(cand['user'])[0]) == site):
            try:
                return cand, own_tweets(cand['user']), f'profile links to {site}'
            except Exception:
                return None
    for cand in [c for c in cands if name_hit(f, c)][:4]:  # pass 2: their tweets repeat their own Threads posts
        try:
            tw = own_tweets(cand['user'])
        except Exception as e:
            print('tweets failed', cand['user'], str(e)[:80])
            continue
        why = proof(f, cand, tw)
        if why:
            return cand, tw, why
    return None


def run_find(a):
    recs = [r for r in C.rows() if r['fields'].get('Stage') in C.LIVE_STAGES and not r['fields'].get('X')
            and not (r['fields'].get('X find note') or '').startswith(today()[:7])]
    recs = recs[:a.limit]
    print(f'PUBLIC: xfind {len(recs)} rows to look up')
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda r: find_one(r['fields']), recs))
    found, updates = 0, []
    for r, best in zip(recs, results):
        f = r['fields']
        if not best:
            updates.append((r['id'], {'X find note': f'{today()} no X account proven'}))
            print('NONE', f.get('Coach'))
            continue
        cand, tw, why = best
        recent = tw and (now().date() - dt.date.fromisoformat(tw[0]['at'][:10])).days <= 30
        note = f"{today()} @{cand['user']}: {why}" + ('' if recent else '; no own tweet in 30 days')
        fields = {'X': f"https://x.com/{cand['user']}", 'X find note': note[:250]}
        if recent:
            fields['X next touch'] = (now().date() + dt.timedelta(days=1)).isoformat()
            found += 1
        updates.append((r['id'], fields))
        print('FOUND', f.get('Coach'), note)
    if not a.dry_run:
        C.patch(updates)
    print(f'PUBLIC: xfind proven and active {found}')


# ---------- xread ----------

def x_due(f, days_ahead=0):
    nt = f.get('X next touch')
    return nt and nt <= (now().date() + dt.timedelta(days=days_ahead)).isoformat()


def run_xread(a):
    recs = [r for r in C.rows() if r['fields'].get('Stage') in C.LIVE_STAGES and x_handle(r['fields']) and x_due(r['fields'], 1)]
    recs = recs[:a.limit]
    print(f'PUBLIC: xread {len(recs)} rows')
    updates = []
    for r in recs:
        h = x_handle(r['fields'])
        try:
            tw = own_tweets(h, 3)
        except Exception as e:
            print('xread failed', h, str(e)[:100])
            continue
        updates.append((r['id'], {'X latest posts': json.dumps({'read_at': now().isoformat(timespec='minutes'),
                                                                 'posts': [{k: t[k] for k in ('href', 'at', 'text')} for t in tw]}, ensure_ascii=False)}))
        print('XREAD', h, len(tw))
    if not a.dry_run:
        C.patch(updates)
    print(f'PUBLIC: xread saved {len(updates) if not a.dry_run else 0}')


# ---------- caps ----------

def xstate():
    return load('x_circle', {}) or {}


def caps(day):
    st = xstate()
    start = st.get('start')
    days = (day - dt.date.fromisoformat(start)).days if start else 0
    for lim, lk, rp in RAMP:
        if days < lim:
            return lk, rp


def done_today(recs, day):
    lk = rp = 0
    for r in recs:
        for line in (r['fields'].get('X touch log') or '').splitlines():
            if line.startswith(day.isoformat()):
                lk += len(re.findall(r'(?<!already )\bliked\b', line))
                rp += len(re.findall(r'(?<!already )\breplied\b', line))
    return lk, rp


def run_share(left, hour):
    runs_left = max(1, sum(1 for h in SLOTS_UTC if h >= hour))
    return max(0, math.ceil(left / runs_left))


# ---------- browser ----------

def x_browser(p):
    from send import ua_for
    launch = {'headless': True, 'args': ['--disable-blink-features=AutomationControlled']}
    if os.environ.get('DM_PROXY'):
        launch['proxy'] = {'server': os.environ['DM_PROXY']}
    br = p.chromium.launch(**launch)
    enc = os.path.join(STATE, 'browser.enc')
    saved = json.loads(state_key().decrypt(open(enc, 'rb').read()))
    if not any(c['domain'].lstrip('.') in ('x.com', 'twitter.com') and c['name'] == 'auth_token' for c in saved.get('cookies', [])):
        br.close()
        raise C.NoLogin()
    ctx = br.new_context(user_agent=ua_for(br), viewport={'width': 1440, 'height': 900}, locale='en-US', storage_state=saved)

    def keep():
        with open(enc, 'wb') as fh:
            fh.write(state_key().encrypt(json.dumps(ctx.storage_state()).encode()))
    return br, ctx, keep


def pause(reason):
    st = xstate()
    st['paused'] = f'{now():%Y-%m-%d %H:%M} {reason}'
    save('x_circle', st)


def check_x(page):
    txt = page.inner_text('body')[:4000]
    if re.search(r'/i/flow/login|/account/access|/login', page.url) or 'Sign in to X' in txt or 'Log in to X' in txt:
        C.shot(page, 'xloggedout')
        pause('X logged out or access check: ' + page.url)
        raise C.Stop('X shows a login or access page')
    m = X_STOP.search(txt)
    if m:
        C.shot(page, 'xstop')
        pause('X warning: ' + m.group(0))
        raise C.Stop('X shows a warning: ' + m.group(0))


def label_active(text):
    """Notifications list newest first. Only the NEWEST label notice counts: on 25 Nov 2026 X said 'the temporary label
    has been removed' and the 17 Nov 'added a temporary label' notice is still further down the same list."""
    m = re.search(r"[^\n]{0,200}temporary label[^\n]{0,200}", text, re.I)
    return bool(m) and not re.search(r"removed|review complete|not found to contain spam", m.group(0), re.I)


def check_label(page):
    txt = page.inner_text('body')[:20000]
    if label_active(txt):
        C.shot(page, 'xlabel')
        pause('X reach label is on the account')
        raise C.Stop('X shows a reach label on the account')


def xgoto(page, url):
    C.goto(page, url, wait_time=False)
    try:
        page.wait_for_selector('article[data-testid="tweet"]', timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(2000)
    check_x(page)


def main_article(page, tid):
    """The focal tweet on a status page: the article whose own time link points at this status id."""
    arts = page.locator('article[data-testid="tweet"]')
    for i in range(arts.count()):
        a = arts.nth(i)
        if a.locator(f'a[href$="/status/{tid}"] time').count():
            return a
    return None


def tid_of(href):
    m = re.search(r'/status/(\d+)', href or '')
    return m.group(1) if m else None


def xlike(page, href):
    tid = tid_of(href)
    xgoto(page, 'https://x.com' + href)
    art = main_article(page, tid)
    if art is None:
        C.shot(page, 'xnoart')
        raise RuntimeError('tweet not found on its page')
    if art.locator('[data-testid="unlike"]').count():
        return 'already liked'
    art.locator('[data-testid="like"]').first.click()
    page.wait_for_timeout(2500)
    check_x(page)
    if art.locator('[data-testid="unlike"]').count():
        return 'liked'
    C.shot(page, 'xlikefail')
    raise RuntimeError('like did not register')


def my_reply_found(tid, text):
    key = C._norm(text[:40])
    try:
        res = api('tweet/replies', tweetId=tid)
        for t in res.get('tweets') or []:
            if (t.get('author') or {}).get('userName', '').lower() == ME and key in C._norm(t.get('text', '')):
                return True
    except Exception as e:
        print('reply lookup failed', str(e)[:80])
    return False


def my_reply_on_page(page, text):
    key = C._norm(text[:40])
    try:
        C.goto(page, f'https://x.com/{ME}/with_replies', wait_time=False)
        page.wait_for_timeout(5000)
        for _ in range(4):
            if key in C._norm(page.inner_text('body')):
                return True
            page.mouse.wheel(0, 2500)
            page.wait_for_timeout(1500)
    except Exception:
        pass
    return False


def xreply(page, href, text):
    tid = tid_of(href)
    if my_reply_found(tid, text):
        return 'already replied'
    xgoto(page, 'https://x.com' + href)
    art = main_article(page, tid)
    if art is None:
        C.shot(page, 'xnoart')
        raise RuntimeError('tweet not found on its page')
    art.locator('[data-testid="reply"]').first.click()
    box = page.locator('[role="dialog"] [data-testid="tweetTextarea_0"]').first
    box.wait_for(timeout=15000)
    box.click()
    page.wait_for_timeout(600)
    page.keyboard.type(text, delay=random.randint(35, 90))
    page.wait_for_timeout(1000)
    page.locator('[role="dialog"] [data-testid="tweetButton"]').first.click()
    page.wait_for_timeout(6000)
    check_x(page)
    for _ in range(3):
        if my_reply_found(tid, text) or my_reply_on_page(page, text):
            return 'replied'
        time.sleep(20)
    C.shot(page, 'xreplyfail')
    raise RuntimeError('reply not found after posting')


def post_too_old(act, day):
    try:
        at = dt.date.fromisoformat(str(act.get('at', ''))[:10])
    except ValueError:
        return True
    return (day - at).days > MAX_POST_AGE_DAYS


# ---------- xact ----------

def run_xact(a):
    from playwright.sync_api import sync_playwright
    st, day = xstate(), now().date()
    if st.get('paused'):
        print('PUBLIC: X is paused, nothing done (see x_circle state)')
        print('PAUSED', st['paused'])
        return
    every = C.rows()
    lk_cap, rp_cap = caps(day)
    lk_done, rp_done = done_today(every, day)
    lk_run = run_share(lk_cap - lk_done, now().hour)
    rp_run = run_share(rp_cap - rp_done, now().hour)
    recs = [r for r in every if r['fields'].get('X plan today') and r['fields'].get('Stage') in C.LIVE_STAGES]
    keep_recs, stale = [], []
    for r in recs:
        f = r['fields']
        try:
            made = json.loads(f['X plan today']).get('made', '')
        except Exception:
            made = ''
        if made == day.isoformat():
            keep_recs.append(r)
            continue
        print('STALE X plan dropped', x_handle(f), made or 'unknown')
        stale.append((r['id'], {'X plan today': '', 'X touch log': ((f.get('X touch log') or '') + '\n' + f'{day} stale plan from {made or "an earlier day"} dropped (cloud)').strip()}))
    if stale and not a.dry_run:
        C.patch(stale)
    random.shuffle(keep_recs)
    print(f'PUBLIC: xact {len(keep_recs)} plans, this run up to {lk_run} likes and {rp_run} replies (day caps {lk_cap}/{rp_cap}, done {lk_done}/{rp_done})')
    if a.dry_run or not keep_recs or (lk_run <= 0 and rp_run <= 0):
        for r in keep_recs:
            print('DRY xact', x_handle(r['fields']), r['fields']['X plan today'][:300])
        return
    if not st.get('start'):
        st['start'] = day.isoformat()
        save('x_circle', st)
    acted, pending = 0, []
    with sync_playwright() as p:
        br, ctx, keep = x_browser(p)
        page = ctx.new_page()
        try:
            C.goto(page, 'https://x.com/notifications', wait_time=False)
            try:  # 8 Dec 2026: a blank page through the phone link would pass the label check unseen
                page.wait_for_selector('[data-testid="cellInnerDiv"], input[name="text"], [data-testid="loginButton"]', timeout=45000)
            except Exception:
                pass
            page.wait_for_timeout(3000)
            check_x(page)
            if not page.locator('[data-testid="cellInnerDiv"]').count():
                C.shot(page, 'xblank')
                raise C.LinkDown('X notifications never loaded, label not checked, nothing done')
            check_label(page)  # a reach label shows in notifications (17 Nov 2026)
            for r in keep_recs:
                if lk_run <= 0 and rp_run <= 0:
                    break
                f, h = r['fields'], x_handle(r['fields'])
                plan = json.loads(f['X plan today'])
                lines, left = [], []
                for act in plan.get('actions', []):
                    kind = act.get('type')
                    if kind not in ('like', 'reply'):
                        continue  # follows never happen on X (Ayo 8 Dec)
                    if post_too_old(act, day):
                        lines.append(f"{kind} SKIPPED, post older than {MAX_POST_AGE_DAYS} days or undated: {act.get('href')}")
                        continue
                    if (kind == 'like' and lk_run <= 0) or (kind == 'reply' and rp_run <= 0):
                        left.append(act)  # over this run's share: a later run today does it
                        continue
                    try:
                        if kind == 'like':
                            res = xlike(page, act['href'])
                            lk_run -= res == 'liked'
                            lines.append(f"{res} {act['href']}")
                        else:
                            if not C.gate_ok(h, act.get('their', ''), act['text']):
                                lines.append(f"reply REFUSED by gate on {act['href']}")
                                continue
                            res = xreply(page, act['href'], act['text'])
                            rp_run -= res == 'replied'
                            lines.append(f"{res} on {act['href']}: '{act['text']}'")
                    except C.Stop:
                        raise
                    except Exception as e:
                        lines.append(f'FAILED {kind}: {str(e)[:120]}')
                    time.sleep(random.randint(25, 70))
                if not lines and left:
                    continue
                fields = {'X touch log': ((f.get('X touch log') or '') + '\n' + f'{day} ' + '; '.join(lines) + ' (cloud)').strip()}
                if left:
                    plan['actions'] = left
                    fields['X plan today'] = json.dumps(plan, ensure_ascii=False)
                else:
                    did = any(re.search(r'^(liked|replied)\b', l) for l in lines)
                    fields.update({'X plan today': '', 'X last touch': day.isoformat(),
                                   'X next touch': (day + dt.timedelta(days=int(plan.get('next_days', 3)))).isoformat(),
                                   'X touches': int(f.get('X touches') or 0) + (1 if did else 0)})
                pending.append((r['id'], fields))
                acted += 1
                print('XACT', h, lines, 'left for later' if left else '')
                time.sleep(random.randint(60, 180))
        finally:
            keep()
            br.close()
            if pending:
                C.patch(pending)  # one call per 10 rows, written even when the run stops early
            commit('x circle act')
    print(f'PUBLIC: xact acted on {acted}')


# ---------- Chrome route (Ayo 9 Dec 2026: "lets do chrome") ----------
# X refuses the hidden runner browser (403, 8 Dec), so likes and replies are done by Claude in the Studying Chrome
# profile during a session. xtodo hands over today's plans within the day caps; xdone writes the results back exactly
# like xact would (touch log, next touch, touches), marked (chrome). The cloud writer keeps planning every day.

def _todo_path(day):
    d = os.path.expanduser('~/.claude/skills/x-engage/runs')
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f'circle-todo-{day}.json')


def x_gate_ok(handle, their, reply):
    """reply_gate.py with platform x (22 words, 170 characters)."""
    import subprocess, tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh:
        json.dump([{'platform': 'x', 'who': handle, 'their': their, 'reply': reply, 'question_reason': ''}], fh)
    res = subprocess.run([sys.executable, os.path.join(HERE, 'reply_gate.py'), fh.name], capture_output=True, text=True)
    return res.returncode == 0, res.stdout.strip()[-300:]


def run_xtodo(a):
    st, day = xstate(), now().date()
    if st.get('paused'):
        print('X is PAUSED, do nothing:', st['paused'])
        sys.exit(3)
    every = C.rows()
    lk_cap, rp_cap = caps(day)
    lk_done, rp_done = done_today(every, day)
    lk_left, rp_left = max(0, lk_cap - lk_done), max(0, rp_cap - rp_done)
    stale, todo = [], []
    for r in every:
        f = r['fields']
        if not f.get('X plan today') or f.get('Stage') not in C.LIVE_STAGES:
            continue
        try:
            plan = json.loads(f['X plan today'])
        except Exception:
            plan = {}
        made = plan.get('made', '')
        if made != day.isoformat():
            stale.append((r['id'], {'X plan today': '', 'X touch log': ((f.get('X touch log') or '') + '\n' + f'{day} stale plan from {made or "an earlier day"} dropped (chrome)').strip()}))
            continue
        acts = []
        for act in plan.get('actions', []):
            kind = act.get('type')
            if kind not in ('like', 'reply'):
                continue  # never follows on X (Ayo 8 Dec)
            if post_too_old(act, day):
                acts.append({**act, 'do': False, 'why': f'older than {MAX_POST_AGE_DAYS} days or undated'})
                continue
            if kind == 'reply':
                ok, out = x_gate_ok(x_handle(f), act.get('their', ''), act.get('text', ''))
                if not ok:
                    acts.append({**act, 'do': False, 'why': 'gate refused: ' + out})
                    continue
            acts.append({**act, 'do': True})
        todo.append({'id': r['id'], 'handle': x_handle(f), 'name': f.get('Name', ''), 'actions': acts})
    if stale and not a.dry_run:
        C.patch(stale)
    random.shuffle(todo)
    out = {'day': day.isoformat(), 'caps': [lk_cap, rp_cap], 'done': [lk_done, rp_done], 'left': [lk_left, rp_left], 'people': todo}
    path = _todo_path(day)
    with open(path, 'w') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    n_lk = sum(1 for p in todo for x in p['actions'] if x['do'] and x['type'] == 'like')
    n_rp = sum(1 for p in todo for x in p['actions'] if x['do'] and x['type'] == 'reply')
    print(f'xtodo {day}: {len(todo)} people, planned {n_lk} likes / {n_rp} replies; day caps {lk_cap}/{rp_cap}, done {lk_done}/{rp_done}, '
          f'left {lk_left}/{rp_left}; stale dropped {len(stale)}{" (dry run, not saved)" if a.dry_run else ""}')
    print('TODO FILE', path)


def run_xdone(a):
    """--results file: [{"id": rec, "results": [{"href", "type", "result", "text"?}]}]; result is liked / already liked /
    replied / skipped <why> / failed <why> / later (not tried, stays in the plan)."""
    day = now().date()
    res = json.load(open(a.results))
    by_id = {r['id']: r for r in C.rows()}
    pending, did_any = [], False
    for item in res:
        r = by_id.get(item['id'])
        if not r:
            print('unknown record', item['id'])
            continue
        f = r['fields']
        try:
            plan = json.loads(f.get('X plan today') or '{}')
        except Exception:
            plan = {}
        lines, left = [], []
        for x in item['results']:
            kind, out = x['type'], x['result']
            if out == 'later':
                left.append(next((p for p in plan.get('actions', []) if p.get('href') == x['href'] and p.get('type') == kind), x))
            elif out == 'replied':
                lines.append(f"replied on {x['href']}: '{x.get('text', '')}'")
            elif out in ('liked', 'already liked'):
                lines.append(f"{out} {x['href']}")
            else:
                lines.append(f"{kind} {out}: {x['href']}")
        fields = {}
        if lines:
            fields['X touch log'] = ((f.get('X touch log') or '') + '\n' + f'{day} ' + '; '.join(lines) + ' (chrome)').strip()
        did = any(re.match(r'(liked|replied)\b', l) for l in lines)
        did_any |= did
        if left:
            plan['actions'] = left
            fields['X plan today'] = json.dumps(plan, ensure_ascii=False)
        else:
            fields.update({'X plan today': '', 'X last touch': day.isoformat(),
                           'X next touch': (day + dt.timedelta(days=int(plan.get('next_days', 3)))).isoformat(),
                           'X touches': int(f.get('X touches') or 0) + (1 if did else 0)})
        pending.append((r['id'], fields))
        print('XDONE', x_handle(f), lines, f'{len(left)} left for later' if left else '')
    if a.dry_run:
        print('dry run, nothing saved')
        return
    C.patch(pending)
    st = xstate()
    if did_any and not st.get('start'):
        st['start'] = day.isoformat()  # week 1 of the ramp starts on the first real like or reply
        save('x_circle', st)
        root = os.path.dirname(HERE)
        import subprocess
        subprocess.run(['git', 'add', 'state/x_circle.enc'], cwd=root, check=True)
        subprocess.run(['git', 'commit', '-q', '-m', 'state update', '--', 'state/x_circle.enc'], cwd=root, check=True)
        subprocess.run(['git', 'pull', '-q', '--rebase', '--autostash'], cwd=root)
        subprocess.run(['git', 'push', '-q'], cwd=root, check=True)
    print(f'xdone saved {len(pending)} rows')


# ---------- xcheck ----------

def run_xcheck(a):
    from playwright.sync_api import sync_playwright
    day = a.day or now().date().isoformat()
    recs = [r for r in C.rows() if any(l.startswith(day) for l in (r['fields'].get('X touch log') or '').splitlines())]
    print(f'PUBLIC: xcheck {len(recs)} rows touched on X {day}')
    ok = bad = 0
    report = []
    with sync_playwright() as p:
        br, ctx, keep = x_browser(p)
        page = ctx.new_page()
        try:
            for r in recs:
                for line in (r['fields'].get('X touch log') or '').splitlines():
                    if not line.startswith(day):
                        continue
                    for href in re.findall(r'\bliked (/\S+/status/\d+)', line):
                        tid = tid_of(href)
                        xgoto(page, 'https://x.com' + href)
                        art = main_article(page, tid)
                        good = bool(art is not None and art.locator('[data-testid="unlike"]').count())
                        ok, bad = ok + good, bad + (not good)
                        report.append(('PASS' if good else 'MISMATCH') + f' like {href}')
                    for href, text in re.findall(r"\breplied on (/\S+/status/\d+): '(.+?)'", line):
                        good = my_reply_found(tid_of(href), text) or my_reply_on_page(page, text)
                        ok, bad = ok + good, bad + (not good)
                        report.append(('PASS' if good else 'MISMATCH') + f' reply {href}')
        finally:
            keep()
            br.close()
            commit('x circle check')
    for l in report:
        print(l)
    print(f'PUBLIC: xcheck {ok} pass, {bad} mismatch')
    if bad:
        raise SystemExit(1)


# ---------- xintake: new people found on X (Ayo 8 Dec: "Same people, both apps" = circle rows + new X people, same rules) ----------

US_STATES = ("alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|"
             "indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|"
             "nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|"
             "pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|"
             "wisconsin|wyoming|nyc|los angeles|chicago|houston|dallas|austin|atlanta|miami|boston|seattle|denver|phoenix|"
             "san francisco|san diego|philadelphia|detroit|nashville|charlotte|minneapolis|portland|tampa|orlando|las vegas")
US_ABBR = r"\b(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b"
EU = ("united kingdom|\\buk\\b|england|scotland|wales|northern ireland|london|manchester|birmingham|leeds|glasgow|edinburgh|bristol|"
      "ireland|dublin|germany|berlin|munich|hamburg|france|paris|netherlands|amsterdam|rotterdam|belgium|brussels|luxembourg|spain|"
      "madrid|barcelona|portugal|lisbon|italy|milan|rome|switzerland|zurich|geneva|austria|vienna|denmark|copenhagen|sweden|"
      "stockholm|norway|oslo|finland|helsinki|iceland|poland|warsaw|czech|prague|slovakia|hungary|budapest|slovenia|croatia|"
      "greece|athens|malta|cyprus|estonia|latvia|lithuania|romania|bulgaria")
LOC_BAD = re.compile(r"\bindia\b|pakistan|bangladesh|nigeria|lagos|abuja|kenya|nairobi|ghana|accra|philippines|manila|dubai|uae|"
                     r"karachi|lahore|delhi|mumbai|bangalore|dhaka", re.I)


def place_ok(loc):
    """Self stated X location, US first then UK/Europe (Threads uses 'Based in'; X has only this field). Empty = not proven."""
    loc = (loc or '').strip()
    if not loc or LOC_BAD.search(loc):
        return False
    return bool(re.search(r"\b(usa|u\.s\.a?\.?|united states|america)\b|" + US_STATES, loc, re.I) or re.search(US_ABBR, loc)
                or re.search(EU, loc, re.I))


X_KINDS = ['dentist', 'med spa', 'salon', 'law firm', 'realtor', 'CPA', 'HVAC', 'plumber', 'roofing', 'cleaning company',
           'marketing agency', 'chiropractor', 'insurance agency', 'mortgage broker', 'landscaping', 'bookkeeper', 'interior designer',
           'photographer', 'staffing agency', 'dental office']
X_PLACES = ['Texas', 'Florida', 'California', 'New York', 'Chicago', 'Atlanta', 'Arizona', 'Ohio', 'North Carolina',
            'Colorado', 'London', 'Manchester', 'UK', 'Dublin', 'Seattle', 'Boston', 'Denver', 'Nashville']


def x_owner(text):
    """17 Dec 2026 (Ayo): X takes small business owners only, never coaches. Returns 'owner' or ''."""
    import intake as I
    if re.search(r"\b(coach|coaching|coaches)\b", text, re.I):
        return ''
    return 'owner' if I.fits(text) == 'owner' else ''


def run_xintake(a):
    import intake as I
    st = xstate()
    every = C.rows()
    have_x = {(x_handle(r['fields']) or '').lower() for r in every}
    have_site = {host(r['fields'].get('Website')) for r in every} - {'', 'linktr.ee'}
    have_name = {re.sub(r'\W+', ' ', r['fields'].get('Coach', '').lower()).strip() for r in every}
    seen = st.get('seen', {})
    k = st.get('term_i', 0)
    # 17 Dec 2026 (Ayo: X follows LinkedIn, all small business owners, no coaches): owner terms only on X.
    # Same day: the fixed terms ran dry (0 added 15 to 17 Dec, every result already seen), so each owner kind is paired
    # with a US/UK place too; the place in the query also helps the location check.
    XT = [f'{k} {p}' for p in X_PLACES for k in X_KINDS] + [t for t in I.TERMS if 'coach' not in t.lower()]  # short trade + place first: long phrases return 0
    terms = [XT[(k + i) % len(XT)] for i in range(4)]
    print(f'PUBLIC: xintake terms {len(terms)}, want up to {a.limit}')
    added, kinds, reasons = [], {}, {}

    def why(r):
        reasons[r] = reasons.get(r, 0) + 1
    for term in terms:
        if len(added) >= a.limit:
            break
        try:
            users = api('user/search', query=term).get('users') or []
            # 17 Dec 2026: user/search sometimes returns ids only (handle, name, bio empty), which emptied the finder 15 to 17 Dec.
            # Fill those from user/batch_info_by_ids, mapped to the search field names.
            bare = [u for u in users if u.get('id') and not (u.get('screen_name') or u.get('username'))]
            if bare:
                try:
                    full = {str(x.get('id')): x for x in (api('user/batch_info_by_ids', userIds=','.join(str(u['id']) for u in bare)).get('users') or [])}
                except Exception as e:
                    full = {}
                    print('PUBLIC: xintake id lookup failed', str(e)[:80])
                for u in bare:
                    x = full.get(str(u['id']))
                    if x:
                        u.update({'screen_name': x.get('userName'), 'name': x.get('name'), 'description': x.get('description'),
                                  'location': x.get('location'), 'followers_count': x.get('followers')})
                print('PUBLIC: xintake filled', sum(1 for u in bare if u.get('screen_name')), 'of', len(bare), 'id only results')
            print('PUBLIC: xintake term', repr(term), 'gave', len(users), 'first', [(u.get('screen_name') or u.get('username') or u.get('userName') or '?') for u in users[:3]])
        except Exception as e:
            print('search failed', term, str(e)[:80])
            continue
        for u in users:
            if len(added) >= a.limit:
                break
            un = u.get('screen_name') or u.get('username') or u.get('userName') or ''
            if not un:
                why('no handle ' + ','.join(sorted(u.keys()))[:120])
                continue
            if un.lower() in have_x or un.lower() == ME:
                why('known (in circle)')
                continue
            if un.lower() in seen:
                why('known (seen before)')
                continue
            seen[un.lower()] = today()
            bio = (u.get('description') or '').replace('\n', ' ')
            kind = x_owner(bio + ' | ' + (u.get('name') or ''))
            if not kind:
                why('type'); continue
            if not place_ok(u.get('location')):
                why('place'); continue
            fl = int(u.get('followers_count') or 0)
            if fl < 30 or fl > 100000:
                why('size'); continue
            try:
                site, full_bio = profile_site(un)
            except Exception:
                why('profile failed'); continue
            if not site or I.SKIP_HOSTS.search(site) or 't.co/' in site:
                why('no own site'); continue
            bio = (full_bio or bio).replace('\n', ' ')
            kind = x_owner(bio + ' | ' + (u.get('name') or ''))
            if not kind:
                why('type'); continue
            hs = host(site)
            name = re.sub(r'\W+', ' ', (u.get('name') or '').lower()).strip()
            if hs in have_site or name in have_name:
                why('already in circle'); continue
            both = bio + ' | ' + (u.get('name') or '')  # X names often carry the title ('Danny | Marketing Agency Owner')
            typ = I.coach_type(both) if kind == 'coach' else I.owner_type(both)
            if kinds.get(typ, 0) >= I.TYPE_CAP:
                why('type cap'); continue
            try:
                tw = own_tweets(un)
            except Exception:
                why('tweets failed'); continue
            if not tw or (now().date() - dt.date.fromisoformat(tw[0]['at'][:10])).days > 14:
                why('no own tweet in 14 days'); continue
            kinds[typ] = kinds.get(typ, 0) + 1
            have_site.add(hs); have_name.add(name)
            clean = re.split(r'\s+[|\-–—]\s+', (u.get('name') or un).strip())[0].strip() or un  # 'Jon Dwoskin - Business Coach' -> 'Jon Dwoskin'
            added.append({'Coach': clean[:80], 'Stage': 'Warming', 'Coach type': typ,
                          'X': f'https://x.com/{un}', 'Website': site.split('?')[0], 'Location': (u.get('location') or '')[:80],
                          'What they sell': bio[:500], 'Source': f'X search: {term}', 'Started': today(),
                          'Notes': f'{today()} found on X (search "{term}"): bio says {kind}; own site {hs} (small business proof); '
                                   f'X location "{u.get("location")}"; {fl} followers; newest own tweet {tw[0]["at"][:10]}. X only: no Threads yet.',
                          'X find note': f'{today()} found on X search', 'X next touch': (now().date() + dt.timedelta(days=1)).isoformat(),
                          'X latest posts': json.dumps({'read_at': now().isoformat(timespec='minutes'),
                                                        'posts': [{k2: t[k2] for k2 in ('href', 'at', 'text')} for t in tw[:3]]}, ensure_ascii=False)})
            print('ADD', un, typ, hs, u.get('location'))
    print('PUBLIC: xintake looked at', sum(reasons.values()) + len(added), json.dumps(dict(reasons, ADDED=len(added))))
    if a.dry_run:
        print(f'PUBLIC: xintake added 0 (dry run, {len(added)} would be added)')
        return
    for i in range(0, len(added), 10):
        C._at('POST', C.table_path(), {'records': [{'fields': f} for f in added[i:i + 10]], 'typecast': True})
    st['seen'], st['term_i'] = seen, (k + len(terms)) % len(XT)
    save('x_circle', st)
    commit('x circle intake')
    print(f'PUBLIC: xintake added {len(added)}')


def run_xlogin(a):
    """Read only (8 Dec 2026): proves the saved X login opens through the phone link, with no warning or label."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br, ctx, keep = x_browser(p)
        page = ctx.new_page()
        fails, errs = {}, []
        page.on('requestfailed', lambda r: fails.__setitem__(host(r.url) + ' ' + (r.failure or ''), fails.get(host(r.url) + ' ' + (r.failure or ''), 0) + 1))
        page.on('console', lambda m: errs.append(m.text[:200]) if m.type == 'error' else None)
        page.on('response', lambda r: errs.append(f'HTTP {r.status} {r.url[:120]}') if r.status >= 400 else None)
        try:
            C.goto(page, 'https://x.com/notifications', wait_time=False)
            try:  # 8 Dec 2026: 6 s gave a blank white page through the phone link (DERP relay ~300 ms)
                page.wait_for_selector('[data-testid="SideNav_AccountSwitcher_Button"], input[name="text"], [data-testid="loginButton"]', timeout=45000)
            except Exception:
                pass
            page.wait_for_timeout(4000)
            check_x(page)
            check_label(page)
            sw = page.locator('[data-testid="SideNav_AccountSwitcher_Button"]')
            who = sw.first.inner_text().replace('\n', ' ') if sw.count() else ''
            print('PUBLIC: xlogin ' + ('OK, signed in as ' + re.sub(r'.*(@\w+).*', r'\1', who) if '@' in who else 'UNSURE, no account button found'))
            C.shot(page, 'xlogin')
            print('DIAG url', page.url, '| title', page.title(), '| html', len(page.content()), '| ua', page.evaluate('navigator.userAgent'), '| webdriver', page.evaluate('navigator.webdriver'))
            print('DIAG failed', json.dumps(fails)[:1500])
            print('DIAG errors', json.dumps(errs[:25])[:3000])
            print('DIAG body', page.inner_text('body')[:500].replace('\n', ' '))
            try:
                print('DIAG ip', page.request.get('https://api.ipify.org?format=json', timeout=30000).text()[:80])
            except Exception as e:
                print('DIAG ip failed', str(e)[:150])
            print('DIAG proxy env', bool(os.environ.get('DM_PROXY')))
            for label, opts in (('shell-loggedout', {'headless': True}), ('newheadless-loggedout', {'headless': True, 'channel': 'chromium'})):
                try:
                    o = dict(opts, args=['--disable-blink-features=AutomationControlled'])
                    if os.environ.get('DM_PROXY'):
                        o['proxy'] = {'server': os.environ['DM_PROXY']}
                    b2 = p.chromium.launch(**o)
                    pg = b2.new_page()
                    rs = pg.goto('https://x.com/explore', timeout=60000)
                    pg.wait_for_timeout(4000)
                    print('DIAG', label, rs.status if rs else None, len(pg.content()), pg.evaluate('navigator.userAgent')[:120])
                    b2.close()
                except Exception as e:
                    print('DIAG', label, 'failed', str(e)[:200])
            keep()
        finally:
            br.close()
    if not a.dry_run:
        commit('x login check')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('job', choices=['xfind', 'xintake', 'xread', 'xact', 'xcheck', 'xlogin', 'xtodo', 'xdone'])
    ap.add_argument('--results', default='')
    ap.add_argument('--limit', type=int, default=60)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--day', default='')
    a = ap.parse_args()
    try:
        {'xfind': run_find, 'xintake': run_xintake, 'xread': run_xread, 'xact': run_xact, 'xcheck': run_xcheck, 'xlogin': run_xlogin, 'xtodo': run_xtodo, 'xdone': run_xdone}[a.job](a)
    except C.NoLogin:
        print('PUBLIC: no X login in the runner browser yet (run login_once.py and log into X)')
        sys.exit(5)
    except C.Stop as e:
        print('STOP', e)
        sys.exit(3)
    except C.LinkDown as e:
        print('LINK DOWN', e)
        sys.exit(4)


if __name__ == '__main__':
    main()
