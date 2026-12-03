"""Shape gate for first cold emails written by the cloud writer (3 Dec 2026). Same rules as the local
~/.claude/skills/cold-sequence/batch_gate.py (Ayo's corrections 12 Nov to 3 Dec) plus the 3 Dec email 1 shape:
their point, one bridge sentence ending ':', the quoted post, the automation line ('say yes' + 'by hand'),
a 'five more' closing with the only question mark, then Ayo. fact_check.py runs after this, separately.

check(email) -> list of problems for one email {subject, body}
check_batch(emails) -> list of (index or 'BATCH', problem) for the whole run (rotation rules)
Keep it in step with batch_gate.py when Ayo adds a rule there.
"""
import re
from collections import Counter
import banned

DASH = re.compile(r"[\-‐-―−]")
LINK = re.compile(r"https?://|www\.|\b[a-z0-9]+\.(com|net|org|io|co|site)\b", re.I)
CONTRAST = re.compile(r"\b(it'?s|this is|that is) not\b.*\b(it'?s|but)\b|\bnot just\b|\bisn'?t just\b|, not ", re.I)
GENERIC = [
    "i help coaches", "i help busy", "would you be open", "are you open to", "following up",
    "circling back", "just checking", "checking in", "bump", "in case it got buried", "last note",
    "hope this finds", "hope you are well", "quick question", "touch base", "automation strategist",
    "i noticed you", "i came across", "game changer", "save time", "consistency is key",
    "stuck with me", "resonated with me", "love your content", "great post", "amazing",
]
VERDICT = re.compile(
    r"\b(is|are|was|were) (a |an |so |such a |such an |very |really |just )?"
    r"(honest|great|good|lovely|sharp|kind|true|strong|fun|generous|useful|real|important|powerful|wonderful|"
    r"inspiring|brilliant|beautiful|spot on|refreshing|smart|wise|needed|helpful|amazing)\b"
    r"|hits a nerve|stayed with me|stuck with me|rings true|hits home|resonat|stood out|so true|a good reminder|a great reminder",
    re.I)
FRAME = re.compile(r"^On your (website|Instagram|Facebook|LinkedIn|blog), I read (a line|a post|a blog post) that says ", re.I)
COPYWRITING = re.compile(r"\bi wrote you\b(?! five more)|\bwrites? (your |the |these |those )?posts?\b|\bmy system (writes|can write)\b|copywrit", re.I)


def paras(body):
    return [p.strip() for p in (body or '').strip().split('\n\n') if p.strip()]


def check(e):
    subj, body = e.get('subject', ''), e.get('body', '')
    probs, p, low = [], paras(body), (body or '').lower()
    prose = re.sub(r'"[^"]*"', '', body or '')
    if DASH.search(body + subj): probs.append('DASH (none allowed anywhere, also not in words like follow-up)')
    if LINK.search(body): probs.append('LINK in email 1 (the link goes in follow up 1)')
    for g in GENERIC:
        if g in low: probs.append(f"GENERIC PHRASE '{g}'")
    if CONTRAST.search(prose): probs.append("NOT X, IT'S Y contrast")
    if COPYWRITING.search(prose): probs.append('COPYWRITING wording: say what the automation does, never that you wrote it')
    if '!' in body: probs.append('EXCLAMATION MARK')
    if 'two more' in low: probs.append("'two more': the offer is always five more (Ayo 2 Dec)")
    ok, hits = banned.check(prose)
    if not ok: probs.append(f'BANNED WORDS {hits}')
    if len(re.findall(r"[A-Za-z']+", body)) > 120: probs.append(f"TOO LONG: {len(re.findall(r'[A-Za-z]+', body))} words (max 120)")
    if prose.count('?') != 1: probs.append(f'QUESTION MARKS outside the post: {prose.count("?")} (exactly one, in the closing)')
    if subj != subj.lower(): probs.append('SUBJECT must be lowercase')
    if not subj.strip() or len(subj.split()) > 7: probs.append('SUBJECT empty or over 7 words')
    if re.search(r'[:|]', subj): probs.append('SUBJECT has a colon or pipe')
    if len(p) < 6:
        probs.append('SHAPE: need greeting, their point + bridge, "post", automation line, closing, Ayo')
        return probs
    if p[-1] != 'Ayo': probs.append(f"SIGN OFF must be just 'Ayo', got '{p[-1][:30]}'")
    if not re.match(r'^Hi [^,\n]+,$', p[0]): probs.append("GREETING must be 'Hi Name,'")
    qi = next((i for i, x in enumerate(p) if x.startswith('"')), None)
    if qi is None:
        probs.append('NO SAMPLE POST: one paragraph in straight double quotes')
    else:
        pre = ' '.join(p[1:qi])
        sents = [s for s in re.split(r'(?<=[.?!:])\s+', pre) if s.strip()]
        if len(sents) > 2:
            probs.append(f"COMMENTARY LINE before the post (Ayo 3 Dec: reads as advice): '{sents[1][:70]}'")
        if not pre.rstrip().endswith(':'): probs.append("BRIDGE: the sentence right before the post must end with ':'")
        post = p[qi]
        if not post.endswith('"'): probs.append('POST must be one paragraph closed with a straight double quote')
        if '?' in post: probs.append('POST has a question mark')
        n = len(post.split())
        if not 12 <= n <= 45: probs.append(f'POST is {n} words (12 to 45)')
        after = ' '.join(p[qi + 1:-2]).lower()
        if 'say yes' not in after or 'by hand' not in after:
            probs.append("AUTOMATION LINE after the post must say nothing goes up until they 'say yes' and they never post 'by hand'")
    opening = p[1]
    if VERDICT.search(opening): probs.append(f"VERDICT in their point ('{VERDICT.search(opening).group(0)}'): state it, never grade it")
    if len(opening.split()) > 30: probs.append(f'THEIR POINT is {len(opening.split())} words (max 30)')
    closing = p[-2]
    if 'five more' not in closing.lower() or not closing.endswith('?'): probs.append("CLOSING must offer 'five more' and end with the only question mark")
    return probs


def check_batch(emails):
    probs, closings, open4 = [], Counter(), Counter()
    for e in emails:
        p = paras(e.get('body', ''))
        if len(p) < 3:
            continue
        closings[p[-2]] += 1
        # Ayo's own fixed opening frame of 25 Nov 2026 may repeat; the point after it must not
        w = re.findall(r"[a-z']+", FRAME.sub('', p[1]).lower())
        for g in {' '.join(w[i:i + 4]) for i in range(len(w) - 3)}:
            open4[g] += 1
    for g, c in open4.items():
        if c > 2: probs.append(('BATCH', f"OPENINGS REPEAT '{g}' in {c} emails"))
    n = len(emails)
    if n >= 5 and closings:
        top, c = closings.most_common(1)[0]
        if c / n > 0.3: probs.append(('BATCH', f"ONE CLOSING used {c} of {n} times (rotate, none over 30%): '{top[:50]}'"))
    return probs
