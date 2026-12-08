"""Run ONCE by the owner on the Mac (and again only if an alert says the LinkedIn login expired).
Opens the LinkedIn sender's own browser. The owner logs into LinkedIn in it himself (password and
any code typed by him). When LinkedIn is logged in, the browser state is encrypted with DM_STATE_KEY
(~/.secrets/api-keys.env, same value as the STATE_KEY secret), saved to state/linkedin_browser.enc
and pushed. Kept apart from state/browser.enc (Instagram, Facebook, Threads) so neither touches
the other. Nothing is printed: no cookie, no key.

  cd ~/Documents/Agentic\\ Workflows/WorkSpace/daily-runner && python3 linkedin/login_once.py
"""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dmsender'))
from send import ua_for  # same browser identity as the cloud runs
from common import state_key

ENC = os.path.join(ROOT, 'state', 'linkedin_browser.enc')
LIMIT = 15 * 60
# The cloud sender must open the browser with exactly these settings (linkedin/browser.py).
CONTEXT = {'viewport': {'width': 1440, 'height': 900}, 'locale': 'en-US', 'timezone_id': 'Africa/Lagos'}


def logged_in(ctx):
    return any(c['name'] == 'li_at' and c['domain'].lstrip('.').endswith('linkedin.com') for c in ctx.cookies())


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
        saved = None
        if os.path.exists(ENC):
            try:
                saved = json.loads(state_key().decrypt(open(ENC, 'rb').read()))
            except Exception:
                saved = None
        ctx = br.new_context(user_agent=ua_for(br), storage_state=saved, **CONTEXT)
        page = ctx.new_page()
        page.goto('https://www.linkedin.com/login')
        print('A browser window opened on LinkedIn. Log in yourself with your normal account and enter any code LinkedIn sends.')
        print('The window closes by itself about 10 seconds after you reach your LinkedIn feed.')
        t0 = time.time()
        while time.time() - t0 < LIMIT:
            if logged_in(ctx) and '/feed' in page.url:
                time.sleep(10)  # let LinkedIn finish setting its cookies
                break
            time.sleep(4)
        else:
            print(f'Timed out. LinkedIn logged in: {logged_in(ctx)}. Nothing saved; run it again.')
            br.close()
            return 1
        state = json.dumps(ctx.storage_state()).encode()
        br.close()
    with open(ENC, 'wb') as f:
        f.write(state_key().encrypt(state))
    subprocess.run(['git', 'add', 'state/linkedin_browser.enc'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-q', '-m', 'state update'], cwd=ROOT, check=True)
    subprocess.run(['git', 'pull', '-q', '--rebase', '--autostash'], cwd=ROOT, check=True)
    subprocess.run(['git', 'push', '-q'], cwd=ROOT, check=True)
    print('Saved. LinkedIn is logged in inside the sender browser. Tell Claude "done".')
    return 0


if __name__ == '__main__':
    sys.exit(main())
