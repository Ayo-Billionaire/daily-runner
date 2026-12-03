#!/usr/bin/env python3
"""Fact check gate for cold emails. Nothing is drafted to the sheet or sent unless this PASSes.

Built 3 Dec 2026 after two wrong facts nearly went out (Ayo: "we need the client to feel
yes, this person knows me"): Donna "six books" (her page heading says six, only five are out)
and John "twelve profit pillars" (that is his paid assessment, not his book).

Usage:  python3 fact_check.py <emails.json>      exit 0 = PASS, 1 = FAIL, 2 = bad input

emails.json = [{
  "to": "lead@x.com", "body": "Hi Name,\n\n...",
  "angle": "book" | "post" | "website",
  "book_title": "Becoming Fearless",            # required when angle is book
  "claims": [
    {"says": "65 strategies", "about": "book", "url": "https://...", "quote": "65 strategies"},
    {"says": "five books", "about": "author", "url": "https://...", "items": ["Title 1", ...]}
  ]}]

Rules (each one failed a real email on 3 Dec):
 1. Every claim's page is fetched LIVE now; every quote and every item must be on it word for word.
 2. "says" must be words that are really in the email.
 3. Every number in the email (digits or words) outside the sample post and the "five more" offer
    must sit inside a claim, and that claim's quote must hold the same number.
 4. A count of someone's works (books, titles) needs an items list of exactly that many titles,
    each found on the page. A heading like "Six Soulful Books" is not proof.
 5. A claim about the book (about = book) must come from a page that names the book title, so a
    fact from a service page cannot be passed off as the book.
 6. The opening paragraph (their point) must be covered by at least one claim.
 7. The name after "Hi" must have a claim (about = name) whose quote holds that name on their own page. Added 3 Dec
    after the finder labelled Jill Pack's Seasons Coaching as "Kim Rees": the finder's Business column is not proof.
"""
import html, json, os, re, sys, urllib.request

NUM_WORDS = {w: i for i, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen '
    'sixteen seventeen eighteen nineteen twenty'.split())}
NUM_WORDS.update({'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70, 'eighty': 80,
                  'ninety': 90, 'hundred': 100, 'thousand': 1000})
NUM_RE = re.compile(r'\b(\d[\d,]*|' + '|'.join(NUM_WORDS) + r')\b', re.I)
WORKS = re.compile(r'\b(\d[\d,]*|' + '|'.join(NUM_WORDS) + r')\s+(?:\w+\s+)?(books?|titles?|publications?|novels?)\b', re.I)
OFFER = re.compile(r'\bfive more\b', re.I)
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh) Chrome/131', 'Accept-Language': 'en-US'}
_cache = {}


def norm(s):
    s = html.unescape(s or '').lower().replace('’', "'").replace('‘', "'")
    s = re.sub(r'[‐-―−\-]', ' ', s)
    s = re.sub(r"[^a-z0-9' ]+", ' ', s.replace(',', ''))
    return re.sub(r'\s+', ' ', s).strip()


def value(tok):
    t = tok.lower().replace(',', '')
    return int(t) if t.isdigit() else NUM_WORDS.get(t)


def has_number(text, n):
    return any(value(m.group(1)) == n for m in NUM_RE.finditer(text or ''))


def _strip(h):
    h = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', h, flags=re.S | re.I)
    return re.sub(r'<[^>]+>', ' ', h)


def fetch(url):
    """Live page text. urllib, then TinyFish (free), then Firecrawl. '' if all fail."""
    if url in _cache:
        return _cache[url]
    text = ''
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
        text = _strip(raw.decode(errors='ignore'))
    except Exception:
        pass
    if len(norm(text)) < 400:
        key = os.environ.get('TINYFISH_API_KEY')
        if not key and os.path.exists(os.path.expanduser('~/.secrets/api-keys.env')):
            for line in open(os.path.expanduser('~/.secrets/api-keys.env')):
                if line.startswith('TINYFISH_API_KEY='):
                    key = line.split('=', 1)[1].strip()
        if key:
            try:
                req = urllib.request.Request('https://api.fetch.tinyfish.ai', method='POST',
                                             data=json.dumps({'urls': [url], 'format': 'markdown', 'ttl': 0}).encode(),
                                             headers={'X-API-Key': key, 'Content-Type': 'application/json'})
                r = json.load(urllib.request.urlopen(req, timeout=120)).get('results', [{}])[0]
                if len(r.get('text') or '') > len(text):
                    text = r['text']
            except Exception:
                pass
    if len(norm(text)) < 400 and os.environ.get('FIRECRAWL_API_KEY'):
        try:
            req = urllib.request.Request('https://api.firecrawl.dev/v1/scrape', method='POST',
                                         data=json.dumps({'url': url, 'formats': ['markdown']}).encode(),
                                         headers={'Authorization': 'Bearer ' + os.environ['FIRECRAWL_API_KEY'],
                                                  'Content-Type': 'application/json'})
            md = json.load(urllib.request.urlopen(req, timeout=120)).get('data', {}).get('markdown') or ''
            if len(md) > len(text):
                text = md
        except Exception:
            pass
    _cache[url] = norm(text)
    return _cache[url]


def paras(body):
    return [p.strip() for p in (body or '').strip().split('\n\n') if p.strip()]


def check(e):
    who, body, claims = e.get('to', '?'), e.get('body', ''), e.get('claims') or []
    errs, nbody = [], norm(body)
    ps = paras(body)
    sample = next((p for p in ps if p.startswith('"')), '')
    if e.get('angle') == 'book' and not e.get('book_title'):
        errs.append('angle is book but no book_title')
    if not claims:
        return [f'{who}: no claims listed; every fact needs a source']
    for c in claims:
        says, url = c.get('says', ''), c.get('url', '')
        if norm(says) not in nbody:
            errs.append(f'"{says}": these words are not in the email')
        if not url:
            errs.append(f'"{says}": no source url'); continue
        page = fetch(url)
        if len(page) < 200:
            errs.append(f'"{says}": could not read {url} live, claim not proven'); continue
        if c.get('quote') and norm(c['quote']) not in page:
            errs.append(f'"{says}": quote not found on {url}: "{c["quote"][:80]}"')
        for it in c.get('items') or []:
            i = page.find(norm(it))
            if i < 0:
                errs.append(f'"{says}": item "{it}" not found on {url}')
            elif re.search(r'coming soon|pre ?order|preorder|forthcoming|contributing author|contributor', page[max(0, i - 60):i + len(norm(it)) + 60]):
                errs.append(f'"{says}": item "{it}" is marked coming soon or as a contribution on {url}, so it does not count')
        if c.get('about') == 'book' and e.get('book_title') and norm(e['book_title']) not in page:
            errs.append(f'"{says}": {url} does not name the book "{e["book_title"]}", so it is not a fact about the book')
        if not c.get('quote') and not c.get('items'):
            errs.append(f'"{says}": needs a quote or an items list')
    # rule 3 and 4: numbers
    scan = body.replace(sample, ' ') if sample else body
    scan = OFFER.sub(' ', scan)
    for m in NUM_RE.finditer(scan):
        n = value(m.group(1))
        if n in (0, 1):  # "one big mistake", "this one comes from": a pronoun, not a count
            continue
        cov = [c for c in claims if norm(m.group(1)) in norm(c.get('says', '')).split() and has_number(c.get('says'), n)]
        if not cov:
            errs.append(f'number "{m.group(1)}" has no claim behind it'); continue
        if not any(has_number(c.get('quote'), n) or len(c.get('items') or []) == n for c in cov):
            errs.append(f'number "{m.group(1)}": no quote with that number and no list of {n} items')
    for m in WORKS.finditer(scan):
        n = value(m.group(1))
        if not any(len(c.get('items') or []) == n for c in claims if norm(m.group(0)) in norm(c.get('says', ''))
                   or norm(c.get('says', '')) in norm(m.group(0))):
            errs.append(f'"{m.group(0)}": a count of works needs an items list of exactly {n} titles found on the page')
    # rule 7: greeting name
    g = re.match(r'\s*(?:Hi|Hello|Hey|Dear)\s+([A-Z][\w\'\-]+)', body)
    if g:
        nm = g.group(1)
        if not any(c.get('about') == 'name' and norm(nm) in norm(c.get('says', '')).split() and norm(nm) in norm(c.get('quote', '')).split()
                   for c in claims):
            errs.append(f'greeting name "{nm}" has no name claim with a quote from their page')
    # rule 6: opening paragraph covered
    opening = ps[1] if len(ps) > 1 else ''
    if opening and not any(norm(c.get('says', '')) and norm(c['says']) in norm(opening) for c in claims):
        errs.append('opening line (their point) has no claim behind it')
    return [f'{who}: {x}' for x in errs]


def main():
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(2)
    emails = json.load(open(sys.argv[1]))
    emails = list(emails.values()) if isinstance(emails, dict) else emails
    bad = 0
    for e in emails:
        errs = check(e)
        print(('FAIL ' if errs else 'PASS ') + e.get('to', '?'))
        for x in errs:
            print('   ', x)
        bad += bool(errs)
    print(f'\n{len(emails) - bad} of {len(emails)} PASS')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
