"""Automatic follow ups for every first email the Gmail sender sends (Ayo 3 Dec 2026: "do it for every automated
emails that we'll be sending").

Called by gmail_plan.py each weekday BEFORE first emails, so due follow ups take the day's slots first (they count
inside the ramp cap). Each follow up is a row in Send queue with the SAME From account and the first email's Thread id,
so sender.gs sends it as a reply inside the same thread (createDraftReply). No greeting line: it reads as a reply.

Wording = Ayo's approved copy, word for word:
  fu1 (3 days after email 1) = the follow up 1 he approved and scheduled 3 Dec ("approved, schedule them"),
      source word follows the email's Angle (website / posts / book).
  fu2 (4 days after fu1) and fu3 (7 days after fu2) = the owner campaign follow ups approved 12 + 17 Nov
      (Cold Outreach/coach-owner-emails-2026-11-17/followups_owners.md). One change: fu2 offers "five more" instead of
      "three posts", because every coach offer is five more since 2 Dec and email 1 already offers five more.

Stops for a person (any one): a real reply in Gmail Replies (Email or From), a bounce, Never Contact, Replied Yes / No,
Approve no/hold on the lead row, or any queue row for them marked cancelled. sender.gs checks replies again at send time.
fu1 states facts from ayo.noqodepro.com, so the live page is read every run; a missing fact holds every fu1 that day.
PUBLIC REPO: counts only.
"""
import datetime as dt, html, re, urllib.request

GAPS = {'fu1': ('first', 3), 'fu2': ('fu1', 4), 'fu3': ('fu2', 7)}
SOURCE_WORD = {'website': 'your website', 'book': 'your book', 'blog': 'your blog'}
PAGE = 'https://ayo.noqodepro.com'
PAGE_FACTS = ['Vida Plena', 'nonprofit', 'Every other day at 11am New York', 'both links',
              'made my life a little bit easier', 'Second project', 'Instagram', 'LinkedIn']

# Ayo 3 Dec: "make sure the follow ups dont sound the same. remember, we dont want spam issues".
# Each follow up is built from interchangeable parts (same facts, different words). Part 0 of each list is the copy Ayo
# approved word for word; the rest say the same thing. Every fu1 middle keeps the facts that are on ayo.noqodepro.com.
PARTS = {
    'fu1': [
        ["Here is one already running, so you can see it work before you say yes.",
         "One of these is already live, in case you want to see it before you decide.",
         "In case it helps to see one working first, here is a real one.",
         "I thought you might like to see this working for someone else first.",
         "Here is a real example, so you do not have to take my word for it."],
        ["Vida Plena is a nonprofit. They approve a post once, and every other day at 11am New York it goes out to "
         "Instagram and LinkedIn by itself. Then they get an email with both links. Angela, another client, said a setup "
         "like this made her life a little bit easier, and then she hired me for a second project.",
         "Vida Plena, a nonprofit, approves each post one time. After that it goes out to Instagram and LinkedIn every "
         "other day at 11am New York time with nobody touching it, and they get an email with both links. Angela, another "
         "client, told me a setup like this made her life a little bit easier. She then hired me for a second project.",
         "It runs for Vida Plena, a nonprofit. They say yes to a post once, and every other day at 11am New York it goes "
         "up on Instagram and LinkedIn on its own. An email with both links lands in their inbox after. Angela, a different "
         "client, said a setup like this made her life a little bit easier, then brought me back for a second project.",
         "The one I mean is for Vida Plena, which is a nonprofit. They approve a post once. Every other day at 11am New "
         "York it posts to Instagram and LinkedIn by itself, and an email with both links follows. Angela, another client, "
         "said a setup like this made her life a little bit easier, and she hired me again for a second project."],
        ["The screenshots are on my page: ayo.noqodepro.com",
         "You can see the screenshots here: ayo.noqodepro.com",
         "Screenshots of it are on ayo.noqodepro.com",
         "I put the screenshots on ayo.noqodepro.com"],
        ["Yours would work the same way, with the posts made from {src}, like the one I sent you. "
         "Would you mind if I started on yours?",
         "Yours would run the same way, built from {src} like the post I sent. Is there any reason I should not start on yours?",
         "The same thing can run for you, using {src}, like the post in my first email. Would it be a bad idea if I set yours up?",
         "For you it would pull from {src}, the way the post I sent did. Are you against me starting on yours?",
         "Yours would work like this too, with posts made from {src} like the one I sent. Would you hate it if I started on yours?"],
    ],
    'fu2': [
        ["You might be wondering if the posts would sound like you.",
         "You may be asking yourself whether these would really sound like you.",
         "A fair worry is whether the posts would sound like you.",
         "Maybe the question in your head is whether these would sound like you."],
        ["They are built from your own words, the ones already on your website and in your posts. You read every draft "
         "first, and you can change any line or throw the whole post out.",
         "Every post starts from your own words, the ones on your website and in your posts. You see each draft first and "
         "can edit any line or toss the whole thing.",
         "They come from words you already wrote, on your website and in your posts. Nothing goes out until you read it, "
         "and you can rewrite a line or drop the post.",
         "The posts are made from what you have already written on your website and in your posts. Each draft comes to you "
         "first, so you can change a line or throw the post away."],
        ["If it helps, I can write five more from {src} and send them to you by reply, before anything is connected. "
         "Is there any reason I should not send them?",
         "If you like, I can send five more made from {src} by reply, before anything gets connected. "
         "Would you mind if I sent them?",
         "I can make five more from {src} and reply with them here, with nothing connected yet. "
         "Are you against me sending them?",
         "So you can judge for yourself, I can reply with five more made from {src}, before anything is set up. "
         "Would it be a bad idea if I sent them?"],
    ],
    'fu3': [
        ["Have you given up on posting each week without writing it all yourself?",
         "Have you decided to keep writing every post yourself?",
         "Is posting each week without writing it all yourself off the table for now?",
         "Should I take it that you would rather keep writing every post yourself?",
         "Have you put the idea of posting each week without doing the writing on hold?"],
    ],
}
FU1 = '\n\n'.join(x[0] for x in PARTS['fu1']) + '\n\nAyo'
FU2 = '\n\n'.join(x[0] for x in PARTS['fu2']) + '\n\nAyo'
FU3 = PARTS['fu3'][0][0] + '\n\nAyo'
TEXT = {'fu1': FU1, 'fu2': FU2, 'fu3': FU3}


def variant(kind, n):
    """the n-th mix of parts for this follow up (n from 0 to n_variants - 1), each n a different mix"""
    out, k = [], n
    for opts in PARTS[kind]:
        out.append(opts[k % len(opts)])
        k //= len(opts)
    return '\n\n'.join(out) + '\n\nAyo'


def n_variants(kind):
    m = 1
    for opts in PARTS[kind]:
        m *= len(opts)
    return m


def page_ok():
    try:
        req = urllib.request.Request(PAGE, headers={'User-Agent': 'Mozilla/5.0'})
        t = urllib.request.urlopen(req, timeout=30).read().decode('utf8', 'ignore')
    except Exception:
        return False
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).lower()
    return all(p.lower() in t for p in PAGE_FACTS)


def source_word(angle, link=''):
    a, l = (angle or '').strip().lower(), (link or '').lower()
    if a == 'post':
        for k, w in (('instagram', 'your Instagram'), ('facebook', 'your Facebook'), ('linkedin', 'your LinkedIn')):
            if k in l:
                return w
        return 'your page'
    return SOURCE_WORD.get(a, 'your website')


def _src(first):
    """first emails sent by hand on 2 Dec carry their source word in Note ("src: your Instagram")"""
    m = re.search(r'src: (your [A-Za-z]+)', first.get('Note') or '')
    return m.group(1) if m else ''


def body(kind, angle, link='', seed='', used=None, src=''):
    """a mix of parts picked from the seed (the person's address), moved on until it differs from every body in `used`
    (bodies already going out from the same account that day)"""
    import hashlib
    src = src or source_word(angle, link)
    start = int(hashlib.sha1((seed + kind).encode()).hexdigest(), 16)
    for k in range(start, start + n_variants(kind)):
        b = variant(kind, k % n_variants(kind)).format(src=src)
        if used is None or b not in used:
            return b
    return b


def _date(s):
    try:
        return dt.datetime.fromisoformat((s or '').replace('Z', '')).date()
    except ValueError:
        return None


def due(queue, day, stop_emails, lead_rows, hold_words):
    """queue: list of (rid, fields) from Send queue. lead_rows: {lead row id: fields}. Returns list of dicts
    {kind, to, from, thread, lead_row, subject, body} due on `day`, and a counts dict."""
    by_to = {}
    for _r, f in queue:
        by_to.setdefault((f.get('To') or '').strip().lower(), []).append(f)
    out, n = [], {'stopped': 0, 'due': 0, 'not yet': 0, 'no thread': 0}
    used = {}   # account -> bodies already planned, so no two follow ups from one account read the same
    for _r, f in queue:
        if f.get('Kind', '').startswith('fu'):
            used.setdefault((f.get('From') or '').lower(), set()).add(f.get('Body') or '')
    for to, rows in by_to.items():
        first = next((f for f in rows if f.get('Kind') == 'first' and f.get('Status') in ('sent', 'bounced')), None)
        if not first:
            continue
        lead = lead_rows.get(first.get('Lead row'), {})
        if (to in stop_emails or any(f.get('Status') in ('bounced', 'cancelled reply') or
                                     (f.get('Status') or '').startswith('cancel') for f in rows)
                or (lead.get('Approve') or '').strip().lower() in hold_words):
            n['stopped'] += 1
            continue
        kinds = {f.get('Kind'): f for f in rows if f.get('Status') not in ('missed', 'failed')}
        for kind in ('fu1', 'fu2', 'fu3'):
            if kind in kinds:
                continue
            prev = kinds.get(GAPS[kind][0])
            if not prev or prev.get('Status') != 'sent':
                break
            sent = _date(prev.get('Sent at (UTC)'))
            if not sent or (day - sent).days < GAPS[kind][1]:
                n['not yet'] += 1
                break
            thread = first.get('Thread id') or ''   # empty: sender.gs finds the first email's thread in Sent
            if not thread:
                n['no thread'] += 1
            out.append({'kind': kind, 'to': to, 'from': (first.get('From') or '').lower(), 'thread': thread,
                        'lead_row': first.get('Lead row', ''), 'subject': first.get('Subject', ''),
                        'body': body(kind, lead.get('Angle'), lead.get('Source link'), to,
                                     used.setdefault((first.get('From') or '').lower(), set()), _src(first))})
            used[(first.get('From') or '').lower()].add(out[-1]['body'])
            n['due'] += 1
            break
    return out, n
