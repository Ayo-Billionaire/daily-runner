"""Circle intake (2 Dec 2026, Ayo: "I also have an automation that find leads ... check the one that suits the criteria and
add it to what we have"). READ ONLY on Threads: opens profiles and search pages, never likes, follows or comments.

Sources, in order: (1) the Coach Leads Google Sheet and the old Airtable lead tables (leads with an Instagram handle; the
Threads handle is the same name), (2) Threads search, recent tab, 3 terms a run, rotating.

A person is added only if ALL hold, read live on the rendered profile (8 Dec 2026, Ayo: "not coaches alone"):
  1. bio says a business / leadership / executive / sales / career coach, OR an owner of a service business (agency,
     clinic, salon, real estate, accounting, law, consulting, trades), and none of the excluded types (OWNER_WRONG, WRONG)
  2. owns a small business: the profile links out to their own site or booking page, never a news or big media site
  3. "Based in" the US, UK, Ireland or an EU/EFTA country on About this profile (never India, Pakistan or Bangladesh)
  4. their OWN post in the last 30 days with real text
  5. not already in the Coaches table, not a Replied No lead, not Wendy; at most TYPE_CAP of one kind a run
Added rows go in as Stage Warming with Next touch tomorrow, so the 12:50 read, 13:13 writer and act runs pick them up.
At most --limit a run (the clock sends 10 since 8 Dec 2026) and at most WEEK_CAP in 7 days. Every handle looked at is remembered (state/circle_intake.enc).
"""
import json, os, random, re, sys, time, datetime as dt, urllib.parse, urllib.request

import circle as C
import common

WEEK_CAP = 70            # 8 Dec 2026 (Ayo): 10 new people a day
BIO_CAP = 220            # bio fetches per run, paced 1 to 3 s (2 Dec: 479 in one burst on the first dry run)
MAX_LOOK = 60            # full profile opens per run (bio checks are cheaper and come first)
# 8 Dec 2026 (Ayo: "not coaches alone"): owner and coach terms alternate, so every run's 6 terms search both kinds
# (the first dry run, 47954312004, searched coach terms only and found no owners).
TERMS = ['agency owner', 'executive coach', 'med spa owner', 'leadership coach', 'realtor', 'career coach',
         'marketing agency founder', 'business coach', 'clinic owner', 'small business coach', 'CPA firm owner', 'sales coach',
         'salon owner', 'executive coaching', 'dental practice owner', 'leadership development coach', 'real estate broker',
         'career transition coach', 'consultant small business', 'founder coach', 'cleaning business owner', 'ICF coach',
         'law firm owner', 'CEO coach', 'bookkeeper small business', 'HVAC business owner', 'plumbing business owner',
         'chiropractor practice owner']
BIZ = (r"(executive|leadership|leaders|career|business|sales|small[- ]business|entrepreneurs?|founders?|ceos?|startup|management|"
       r"managers|teams?|organi[sz]ations|orgs|workplace|corporate|professionals|job search|transition|succession)")
# 2 Dec: a coach word within 60 characters of a business word, either order ("Team Coach ... help mission-driven orgs").
RIGHT = re.compile(r"\b(coach|coaching|coaches)\b[^|\n]{0,60}?\b" + BIZ + r"\b|\b" + BIZ + r"\b[^|\n]{0,60}?\b(coach|coaching|coaches)\b", re.I)
WRONG = re.compile(r"\b(life coach|mindset|spiritual|soul|health|wellness|fitness|nutrition|weight|relationship|dating|marriage|"
                   r"parent|kids|moms?\b|mama|therap|trauma|manifest|astrolog|tarot|reiki|yoga|crypto|forex|trading|"
                   r"agency|saas|software|real estate|mlm|"
                   # 3 Dec: an AI voice agent seller passed as a sales coach
                   r"ai (voice|agent|receptionist|sales)|voice agent|receptionist|chatbot|automation|demo:|"
                   # 8 Dec: "Johnny AI answers every call" (an AI phone answering seller) passed the dry run as a sales coach
                   r"answers? every call)|\bai\b[^|\n]{0,25}\b(answers?|calls?|phones?|books?)\b", re.I)
# 8 Dec 2026 (Ayo: "not coaches alone", picked "service business owners"): an owner word near a service word, or a service
# title on its own (Realtor, CPA). Competitors (automation, AI agents, SaaS) and the never list stay out.
SERVICE = (r"(agency|agencies|consult(ing|ancy|ant)?|clinic|med ?spa|aesthetics|dental|dentist|orthodont|chiropract\w*|physio\w*|"
           r"salon|barber\w*|spa|real estate|realtor|brokerage|broker|mortgage|accountant|accounting|bookkeep\w*|cpa|tax|cleaning|"
           r"plumb\w*|electric(al|ian)|hvac|roofing|landscap\w*|contractor|remodel\w*|law firm|attorney|lawyer|insurance|"
           r"photograph\w*|studio|practice|firm|marketing|recruit\w*|staffing|catering|event planning|interior design)")
OWNER = re.compile(r"\b(owner|co-?owner|founder|co-?founder|ceo|principal|managing partner|proprietor|i run|we run|my (business|firm|"
                   r"agency|clinic|practice|salon|studio))\b[^|\n]{0,60}?\b" + SERVICE + r"\b|\b" + SERVICE + r"\b[^|\n]{0,60}?\b(owner|"
                   r"co-?owner|founder|co-?founder|ceo|principal|proprietor)\b|\b(realtor|cpa|attorney at law|licensed (plumber|"
                   r"electrician|contractor))\b", re.I)
OWNER_WRONG = re.compile(r"\b(crypto|forex|trading|mlm|network marketing|astrolog|tarot|reiki|manifest|onlyfans|"
                         r"ai (voice|agent|receptionist|sales|automation)|voice agent|chatbot|automation|saas|software|no ?code|"
                         r"make\.com|n8n|zapier|student|aspiring|intern|answers? every call)\b"
                         r"|\bai\b[^|\n]{0,25}\b(answers?|calls?|phones?|books?)\b", re.I)
# 8 Dec 2026: US first, then UK and Europe (never India, Pakistan or Bangladesh, which are not on this list).
PLACES = {'United States', 'United Kingdom', 'Ireland', 'Germany', 'France', 'Netherlands', 'Belgium', 'Luxembourg', 'Spain',
          'Portugal', 'Italy', 'Switzerland', 'Austria', 'Denmark', 'Sweden', 'Norway', 'Finland', 'Iceland', 'Poland', 'Czechia',
          'Czech Republic', 'Slovakia', 'Hungary', 'Slovenia', 'Croatia', 'Greece', 'Malta', 'Cyprus', 'Estonia', 'Latvia',
          'Lithuania', 'Romania', 'Bulgaria'}


def fits(text):
    """Coach path (unchanged rules) or service owner path. Returns 'coach', 'owner' or ''."""
    if RIGHT.search(text) and not WRONG.search(text):
        return 'coach'
    if OWNER.search(text) and not OWNER_WRONG.search(text):
        return 'owner'
    return ''


SKIP_HOSTS = re.compile(r"threads\.(com|net)|instagram\.com|facebook\.com|fb\.me|meta\.com|tiktok\.com|youtube\.com|youtu\.be|"
                        r"x\.com|twitter\.com|linkedin\.com|spotify\.com|apple\.com|"
                        # 8 Dec 2026: a news article is not proof of a business (dry run 47958692713 took a nypost.com link)
                        r"nypost\.com|nytimes\.com|cnn\.com|foxnews\.com|bbc\.|theguardian\.com|forbes\.com|cnbc\.com|"
                        r"washingtonpost\.com|usatoday\.com|huffpost\.com|businessinsider\.com|yahoo\.com|msn\.com|"
                        r"reuters\.com|apnews\.com|nbcnews\.com|abcnews\.|cbsnews\.com|latimes\.com|dailymail\.|"
                        r"substack\.com|medium\.com|amazon\.|wikipedia\.org|/news/|/20\d\d/\d\d/")
TYPE_CAP = 3             # 8 Dec 2026: at most 3 people of one kind per run, so a day's 10 are mixed

JS_SEARCH = """async () => {
  const S = {}; const grab = () => document.querySelectorAll('a[href*="/post/"]').forEach(a => {
    const m = a.getAttribute('href').match(/^\\/@([^/]+)\\/post\\//); if (!m) return;
    const t = a.querySelector('time'); if (!t) return; const d = t.getAttribute('datetime').slice(0, 10);
    if (!S[m[1]] || S[m[1]] < d) S[m[1]] = d; });
  for (let i = 0; i < 14; i++) { grab(); window.scrollBy(0, 1500); await new Promise(r => setTimeout(r, 1300)); }
  grab(); return S; }"""
JS_BIO = """async (h) => { try { const x = await (await fetch('/@' + h)).text();
  const dec = s => { const t = document.createElement('textarea'); t.innerHTML = s; return t.value };
  const ti = (x.match(/<title>([^<]*)/) || [])[1] || '';
  const m = x.match(/<meta[^>]+property="og:description"[^>]+content="([^"]*)"/);
  return { n: dec(ti), b: dec(m ? m[1] : '') }; } catch (e) { return { err: String(e) } } }"""
JS_PROFILE = """(H) => {
  const links = [...document.querySelectorAll('a[href*="l.threads.com"],a[target="_blank"]')].map(a => { try { const u = new URL(a.href);
    return u.searchParams.get('u') || a.href } catch (e) { return a.href } }).map(u => u.split('?')[0]);
  const posts = []; const seen = new Set();
  document.querySelectorAll('a[href^="/@' + H + '/post/"]').forEach(a => { const t = a.querySelector('time'); if (!t) return;
    const href = a.getAttribute('href').split('/media')[0]; if (seen.has(href)) return; seen.add(href);
    let c = a; for (let i = 0; i < 8 && c; i++) { c = c.parentElement; if (c && c.innerText && c.innerText.length > 80) break; }
    posts.push({ at: t.getAttribute('datetime').slice(0, 10), href: href, text: (c ? c.innerText : '').replace(/\\s+/g, ' ').slice(0, 300) }); });
  posts.sort((a, b) => b.at.localeCompare(a.at));
  return { links: [...new Set(links)], posts: posts.slice(0, 4) }; }"""
JS_BASED = """async () => { const sl = ms => new Promise(r => setTimeout(r, ms));
  const ig = [...document.querySelectorAll('svg title')].find(x => x.textContent === 'Instagram');
  const iy = ig ? ig.closest('svg').getBoundingClientRect().y : null;
  const mores = [...document.querySelectorAll('svg title')].filter(x => x.textContent === 'More').map(x => x.closest('svg'));
  let m = mores.find(s => iy !== null && Math.abs(s.getBoundingClientRect().y - iy) < 15) ||
          mores.filter(s => s.getBoundingClientRect().y > 150).sort((a, b) => a.getBoundingClientRect().y - b.getBoundingClientRect().y)[0];
  if (!m) return '?no-more-button'; (m.closest('[role=button]') || m.parentElement).click(); await sl(1500);
  const item = [...document.querySelectorAll('span,div')].find(e => e.textContent.trim() === 'About this profile' && e.children.length === 0);
  if (!item) return '?no-about'; (item.closest('[role=button],[role=menuitem]') || item).click(); await sl(2500);
  const d = document.querySelector('[role=dialog]'); const t = d ? d.innerText.replace(/\\s+/g, ' ') : '';
  const b = (t.match(/Based in (.+?)(?: Joined| Verified| Former| Close|$)/) || [])[1] || '';
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
  return b || ('?' + t.slice(-80)); }"""


def ig_handle(u):
    m = re.search(r'instagram\.com/([A-Za-z0-9._]+)', u or '')
    h = m.group(1).lower().rstrip('.') if m else ''
    return '' if h in ('p', 'reel', 'reels', 'stories', 'explore', 'accounts', '') else h


def lead_handles():
    """Instagram handles from the lead sheet and the old Airtable lead tables, plus the Replied No set to exclude."""
    out, bad = {}, set()
    try:
        sys.path.insert(0, os.path.join(C.ROOT, 'leadgen'))
        import sheet
        sid = os.environ.get('LEAD_SHEET_ID', '')
        if sid and (os.environ.get('GOOGLE_SA_KEY') or os.environ.get('GOOGLE_SA_KEY_FILE')):
            # 3 Dec (Ayo "add the sent tab"): coaches already emailed sit in tab Sent, and they come first in the pool
            for tab in ['Sent'] + sheet.TABS:
                for f in sheet.read(sid, tab):
                    h = ig_handle(f.get('Instagram'))
                    if h:
                        out.setdefault(h, 'lead sheet Sent' if tab == 'Sent' else 'lead sheet')
    except Exception as e:
        print('lead sheet not read:', str(e)[:120])
    try:
        cfg = json.loads(os.environ.get('PRIVATE_CONFIG') or open(os.path.join(C.ROOT, 'private_config.json')).read())
        base = cfg['airtable']['base']
        tabs = C._at('GET', f'meta/bases/{base}/tables')['tables']
        for t in tabs:
            if t['name'] not in ('Email and Socials', 'Socials Only (no email)', 'Email Only', 'Replied No'):
                continue
            if 'Instagram' not in {x['name'] for x in t['fields']}:
                continue
            off = None
            while True:
                q = {'pageSize': 100, 'fields[]': ['Instagram']}
                if off:
                    q['offset'] = off
                d = C._at('GET', f"{base}/{t['id']}", query=q)
                for r in d['records']:
                    h = ig_handle(r['fields'].get('Instagram'))
                    if h:
                        (bad.add(h) if t['name'] == 'Replied No' else out.setdefault(h, 'lead base'))
                off = d.get('offset')
                if not off:
                    break
    except Exception as e:
        print('lead base not read:', str(e)[:120])
    for h in bad:
        out.pop(h, None)
    return out, bad


def owner_type(bio):
    b = bio.lower()
    for words, typ in ((('agency', 'agencies', 'marketing'), 'Agency'), (('med spa', 'medspa', 'aesthetics', 'clinic', 'dental',
                       'dentist', 'orthodont', 'chiropract', 'physio'), 'Clinic'), (('salon', 'barber', 'spa'), 'Salon'),
                      (('real estate', 'realtor', 'broker', 'mortgage'), 'Real estate'), (('accountant', 'accounting', 'bookkeep',
                       'cpa', 'tax'), 'Accounting'), (('law firm', 'attorney', 'lawyer'), 'Law'), (('consult',), 'Consulting'),
                      (('cleaning', 'plumb', 'electric', 'hvac', 'roofing', 'landscap', 'contractor', 'remodel'), 'Trades')):
        if any(w in b for w in words):
            return typ
    return 'Service business'


def coach_type(bio):
    b = bio.lower()
    # 3 Dec: 'Career Transition Coach, former tech HR Executive' came out Executive. The word in front of 'coach' wins first.
    m = re.search(r'\b(executive|leadership|career|job search|sales|business)\b[\w &/-]{0,25}?\bcoach', b)
    if m:
        return {'job search': 'Career'}.get(m.group(1), m.group(1).title())
    for word, typ in (('executive', 'Executive'), ('leadership', 'Leadership'), ('career', 'Career'), ('job search', 'Career'),
                      ('sales', 'Sales')):
        if word in b:
            return typ
    return 'Business'


def run_intake(a):
    from playwright.sync_api import sync_playwright
    today = C.now().date()
    every = C.rows()
    have = {(C.handle_of(r['fields']) or '').lower() for r in every}
    names = ' '.join(r['fields'].get('Coach', '') for r in every).lower()
    week = sum(1 for r in every if (r['fields'].get('Source') or '').startswith('intake')
               and (r['fields'].get('Started') or '') >= (today - dt.timedelta(days=6)).isoformat())
    room = min(a.limit, WEEK_CAP - week)
    print(f'PUBLIC: intake room {max(room, 0)} (added in last 7 days {week}, cap {WEEK_CAP})')
    if room <= 0:
        return
    st = C.load('circle_intake', {'seen': {}, 'term': 0})
    seen = st['seen']
    leads, bad = lead_handles()
    pool = [(h, src) for h, src in leads.items() if h not in have and h not in seen and h != C.ME]
    random.shuffle(pool)
    pool.sort(key=lambda x: x[1] != 'lead sheet Sent')   # emailed coaches first (stable sort keeps the shuffle inside each group)
    print(f'PUBLIC: intake lead handles {len(leads)}, new to check {len(pool)}')
    added, looked, verdicts = [], 0, {}
    with sync_playwright() as p:
        br, ctx, keep = C.browser(p)
        page = ctx.new_page()
        try:
            C.goto(page, 'https://www.threads.com/')
            if True:                    # 2 Dec: search every run and check its hits FIRST (lead tables gave 1 fit in 479)
                # 3 Dec: one run found 3 new handles (recent tab only, 3 terms). Top results gave 24 accounts for 'executive coach' vs 14 on
                # recent, so read both tabs for 6 terms a run.
                for k in range(6):
                    term = TERMS[(st.get('term', 0) + k) % len(TERMS)]
                    found = {}
                    for tab in ('&filter=recent', ''):
                        C.goto(page, 'https://www.threads.com/search?q=' + urllib.parse.quote(term) + '&serp_type=default' + tab)
                        for h, d in page.evaluate(JS_SEARCH).items():
                            if d > found.get(h, ''):
                                found[h] = d
                        time.sleep(random.randint(4, 9))
                    cut = (today - dt.timedelta(days=30)).isoformat()
                    fresh = [h for h, d in found.items() if d >= cut and h.lower() not in have and h.lower() not in seen
                             and h.lower() not in bad and h != C.ME]
                    known = {x for x, _ in pool}
                    pool = [(h.lower(), 'search: ' + term) for h in fresh if h.lower() not in known] + pool
                    time.sleep(random.randint(5, 12))
                st['term'] = (st.get('term', 0) + 6) % len(TERMS)
            pool.sort(key=lambda x: x[1] != 'lead sheet Sent')   # emailed coaches before search hits (stable sort)
            print(f'PUBLIC: intake pool {len(pool)} (from Threads search {sum(1 for _, s_ in pool if s_.startswith("search"))})')
            bios = 0
            for h, src in pool:
                if len(added) >= room or looked >= MAX_LOOK or bios >= BIO_CAP:
                    break
                bios += 1
                time.sleep(random.uniform(1, 3))
                bio = page.evaluate(JS_BIO, h)
                text = bio.get('b', '')
                if bio.get('err') or not text or 'Threads' not in (bio.get('n') or '') + text:
                    seen[h] = f'{today} no profile'
                    continue
                kind = fits(text)
                if not kind:
                    seen[h] = f'{today} type'
                    continue
                # 8 Dec 2026: dry run 47958692713 added 7 realtors of 10. At most TYPE_CAP of one kind a run; the rest are NOT
                # marked seen, so they can join on a later day.
                b0 = re.sub(r'\s*See the latest.*$', '', re.sub(r'^.*?Threads\s*[•·]\s*', '', text)).strip()
                typ = coach_type(b0) if kind == 'coach' else owner_type(b0)
                if sum(1 for r in added if r['Coach type'] == typ) >= TYPE_CAP:
                    continue
                looked += 1
                C.goto(page, f'https://www.threads.com/@{h}')
                prof = page.evaluate(JS_PROFILE, h)
                links = [u for u in prof['links'] if u.startswith('http') and not SKIP_HOSTS.search(u)]
                posts = [x for x in prof['posts'] if len(x['text']) > 40]
                fresh = posts and posts[0]['at'] >= (today - dt.timedelta(days=30)).isoformat()
                if not fresh:
                    seen[h] = f'{today} no own post in 30 days'
                    continue
                if not links:
                    seen[h] = f'{today} no own site (small business proof)'
                    continue
                based = page.evaluate(JS_BASED)
                C.check_page(page)
                if based.strip() not in PLACES:
                    seen[h] = f'{today} based in {based[:40]}'
                    continue
                name = re.split(r'\s*[•·]\s*|\s*\(@', bio.get('n', ''))[0].strip() or h
                if 'wendy' in name.lower() or name.lower() in names:
                    seen[h] = f'{today} excluded name'
                    continue
                fol = (re.search(r'([\d.,]+[KM]?) Followers', text) or [None, '?'])[1]
                bio_only = re.sub(r'^.*?Threads\s*[•·]\s*', '', text)
                bio_only = re.sub(r'\s*See the latest.*$', '', bio_only).strip()
                notes = (f"Bio: {bio_only[:400]}\nSite: {links[0]}\n{fol} followers.\nNewest own posts: "
                         + ' | '.join(f"{x['at']}: {x['text'][:160]}" for x in posts[:3])
                         + "\nNever comment on politics, religion debates, dating or health posts.")
                row = {'Coach': name[:80], 'Stage': 'Warming', 'Coach type': coach_type(bio_only) if kind == 'coach' else owner_type(bio_only),
                       'Threads': f'https://www.threads.com/@{h}', 'Website': links[0], 'Location': based.strip(),
                       'What they sell': bio_only[:500], 'Notes': notes, 'Touches': 0, 'Signals back': 0,
                       'Started': today.isoformat(), 'Next touch': (today + dt.timedelta(days=1)).isoformat(),
                       'Source': f'intake {today} from {src}'[:200]}
                seen[h] = f'{today} ADDED'
                added.append(row)
                print('PASS', h, src, links[0], based, '| bio:', bio_only[:300])
                time.sleep(random.randint(8, 20))
        finally:
            keep()
            br.close()
    if added and not a.dry_run:
        made = C._at('POST', C.table_path(), {'records': [{'fields': r} for r in added], 'typecast': True})['records']
        back = {x['id'] for x in C.rows()}
        ok = sum(1 for m in made if m['id'] in back)
        print(f'PUBLIC: intake read back {ok} of {len(added)}')
    if not a.dry_run:
        common.save('circle_intake', st)
        C.commit('circle intake')
    why = {}
    for v in seen.values():
        if v.startswith(str(today)):
            k = re.sub(r'^\S+ ', '', v)
            k = 'based elsewhere' if k.startswith('based in') else k
            why[k] = why.get(k, 0) + 1
    print('PUBLIC: intake looked at', sum(why.values()), json.dumps(why, sort_keys=True))
    print(f'PUBLIC: intake added {0 if a.dry_run else len(added)}' + (' (dry run)' if a.dry_run else ''))
    if added and not a.dry_run and not a.no_email:
        from common import email, run_link
        email(f'Threads circle: {len(added)} new people added',
              'Read only check passed (business type coach or service business owner, own site, based in the US, UK or Europe, '
              'own post in 30 days). Likes and comments only. '
              'First touch tomorrow.\n\n' + '\n'.join(f"{r['Coach']} ({r['Coach type']}): {r['Threads']} | {r['Website']}" for r in added)
              + '\n\nRun: ' + run_link())
