"""LinkedIn sender (8 Dec 2026). Sends ONLY texts Ayo approved, which sit in the encrypted outbox
(state/linkedin_outbox.enc: {slug: {stage, text, approved}}). Rules:
  1. US weekday hours only: Mon to Fri, 15:00 to 23:00 Lagos (unless --force).
  2. Per person: open their profile, scroll, pause, then the thread. If THEY wrote last, nothing is
     sent: the sequence pauses and Ayo gets an email.
  3. Types like a person (Shift+Enter for new lines), clicks Send, reads the message back.
  4. Marks the attempt and pushes it BEFORE clicking Send, so a crash can never send twice.
  5. Waits 4 to 11 minutes between people. Any login or check page stops the whole day.
--dry-run does everything except typing and sending."""
import argparse, datetime as dt, json, os, random, re, sys, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
sys.path.insert(0, HERE)
from send import ua_for  # noqa: E402
from common import state_key, load, save, commit, email, run_link  # noqa: E402
from login_once import CONTEXT, ENC  # noqa: E402
from check import guard, shot  # noqa: E402
import tracker  # noqa: E402

LAGOS = dt.timezone(dt.timedelta(hours=1))
OUT = 'linkedin_outbox'


def in_window():
    t = dt.datetime.now(LAGOS)
    return t.weekday() < 5 and 15 <= t.hour < 23


def norm(s):
    return re.sub(r'\s+', ' ', s or '').strip()


def human_type(page, text):
    lines = text.split('\n')
    for i, line in enumerate(lines):
        for ch in line:
            page.keyboard.type(ch)
            time.sleep(random.uniform(0.03, 0.14) + (random.uniform(0.2, 0.6) if ch in '.,?' else 0))
        if i < len(lines) - 1:
            page.keyboard.press('Shift+Enter')
            time.sleep(random.uniform(0.2, 0.5))


def last_item(page):
    items = page.locator('li.msg-s-message-list__event')
    n = items.count()
    if not n:
        return None, ''
    li = items.nth(n - 1)
    other = li.locator('.msg-s-event-listitem--other').count() > 0
    return ('them' if other else 'me'), norm(li.inner_text())


def first_message(page, slug, item, person, dry):
    """Message 1 to a new connection: no thread yet. Open the Message box from the profile's OWN top card
    (never a button searched across the whole page), prove the box is for this person, type, send, read back."""
    page.mouse.wheel(0, -5000)
    time.sleep(random.uniform(2, 4))
    first = person['name'].split()[0].lower()
    # The top card: climb from the heading that holds THEIR name to the nearest block that has a Message
    # button, so a Message button in "More profiles for you" can never be picked.
    found = page.evaluate("""(first) => {
      document.querySelectorAll('[data-li-msg]').forEach(e => e.removeAttribute('data-li-msg'));
      const root = document.querySelector('main') || document.body;
      const heads = [...root.querySelectorAll('h1, h2, h3, p, span, a, div')].filter(h => h.children.length <= 3 && (h.innerText || '').trim().toLowerCase().startsWith(first) && (h.innerText || '').trim().length < 60);
      for (const h of heads) {
        let el = h;
        for (let i = 0; i < 8 && el; i++, el = el.parentElement) {
          const b = [...el.querySelectorAll('button, a')].find(x => /^\\s*Message\\s*$/.test(x.innerText || '') || /^Message\\b/i.test(x.getAttribute('aria-label') || ''));
          if (b) { b.setAttribute('data-li-msg', '1'); return true; }
        }
      }
      return false;
    }""", first)
    btn = page.locator('[data-li-msg="1"]').first
    if not found or not btn.count():
        shot(page, 'nomsgbtn-' + slug[:12])
        print('debug nobutton:', page.evaluate("""(first) => JSON.stringify({
          main: !!document.querySelector('main'),
          heads: [...document.querySelectorAll('h1,h2,h3')].slice(0, 8).map(h => h.tagName + ':' + (h.innerText || '').trim().slice(0, 40)),
          name: [...document.querySelectorAll('*')].filter(e => e.children.length <= 3 && (e.innerText || '').trim().toLowerCase().startsWith(first) && (e.innerText || '').trim().length < 60).slice(0, 5).map(e => e.tagName + '.' + (e.className || '').toString().slice(0, 40)),
          msg: [...document.querySelectorAll('button, a, [role=button]')].filter(x => /message/i.test((x.innerText || '') + (x.getAttribute('aria-label') || ''))).slice(0, 8).map(x => x.tagName + '|' + (x.innerText || '').trim().slice(0, 30) + '|' + (x.getAttribute('aria-label') || '').slice(0, 40) + '|' + (x.getAttribute('href') || '').slice(0, 60))
        })""", first))
        return 'nobutton'
    btn.click()
    time.sleep(random.uniform(4, 7))
    box = page.locator('.msg-overlay-conversation-bubble').filter(has=page.locator('div.msg-form__contenteditable')).last
    if not box.count():
        shot(page, 'nobox-' + slug[:12])
        return 'nobox'
    head = norm(box.locator('header, .msg-overlay-bubble-header').first.inner_text()).lower()
    if first not in head:
        shot(page, 'wrongbox-' + slug[:12])
        print('box header does not name the person')
        return 'wrongbox'
    others = box.locator('.msg-s-event-listitem--other').count()
    if others:
        return 'replied'
    if dry:
        shot(page, 'dry-' + slug[:12])
        try:
            box.locator('button[data-control-name="overlay.close_conversation_window"], button:has(svg[data-test-icon="close-small"])').last.click()
        except Exception:
            page.keyboard.press('Escape')
        return 'dry'
    box.locator('div.msg-form__contenteditable').first.click()
    time.sleep(random.uniform(1, 3))
    human_type(page, item['text'])
    time.sleep(random.uniform(2, 5))
    out = load(OUT, {})
    out[slug]['attempted'] = dt.datetime.now(LAGOS).isoformat()
    save(OUT, out)
    commit('linkedin attempt ' + slug)
    box.locator('button.msg-form__send-button').first.click()
    time.sleep(random.uniform(6, 9))
    items = box.locator('li.msg-s-message-list__event')
    txt = norm(items.nth(items.count() - 1).inner_text()) if items.count() else ''
    shot(page, 'sent-' + slug[:12])
    ok = norm(item['text'])[:40] in txt
    # find the new thread id so later messages and the collector use the thread page
    try:
        page.goto('https://www.linkedin.com/messaging/', wait_until='domcontentloaded', timeout=90000)
        time.sleep(random.uniform(5, 8))
        for li in page.locator('li.msg-conversation-listitem').all()[:5]:
            if first in norm(li.inner_text()).lower():
                href = li.locator('a[href*="/messaging/thread/"]').first.get_attribute('href') or ''
                m = re.search(r'/messaging/thread/([^/?]+)', href)
                if m:
                    item['thread'] = m.group(1)
                break
    except Exception as e:
        print('thread id lookup failed', str(e)[:100])
    return 'sent' if ok else 'unknown'


def send_one(page, slug, item, person, dry):
    page.goto(f'https://www.linkedin.com/in/{slug}/', wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(6, 12))
    guard(page, 'profile')
    for _ in range(random.randint(2, 4)):
        page.mouse.wheel(0, random.randint(300, 800))
        time.sleep(random.uniform(2, 5))
    if not person.get('thread'):
        return first_message(page, slug, item, person, dry)
    page.goto(f"https://www.linkedin.com/messaging/thread/{person['thread']}/", wait_until='domcontentloaded', timeout=90000)
    time.sleep(random.uniform(6, 10))
    guard(page, 'thread')
    who, txt = last_item(page)
    print('last message in thread from:', who)
    if who == 'them' and not item.get('reply'):
        return 'replied'
    if who is None:
        shot(page, 'nothread')
        return 'nothread'
    if dry:
        shot(page, 'dry-' + slug[:12])
        return 'dry'
    box = page.locator('div.msg-form__contenteditable').first
    box.click()
    time.sleep(random.uniform(1, 3))
    human_type(page, item['text'])
    time.sleep(random.uniform(2, 5))
    # mark the attempt BEFORE clicking Send: a crash after this point never sends again
    out = load(OUT, {})
    out[slug]['attempted'] = dt.datetime.now(LAGOS).isoformat()
    save(OUT, out)
    commit('linkedin attempt ' + slug)
    page.locator('button.msg-form__send-button').first.click()
    time.sleep(random.uniform(6, 9))
    who, txt = last_item(page)
    shot(page, 'sent-' + slug[:12])
    want = norm(item['text'])[:60]
    return 'sent' if who == 'me' and want[:40] in txt else 'unknown'


# ---------- Outbox page link (8 Dec 2026) ----------
# Ayo approves LinkedIn messages on the Outbox page (Cloudflare Worker, no timer). Each run pulls the approved ones
# into state/linkedin_outbox.enc, commits, then tells the page they are queued. Results are reported back.
def _page(method, path, body=None):
    url, key = os.environ.get('LI_PAGE_URL', ''), os.environ.get('LI_SECRET', '')
    if not url or not key:
        return None
    import urllib.request
    req = urllib.request.Request(url.rstrip('/') + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'x-li-key': key, 'content-type': 'application/json', 'user-agent': 'runner'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except Exception as e:
        print('page call failed:', path, str(e)[:120])
        return None


def pull_approved(data, out, dry):
    got = _page('GET', '/m/li/approved')
    if not got:
        return out, 0
    added, ack, skip = 0, [], []
    for it in got.get('items', []):
        slug, stage = it.get('slug'), it.get('stage')
        p = data['people'].get(slug)
        if not p or p['status'] != 'active' or stage != p['stage'] + 1 or not (it.get('text') or '').strip():
            skip.append(slug)
            continue
        cur = out.get(slug) or {}
        if cur.get('attempted') and cur.get('stage') == stage:
            ack.append(slug)
            continue
        new = {'stage': stage, 'text': it['text'].strip(), 'approved': 'outbox page ' + str(it.get('approvedAt', '')), 'reply': bool(it.get('reply'))}
        if {k: cur.get(k) for k in new if k != 'approved'} != {k: new[k] for k in new if k != 'approved'}:
            out[slug] = new
            added += 1
        ack.append(slug)
    print(f'PUBLIC: outbox page gave {len(ack)} approved, {len(skip)} not matching the tracker')
    if dry:
        return out, added
    if added:
        save(OUT, out)
        commit('linkedin pulled from outbox page')
    if ack:
        _page('POST', '/m/li/ack', {'slugs': ack})
    for slug in skip:
        _page('POST', '/m/li/result', {'slug': slug, 'result': 'skipped: the tracker says this message is not next'})
    return out, added


def report(slug, stage, result):
    _page('POST', '/m/li/result', {'slug': slug, 'stage': stage, 'result': result})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true', help='ignore the hours window (tests only)')
    ap.add_argument('--new-only', action='store_true', help='dry runs only: just people with no thread yet')
    ap.add_argument('--as-of', default='', help='dry runs only: pretend today is this date')
    ap.add_argument('--start-delay', type=int, default=0, help='max minutes of random wait first')
    a = ap.parse_args()
    if not a.force and not in_window():
        print('PUBLIC: outside US weekday hours, nothing to do')
        return 0
    data = tracker.rows()
    out = load(OUT, {})
    out, _ = pull_approved(data, out, a.dry_run)
    today = dt.datetime.now(LAGOS).date().isoformat()
    if a.as_of and a.dry_run:
        today = a.as_of
    todo = []
    for slug, item in list(out.items()):
        p = data['people'].get(slug)
        if p and p.get('reply_pending') and not item.get('reply') and not item.get('attempted'):
            # they replied after this follow up was approved: never send it, the page gets an answer draft instead
            print(slug, '-> replied before send, follow up dropped')
            if not a.dry_run:
                report(slug, item['stage'], 'replied')
                out.pop(slug)
                save(OUT, out)
                commit('linkedin follow up dropped after reply')
            continue
        if not p or p['status'] != 'active' or item.get('attempted'):
            continue
        if item['stage'] != p['stage'] + 1 or not p.get('due') or p['due'] > today:
            continue
        if a.new_only and a.dry_run and data['people'][slug].get('thread'):
            continue
        todo.append(slug)
    print(f'PUBLIC: {len(todo)} approved message(s) due now')
    if not todo:
        return 0
    if a.start_delay:
        time.sleep(random.uniform(0, a.start_delay * 60))
    saved = json.loads(state_key().decrypt(open(ENC, 'rb').read()))
    launch = {'headless': True, 'args': ['--disable-blink-features=AutomationControlled']}
    if os.environ.get('DM_PROXY'):
        launch['proxy'] = {'server': os.environ['DM_PROXY']}
    counts = {}
    with sync_playwright() as pw:
        br = pw.chromium.launch(**launch)
        ctx = br.new_context(user_agent=ua_for(br), storage_state=saved, **CONTEXT)
        page = ctx.new_page()
        page.goto('https://www.linkedin.com/feed/', wait_until='domcontentloaded', timeout=90000)
        time.sleep(random.uniform(5, 9))
        guard(page, 'feed')
        random.shuffle(todo)
        for i, slug in enumerate(todo):
            if i:
                time.sleep(random.uniform(4 * 60, 11 * 60))
            p = data['people'][slug]
            res = send_one(page, slug, out[slug], p, a.dry_run)
            counts[res] = counts.get(res, 0) + 1
            print(slug, '->', res)
            if not a.dry_run:
                report(slug, out[slug]['stage'], res)
            if res == 'sent':
                p['reply_pending'] = False
                tracker.record_sent(data, slug, today, thread=out[slug].get('thread'))
                out = load(OUT, {})
                out.pop(slug, None)
                save(OUT, out)
                save(tracker.NAME, data)
                commit('linkedin sent ' + slug)
            elif res == 'replied' and not a.dry_run:
                p.update(replied=True, reply_pending=True, status='active', due=today)
                save(tracker.NAME, data)
                out = load(OUT, {})
                out.pop(slug, None)
                save(OUT, out)
                commit('linkedin reply ' + slug)
                email(f"LinkedIn reply from {p['name']}", f"{p['name']} replied on LinkedIn, so the approved follow up was NOT sent. An answer to their reply will be drafted on your LinkedIn page; nothing goes out until you approve it. Run: {run_link()}")
            elif res in ('nobutton', 'nobox', 'wrongbox') and not a.dry_run:
                email('LinkedIn message 1 NOT sent: check by hand', f"The sender could not open a safe message box for {p['name']} ({res}), so nothing was typed. It tries again on the next run. Run: {run_link()}")
            elif res == 'unknown':
                email('LinkedIn send NOT confirmed: check by hand', f"A message to {p['name']} was typed and Send was clicked, but the read back did not find it. It will NOT be retried. Open the thread and check. Run: {run_link()}")
                break
        br.close()
    print('PUBLIC: results ' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
