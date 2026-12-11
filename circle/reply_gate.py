#!/usr/bin/env python3
"""Gate for /replies. Run on the WHOLE batch of drafted replies before any is posted.

Input: JSON file, a list of objects:
  {"platform": "threads|x|linkedin", "who": "name", "their": "what they wrote",
   "reply": "my draft", "question_reason": "only when the reply ends in a question"}

Exit 0 = every check passed. Exit 1 = at least one FAIL, fix the drafts, run again.
Never loosen a limit to get a pass: rewrite the reply.
Selftest: python3 reply_gate.py --selftest  (must exit 0; it feeds the 2026-11-02 batch and expects FAIL)
"""
import json, re, sys, math

DASHES = re.compile(r"[-‐-―−]")
STOP = set("""about after again also been before being between both could does doing down each from have here into just like make more most much only other over same should some such than that their them then there these they this those through very what when where which while will with would your you are and but for the was were not can its it's""".split())
BAD_OPENERS = ["great point", "love this", "love that", "totally agree", "so true", "well said", "thanks for sharing", "thank you for sharing", "interesting", "this is a great", "that's a great", "that is a great", "good point", "great question", "i completely agree", "absolutely", "exactly right", "couldn't agree more"]
AI_WORDS = ["leverage", "delve", "foster", "streamline", "robust", "seamless", "unlock", "empower", "elevate", "harness", "game changer", "at the end of the day", "it's worth noting", "in today's"]
# Ayo 2026-12-08 ("be 100 percent sure it is humanised and it never reads like AI"): words and shapes
# found in circle comments that read as AI, plus the humanize skill blacklist for casual comments.
# Ayo 2026-12-11 ("I do not also want the writing to be weird due to all our gates"): normal English phrases taken back off
# this list (lands, the real win, which is why, honestly, the key is). Only real AI filler stays banned. Hyphens stay banned.
AI_WORDS += ["takeaway", "fascinating", "spot on", "resonates", "resonate", "powerful", "journey",
             "navigate", "navigating", "crucial", "pivotal", "invaluable", "insightful", "testament",
             "speaks volumes", "a masterclass", "nailed it", "hits home",
             "hits different", "love how", "love the way", "important reminder",
             "great reminder", "such a good", "beautifully", "truly", "genuinely", "deeply",
             "kudos", "this is gold", "needed this", "couldn't have said it better", "a reminder that",
             "the secret is", "here's the thing", "in a world"]
MAX_CHARS = {"threads": 170, "x": 170, "linkedin": 240}
MAX_WORDS = 22  # Ayo 2026-11-04: comments read as AI when long; aim 12 to 18 words, one thought


def words(s):
    return {w for w in re.findall(r"[a-z']{4,}", s.lower()) if w not in STOP}


def sentences(s):
    return [x for x in re.split(r"(?<=[.?!])\s+", s.strip()) if x]


def check(batch):
    fails, warns = [], []
    n = len(batch)
    q_idx = [i for i, b in enumerate(batch) if "?" in b["reply"]]
    formula = []
    starts = {}
    for i, b in enumerate(batch):
        r, t, tag = b["reply"].strip(), b.get("their", ""), f"[{i+1} {b.get('who','?')}]"
        low = r.lower()
        if DASHES.search(r):
            fails.append(f"{tag} contains a dash or hyphen")
        if "!" in r:
            fails.append(f"{tag} contains an exclamation mark")
        if ";" in r or ":" in r:
            fails.append(f"{tag} contains a semicolon or colon, which nobody types in a casual comment")
        if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", r):
            fails.append(f"{tag} contains an emoji")
        if re.search(r"\b(you|your)\s+(should|need to|must|have to)\b|\b(try|consider)\s+\w+ing\b", low):
            fails.append(f"{tag} gives advice nobody asked for")
        if re.search(r"\b(automat\w*|ai|crm|software|tool|tools|app|dm|inbox me|link in)\b", low):
            fails.append(f"{tag} mentions tools, AI, automation or DMs, which reads as a pitch")
        for p in BAD_OPENERS:
            if low.startswith(p) or low.startswith("yes, " + p):
                fails.append(f"{tag} opens with filler praise: '{p}'")
        for w in AI_WORDS:
            if w in low:
                fails.append(f"{tag} uses a banned AI word: '{w}'")
        if len(r) > MAX_CHARS.get(b.get("platform", "threads"), 300):
            fails.append(f"{tag} is {len(r)} characters, too long for a casual reply")
        nw = len(r.split())
        if nw > MAX_WORDS:
            fails.append(f"{tag} is {nw} words, max {MAX_WORDS}. Cut to one thought, aim 12 to 18.")
        first = re.findall(r"[a-z']+", " ".join(low.split()[:6]))
        mirrored = {w for w in first if len(w) >= 4 and w not in STOP} & words(t)
        if len(mirrored) >= 3:
            fails.append(f"{tag} opens by restating their own words ({', '.join(sorted(mirrored))}). Start from your own point, not a mirror of theirs.")
        sents = sentences(r)
        if len(sents) > 2:
            fails.append(f"{tag} has {len(sents)} sentences, max 2")
        if len(sents) == 2 and nw > 20:
            fails.append(f"{tag} is two sentences and {nw} words. Two sentences only when both are short (20 words total).")
        if not (words(r) & words(t)):
            fails.append(f"{tag} shares no content word with what they wrote, so it is not specific to them")
        key = " ".join(low.split()[:3])
        starts.setdefault(key, []).append(i + 1)
        if "?" in r:
            if r.endswith("?") and len(sents) == 2:
                formula.append(i + 1)
            pass  # Ayo 2026-12-11: a natural question needs no written reason any more
            if re.search(r"\b(do you use|which tool|what tool|how do you handle|how do you manage|what software)\b", low):
                fails.append(f"{tag} asks about their tools or process, which is a pitch in disguise")
    for k, v in starts.items():
        if len(v) > 1:
            fails.append(f"replies {v} start with the same three words: '{k}'")
    limit = max(1, math.ceil(n / 5))
    if len(q_idx) > limit:
        warns.append(f"{len(q_idx)} of {n} replies contain a question, max {limit} (about one in five). A reply that asks sounds like a bot.")
    if len(formula) > limit:
        warns.append(f"{len(formula)} of {n} replies are 'statement then question', the formula Ayo rejected. Max {limit}.")
    quiet = [i + 1 for i, b in enumerate(batch) if not b["reply"].strip().endswith("?")]
    if n >= 3 and len(quiet) < n - limit:
        warns.append("too few replies end on a plain statement")
    return fails, warns


def trigrams(s):
    w = [x for x in re.findall(r"[a-z']+", s.lower())]
    return {" ".join(w[i:i+3]) for i in range(len(w) - 2) if len({*w[i:i+3]} - STOP) >= 2}


def check_history(batch, history):
    """Ayo 2026-12-08: comments seen together on his profile must not repeat a shape or phrase."""
    fails = []
    past = [h.strip() for h in history if h.strip()]
    past_starts = {" ".join(h.lower().split()[:2]) for h in past}
    past_tri = set().union(*[trigrams(h) for h in past]) if past else set()
    for i, b in enumerate(batch):
        r, tag = b["reply"].strip(), f"[{i+1} {b.get('who','?')}]"
        st = " ".join(r.lower().split()[:2])
        if st in past_starts:
            fails.append(f"{tag} starts with '{st}', same as an earlier comment on his profile")
        rep = trigrams(r) & past_tri
        if rep:
            fails.append(f"{tag} repeats a phrase from an earlier comment: {', '.join(sorted(rep))}")
    return fails


def run(batch, history=None):
    fails, warns = check(batch)
    if history:
        warns += check_history(batch, history)   # Ayo 2026-12-11: a repeat is a warning, never rewrite a good sentence into a strange one to dodge it
    for w in warns:
        print("WARN", w)
    for f in fails:
        print("FAIL", f)
    print("PASS" if not fails else f"{len(fails)} FAIL")
    return 0 if not fails else 1


SELFTEST_BAD = [
    {"platform": "threads", "who": "kintsugilt", "their": "Why are ALL the alternative market events in December and I have NOTHING in November?!?! Going to be absolutely d34d after three weekends consisting of 5 markets",
     "reply": "An empty November is the stretch to build stock for those five markets, so every table starts full. The mystery coffins sell out fast, so a batch set aside for each date is the best use of the gap."},
    {"platform": "threads", "who": "madadiraf", "their": "Ngeri juga ya, AI nurut banget sama inputnya. bagian mana yang bikin lu sadar masalahnya di fact list",
     "reply": "The bad phrases were in the facts list word for word, so the model had only copied them. That was when I stopped looking at the prompt. What do you check first when an automation writes something odd?"},
    {"platform": "threads", "who": "voiceuni", "their": "we inject time_now plus the contact's timezone into the agent so the times match the calendar. compliance checks before anything goes out.",
     "reply": "Putting the timezone into the agent itself is the cleaner way, and checking compliance before the dial means nothing slips through. Does that same check cover the callbacks the agent schedules for later?"},
    {"platform": "threads", "who": "presspersonalco", "their": "my first two sales ever were funny tees back in October. The crowd keeps voting differently than I expect.",
     "reply": "Funny tees selling before Christmas pajamas says your first buyers came to laugh, not to follow the season. What was on the tee that sold first?"},
    {"platform": "threads", "who": "colette", "their": "Any !", "reply": "Then the whole set is ready, nothing to hold back. Which pair would you wear yourself?"},
    {"platform": "x", "who": "David", "their": "Bots handle the fifth follow-up email at 2am, I stay on the calls where price and trust actually get decided.",
     "reply": "Bots on the fifth follow up at 2am and you on the price and trust calls is a clean split. How long did it take before you trusted the bot to send without you reading it first?"},
]


def selftest():
    for b in SELFTEST_BAD:
        b["question_reason"] = "x"
    f, _ = check(SELFTEST_BAD)
    if not f:
        print("SELFTEST FAIL: the formula batch passed")
        return 1
    good = [
        {"platform": "threads", "who": "a", "their": "The fact list was the problem, not the model", "reply": "Same thing happened to me. The model only copied the facts I gave it, so the problem was mine."},
        {"platform": "threads", "who": "b", "their": "we check timezone before every call", "reply": "Checking the timezone before the dial is the part most teams skip, so good on you.",},
        {"platform": "x", "who": "c", "their": "I keep the test dataset fixed and compare counts against it", "reply": "A fixed dataset is what lets the check fail, so a drift in live data shows up."},
    ]
    q = [{"platform": "x", "who": "q", "their": "I keep the test dataset fixed", "reply": "A fixed dataset lets the check fail. Does it ever drift?", "question_reason": ""}]
    fq, _ = check(q)
    if fq:   # Ayo 2026-12-11: a natural question needs no written reason any more
        print("SELFTEST FAIL: a natural question with no reason was refused:", fq)
        return 1
    hb = [{"platform": "x", "who": "h", "their": "I keep the test dataset fixed", "reply": "A fixed dataset lets the check fail, which is why drift shows up."}]
    hf, hw = check(hb)
    hist_w = check_history(hb, ["Old comment where drift shows up early in the week."])
    if hf or not hist_w:
        print("SELFTEST FAIL: normal phrase refused or repeat not reported as a warning:", hf, hist_w)
        return 1
    qr = "They never said how they notice drift in live data over time."
    okq = [{"platform": "x", "who": "q", "their": "I keep the test dataset fixed", "reply": "A fixed dataset lets the check fail. Does it ever drift?", "question_reason": qr}]
    if check(okq)[0]:
        print("SELFTEST FAIL: a single reasoned question was refused:", check(okq)[0])
        return 1
    many = [dict(okq[0], who=str(k), reply=f"Fixed data number {k} lets the check fail. Does it drift?") for k in range(5)]
    many = [dict(m, reply=r) for m, r in zip(many, ["Fixed data lets the check fail. Does it drift?", "The dataset staying fixed helps. Does live data move?", "Counts against a fixed set catch drift. Does that happen?", "That dataset is the anchor. Is it ever refreshed?", "Fixed sets age badly. Do you rebuild it?"])]
    if not any("contain a question" in w for w in check(many)[1]):   # Ayo 2026-12-11: many questions = a warning, not a fail
        print("SELFTEST FAIL: five questions in one batch raised no warning")
        return 1
    f2, _ = check(good)
    if f2:
        print("SELFTEST FAIL: a good batch failed:", f2)
        return 1
    for bad in ["Properly close at 35 hours, and coaching the relationships between leaders sounds fascinating.",
                "Calling spaciousness suspicious is spot on; a quiet week really does tempt you to invent motion.",
                "Showing up is the only part of an opportunity you control, so that client takeaway lands.",
                "Hearing your own words read back is hard to argue with, which is why that autonomy point works."]:
        one = [{"platform": "threads", "who": "z", "their": "coaching leaders hours spaciousness suspicious quiet week opportunity client autonomy words read back", "reply": bad}]
        if not check(one)[0]:
            print("SELFTEST FAIL: an AI sounding circle comment passed:", bad)
            return 1
    h = check_history([{"who": "h", "reply": "Smart timing on the January launch, the numbers back it up."}], ["Smart timing call, the Indeed numbers make waiting look riskier."])
    if not h:
        print("SELFTEST FAIL: a repeated opening against history passed")
        return 1
    print("SELFTEST OK: bad batch failed with", len(f), "findings, good batch passed")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    hist = None
    if "--history" in sys.argv:
        hist = json.load(open(sys.argv[sys.argv.index("--history") + 1]))
    sys.exit(run(json.load(open(sys.argv[1])), hist))
