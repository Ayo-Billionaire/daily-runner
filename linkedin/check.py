"""Read only LinkedIn check (8 Dec 2026). Opens LinkedIn in the sender browser through the phone,
confirms the saved login works, opens the inbox and counts unread threads. Sends, likes, clicks
nothing. Full detail + screenshots go to run.log/shots (encrypted by pack.py); the public log
gets PUBLIC: counts only. Exit 3 = login wall / block page, 4 = phone link down."""
import json, os, re, sys, time, random
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
from send import ua_for  # noqa: E402
from common import state_key  # noqa: E402
from login_once import CONTEXT, ENC  # noqa: E402

SHOTS = os.path.join(ROOT, 'shots')
os.makedirs(SHOTS, exist_ok=True)
STOP = re.compile(r"let.s do a quick security check|verify (it.s|you.re) you|unusual activity|account (has been )?restricted|"
                  r"temporarily restricted|sign in to (see|continue)|join linkedin|we.ve restricted", re.I)
STOP_URL = re.compile(r'/checkpoint|/login|/authwall|/uas/', re.I)


def shot(page, name):
    try:
        page.screenshot(path=os.path.join(SHOTS, f'{time.strftime("%H%M%S")}-{name}.png'))
    except Exception:
        pass


def guard(page, where):
    body = page.inner_text('body')[:4000]
    if STOP_URL.search(page.url) or STOP.search(body):
        shot(page, 'stop-' + where)
        print('STOP at', where, page.url)
        print('PUBLIC: LinkedIn showed a login or check page, stopped')
        sys.exit(3)


def main():
    saved = json.loads(state_key().decrypt(open(ENC, 'rb').read()))
    launch = {'headless': True, 'args': ['--disable-blink-features=AutomationControlled']}
    if os.environ.get('DM_PROXY'):
        launch['proxy'] = {'server': os.environ['DM_PROXY']}
    with sync_playwright() as p:
        br = p.chromium.launch(**launch)
        ctx = br.new_context(user_agent=ua_for(br), storage_state=saved, **CONTEXT)
        page = ctx.new_page()
        try:
            page.goto('https://www.linkedin.com/feed/', wait_until='domcontentloaded', timeout=90000)
        except Exception as e:
            print('feed load error:', str(e).splitlines()[0][:200])
            print('PUBLIC: could not load LinkedIn through the phone')
            sys.exit(4)
        time.sleep(random.uniform(5, 9))
        guard(page, 'feed')
        page.mouse.wheel(0, random.randint(500, 1100))
        time.sleep(random.uniform(3, 6))
        shot(page, 'feed')
        print('feed ok', page.url)
        page.goto('https://www.linkedin.com/messaging/', wait_until='domcontentloaded', timeout=90000)
        time.sleep(random.uniform(6, 10))
        guard(page, 'inbox')
        shot(page, 'inbox')
        threads = page.locator('li.msg-conversation-listitem')
        n = threads.count()
        unread = page.locator('li.msg-conversation-listitem .msg-conversation-card__convo-item-container--unread').count()
        print(f'inbox threads visible {n}, unread {unread}')
        print(f'PUBLIC: logged in OK, inbox opened, {n} threads visible, {unread} unread, nothing sent')
        br.close()


if __name__ == '__main__':
    main()
