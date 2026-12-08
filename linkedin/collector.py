"""LinkedIn collector (8 Dec 2026). Runs on the runner through the phone, before the writer.
For every active coach with a message due in the next 2 days it reads, and only reads:
  1. their profile top card and About,
  2. their newest posts (recent activity, about 15),
  3. the last messages of our thread.
If THEY wrote last, it is a reply: the sequence stops waiting for a timer (reply_pending, due today)
and Ayo gets ONE email per reply. Everything goes to the Outbox page (/m/li/context) for the writer.
Likes, clicks and sends nothing. Public log: PUBLIC: counts only."""
import datetime as dt, hashlib, json, os, random, re, sys, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
sys.path.insert(0, HERE)
from send import ua_for  # noqa: E402
from common import state_key, save, commit, email, run_link  # noqa: E402
from login_once import CONTEXT, ENC  # noqa: E402
from check import guard, shot  # noqa: E402
from sender import _page, norm, LAGOS  # noqa: E402
import tracker  # noqa: E402


def posts_of(page, slug):
    page.goto(f'https://www.linkedin.com/in/{slug}/recent-activity/all/', wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(6, 10))
    guard(page, 'activity')
    for _ in range(6):
        page.mouse.wheel(0, random.randint(900, 1500))
        time.sleep(random.uniform(2, 4))
    out = page.evaluate("""() => {
      const seen = new Set(), res = [];
      for (const el of document.querySelectorAll('[data-urn^="urn:li:activity:"]')) {
        const urn = el.getAttribute('data-urn'); if (seen.has(urn)) continue; seen.add(urn);
        const tx = el.querySelector('.update-components-text, .feed-shared-update-v2__description, .feed-shared-inline-show-more-text');
        const head = el.querySelector('.update-components-header, .update-components-actor__sub-description');
        const t = (tx ? tx.innerText : '').trim();
        const by = (el.querySelector('.update-components-actor__title') || {}).innerText || '';
        const when = (el.querySelector('.update-components-actor__sub-description') || {}).innerText || '';
        res.push({ urn, text: t.slice(0, 900), by: by.trim().split('\\n')[0].slice(0, 80), when: when.trim().split('\\n')[0].slice(0, 40),
                   reshare: !!(head && /reposted|commented|liked/i.test(head.innerText || '')) });
      }
      return res;
    }""")
    got = [dict(p, url=f"https://www.linkedin.com/feed/update/{p['urn']}/") for p in out if p['text']][:15]
    if got:
        return got
    # Fallback when LinkedIn changes its class names: the visible text of the activity page, plus the post links in the page.
    html = page.content()
    urns = list(dict.fromkeys(re.findall(r'urn:li:(?:activity|ugcPost|share):\d+', html)))[:20]
    raw = page.evaluate("() => { const m = document.querySelector('main'); return m ? m.innerText : document.body.innerText; }")
    print('posts fallback: urns', len(urns), 'text', len(raw), 'data-urn', html.count('data-urn'), 'feed-shared', html.count('feed-shared-update'))
    shot(page, 'activity-' + slug[:12])
    return [{'urn': 'page', 'url': f'https://www.linkedin.com/in/{slug}/recent-activity/all/', 'text': raw[:12000], 'by': 'activity page text', 'when': '', 'reshare': False,
             'post_links': [f'https://www.linkedin.com/feed/update/{u}/' for u in urns]}]


def profile_of(page, slug):
    page.goto(f'https://www.linkedin.com/in/{slug}/', wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(6, 10))
    guard(page, 'profile')
    for _ in range(random.randint(2, 3)):
        page.mouse.wheel(0, random.randint(300, 700))
        time.sleep(random.uniform(2, 4))
    txt = page.evaluate("""() => { const m = document.querySelector('main'); return m ? m.innerText : ''; }""")
    return norm(txt)[:2500]


TOOLS = ['mailchimp', 'convertkit', 'kit.com', 'calendly', 'acuityscheduling', 'hubspot', 'typeform', 'kajabi', 'squarespace', 'wix', 'wordpress',
         'shopify', 'zoom.us', 'tidycal', 'thinkific', 'teachable', 'podia', 'flodesk', 'activecampaign', 'mailerlite', 'jotform', 'google.com/forms', 'stripe', 'paypal']


def site_of(page, slug, extra=''):
    """Their website (from the contact info box), its text, the tools in its source, and the mail host. Read only.
    The site and DNS are fetched straight from the runner, not through the phone: they are not LinkedIn."""
    import urllib.request
    page.goto(f'https://www.linkedin.com/in/{slug}/overlay/contact-info/', wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(4, 7))
    guard(page, 'contact')
    import urllib.parse
    raw = page.evaluate("""() => [...document.querySelectorAll('a[href^="http"]')].map(a => a.href)""")
    links = []
    for h in raw + [u for u in re.findall(r'(?:https?://|www\.)[^\s)\]"<>]+', extra or '')]:
        if '/redir/' in h or 'safety/go' in h:  # LinkedIn wraps outside links: take the real address
            q = urllib.parse.parse_qs(urllib.parse.urlparse(h).query)
            h = (q.get('url') or q.get('target') or [''])[0]
        if h and not re.search(r'linkedin\.com|lnkd\.in|licdn|microsoft\.com|bing\.com|calendly\.com|youtube\.com|youtu\.be|instagram\.com|facebook\.com|twitter\.com|x\.com/|tiktok\.com', h):
            links.append(h.rstrip('.,'))
    links = list(dict.fromkeys(links))[:3]
    print('site links found', len(links), 'raw anchors', len(raw))
    if not links:
        return {}
    url = links[0] if re.match(r'https?://', links[0]) else 'https://' + links[0].lstrip('/')
    out = {'url': url, 'other_links': links[1:]}
    try:
        req = urllib.request.Request(url, headers={'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36'})
        html = urllib.request.urlopen(req, timeout=25).read(2_000_000).decode('utf-8', 'ignore')
        low = html.lower()
        out['tools'] = [x for x in TOOLS if x in low]
        txt = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html, flags=re.S | re.I)
        out['text'] = norm(re.sub(r'<[^>]+>', ' ', txt))[:4000]
    except Exception as e:
        out['error'] = str(e)[:120]
    try:
        dom = re.sub(r'^www\.', '', re.match(r'https?://([^/]+)', url).group(1))
        mx = json.loads(urllib.request.urlopen(f'https://dns.google/resolve?name={dom}&type=MX', timeout=15).read())
        out['mx'] = [a.get('data', '') for a in mx.get('Answer', [])][:3]
    except Exception:
        pass
    return out


def thread_of(page, thread):
    page.goto(f'https://www.linkedin.com/messaging/thread/{thread}/', wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(6, 10))
    guard(page, 'thread')
    return page.evaluate("""() => [...document.querySelectorAll('li.msg-s-message-list__event')].slice(-8).map(li => ({
        who: li.querySelector('.msg-s-event-listitem--other') ? 'them' : 'me',
        text: (li.querySelector('.msg-s-event-listitem__body') || li).innerText.trim().slice(0, 1200) }))""")


def main():
    data = tracker.rows()
    today = dt.datetime.now(LAGOS).date()
    soon = (today + dt.timedelta(days=2)).isoformat()
    todo = [s for s, p in data['people'].items() if p['status'] in ('active', 'paused')
            and (p.get('reply_pending') or (p.get('due') and p['due'] <= soon) or p['status'] == 'paused')]
    print(f'PUBLIC: collecting for {len(todo)} coach(es)')
    if not todo:
        return 0
    saved = json.loads(state_key().decrypt(open(ENC, 'rb').read()))
    launch = {'headless': True, 'args': ['--disable-blink-features=AutomationControlled']}
    if os.environ.get('DM_PROXY'):
        launch['proxy'] = {'server': os.environ['DM_PROXY']}
    people, replies, changed = {}, 0, False
    with sync_playwright() as pw:
        br = pw.chromium.launch(**launch)
        ctx = br.new_context(user_agent=ua_for(br), storage_state=saved, **CONTEXT)
        page = ctx.new_page()
        page.goto('https://www.linkedin.com/feed/', wait_until='domcontentloaded', timeout=90000)
        time.sleep(random.uniform(5, 9))
        guard(page, 'feed')
        random.shuffle(todo)
        for i, slug in enumerate(todo):
            p = data['people'][slug]
            if i:
                time.sleep(random.uniform(20, 60))
            rec = {'name': p['name'], 'next_stage': p['stage'] + 1, 'due': p.get('due'), 'note': p.get('note', ''), 'profile_url': f'https://www.linkedin.com/in/{slug}/'}
            try:
                rec['thread'] = thread_of(page, p['thread']) if p.get('thread') else []
                rec['profile'] = profile_of(page, slug)
                rec['posts'] = posts_of(page, slug)
                rec['site'] = site_of(page, slug, rec.get('profile', ''))
            except SystemExit:
                raise
            except Exception as e:
                print(slug, 'read error', str(e).splitlines()[0][:150])
                rec.setdefault('thread', [])
                rec.setdefault('posts', [])
            th = rec['thread']
            if th and th[-1]['who'] == 'them':
                h = hashlib.sha1(th[-1]['text'].encode()).hexdigest()[:12]
                if p.get('last_reply_seen') != h:
                    p.update(last_reply_seen=h, replied=True, reply_pending=True, status='active', due=today.isoformat())
                    changed = True
                    replies += 1
                    email(f"LinkedIn reply from {p['name']}",
                          f"{p['name']} replied to you on LinkedIn:\n\n\"{th[-1]['text'][:600]}\"\n\nTheir follow ups stop. An answer is being drafted for you on your LinkedIn page; nothing goes out until you approve it. Run: {run_link()}")
            rec['reply_pending'] = bool(p.get('reply_pending'))
            rec['stage_sent'] = p['stage']
            people[slug] = rec
            print(slug, 'posts', len(rec['posts']), 'thread', len(th), 'reply_pending', rec['reply_pending'])
        br.close()
    if changed:
        save(tracker.NAME, data)
        commit('linkedin replies seen')
    r = _page('POST', '/m/li/context', {'people': people})
    n_posts = sum(len(v['posts']) for v in people.values())
    print(f"PUBLIC: read {len(people)} coach(es), {n_posts} posts, {replies} new repl(y/ies), page {'OK' if r and r.get('ok') else 'NOT reached'}")
    return 0 if r and r.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
