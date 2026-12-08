"""Run ONCE by the owner on the Mac (and again only if an alert says a login expired).
Opens the sender's own browser. the owner logs into Instagram and Facebook in it (password, codes:
all typed by him). When both are logged in, the browser's state is encrypted with DM_STATE_KEY
(~/.secrets/api-keys.env, same value as the STATE_KEY secret), saved to state/browser.enc and pushed.
Nothing is printed: no cookie, no key."""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
from send import ua_for  # same browser identity as the cloud runs

LIMIT = 15 * 60


def logged_in(ctx):
    names = {(c['domain'].lstrip('.'), c['name']) for c in ctx.cookies()}
    ig = ('instagram.com', 'sessionid') in names
    fb = ('facebook.com', 'c_user') in names and ('facebook.com', 'xs') in names
    th = ('threads.com', 'ds_user_id') in names or ('threads.com', 'sessionid') in names
    xx = ('x.com', 'auth_token') in names or ('twitter.com', 'auth_token') in names
    return ig, fb, th, xx


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
        # 30 Nov 2026: start from the saved browser when there is one, so logins that still work are kept.
        saved = None
        enc = os.path.join(ROOT, 'state', 'browser.enc')
        if os.path.exists(enc):
            try:
                from common import state_key as _sk
                saved = json.loads(_sk().decrypt(open(enc, 'rb').read()))
            except Exception:
                saved = None
        ctx = br.new_context(user_agent=ua_for(br), viewport={'width': 1440, 'height': 900}, locale='en-US', storage_state=saved)
        only_x = '--x' in sys.argv  # 8 Dec 2026: X circle. Opens only X; the saved Instagram/Facebook/Threads logins are kept.
        if only_x:
            x_page = ctx.new_page()
            x_page.goto('https://x.com/i/flow/login')
            print('A browser window opened on X. Log into X yourself as @ayo_deshina (password and any code typed by you).')
            print('This window closes by itself when X is logged in.')
            t0 = time.time()
            while time.time() - t0 < LIMIT:
                if logged_in(ctx)[3]:
                    time.sleep(8)
                    break
                time.sleep(4)
            else:
                print('Timed out. X is not logged in. Nothing saved; run it again.')
                br.close()
                return 1
            state = json.dumps(ctx.storage_state()).encode()
            br.close()
            return save_and_push(state, 'X is logged in inside the runner browser')
        ig_page = ctx.new_page()
        ig_page.goto('https://www.instagram.com/accounts/login/')
        fb_page = ctx.new_page()
        fb_page.goto('https://www.facebook.com/login/')
        th_page = ctx.new_page()
        th_page.goto('https://www.threads.com/login')
        print('A browser window opened with three tabs. Log into Instagram (tab 1), Facebook (tab 2) and Threads (tab 3, use Continue with Instagram) yourself.')
        print('Use the sending accounts. Enter any code they send. This window closes by itself when all three are in.')
        t0 = time.time()
        while time.time() - t0 < LIMIT:
            ig, fb, th, _ = logged_in(ctx)
            if ig and fb and th:
                time.sleep(8)  # let both sites finish setting their cookies
                break
            time.sleep(4)
        else:
            ig, fb, th, _ = logged_in(ctx)
            print(f'Timed out. Instagram logged in: {ig}. Facebook logged in: {fb}. Threads logged in: {th}. Nothing saved; run it again.')
            br.close()
            return 1
        state = json.dumps(ctx.storage_state()).encode()
        br.close()
    return save_and_push(state, 'Instagram, Facebook and Threads are logged in inside the sender browser')


def save_and_push(state, what):
    sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
    from common import state_key  # DM_STATE_KEY in ~/.secrets/api-keys.env, same value as the STATE_KEY secret
    os.makedirs(os.path.join(ROOT, 'state'), exist_ok=True)
    with open(os.path.join(ROOT, 'state', 'browser.enc'), 'wb') as f:
        f.write(state_key().encrypt(state))
    subprocess.run(['git', 'add', 'state/browser.enc'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-q', '-m', 'state update'], cwd=ROOT, check=True)
    subprocess.run(['git', 'pull', '-q', '--rebase', '--autostash'], cwd=ROOT, check=True)
    subprocess.run(['git', 'push', '-q'], cwd=ROOT, check=True)
    print(f'Saved. {what}. Tell Claude "done".')
    return 0


if __name__ == '__main__':
    sys.exit(main())
