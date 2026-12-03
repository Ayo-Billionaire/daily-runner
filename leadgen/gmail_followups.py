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

FU1 = ("Here is one already running, so you can see it work before you say yes.\n\n"
       "Vida Plena is a nonprofit. They approve a post once, and every other day at 11am New York it goes out to "
       "Instagram and LinkedIn by itself. Then they get an email with both links. Angela, another client, said a setup "
       "like this made her life a little bit easier, and then she hired me for a second project.\n\n"
       "The screenshots are on my page: ayo.noqodepro.com\n\n"
       "Yours would work the same way, with the posts made from {src}, like the one I sent you. "
       "Would you mind if I started on yours?\n\nAyo")
FU2 = ("You might be wondering if the posts would sound like you.\n\n"
       "They are built from your own words, the ones already on your website and in your posts. You read every draft "
       "first, and you can change any line or throw the whole post out.\n\n"
       "If it helps, I can write five more from {src} and send them to you by reply, before anything is connected. "
       "Is there any reason I should not send them?\n\nAyo")
FU3 = "Have you given up on posting each week without writing it all yourself?\n\nAyo"
TEXT = {'fu1': FU1, 'fu2': FU2, 'fu3': FU3}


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


def body(kind, angle, link=''):
    return TEXT[kind].format(src=source_word(angle, link))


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
                        'body': body(kind, lead.get('Angle'), lead.get('Source link'))})
            n['due'] += 1
            break
    return out, n
