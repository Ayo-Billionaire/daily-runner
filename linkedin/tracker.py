"""LinkedIn coach sequence tracker (Ayo 8 Dec 2026). One row per person, stored encrypted in
state/linkedin.enc (public repo). Sequence rules come from linkedin-engage SKILL.md section 13:
message 1 on accept, message 2 two days later (reply or not), then a follow up every 3 to 5 days,
up to 8 messages in total. A reply pauses the sequence; only a clear no ends it.

  python3 linkedin/tracker.py seed     load the people already in a sequence (once)
  python3 linkedin/tracker.py due      who has a message due today (names: local runs only)
  python3 linkedin/tracker.py counts   PUBLIC: counts only, safe for the public Actions log
"""
import datetime as dt, os, random, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dmsender'))
from common import load, save, today  # noqa: E402

NAME = 'linkedin'
MAX_MESSAGES = 8


def gap_after(stage):
    """Days to wait after message number `stage` was sent."""
    if stage == 1:
        return 2
    return random.randint(3, 5)


def next_due(stage, sent_on):
    d = dt.date.fromisoformat(sent_on) + dt.timedelta(days=gap_after(stage))
    return d.isoformat()


def rows():
    return load(NAME, {'people': {}})


def record_sent(data, slug, sent_on, thread=None):
    p = data['people'][slug]
    p['stage'] += 1
    p['last_sent'] = sent_on
    if thread:
        p['thread'] = thread
    if p['stage'] >= MAX_MESSAGES:
        p['status'], p['due'] = 'finished', None
    else:
        p['due'] = next_due(p['stage'], sent_on)


def due_today(data, day=None):
    day = day or today()
    return [s for s, p in data['people'].items() if p['status'] == 'active' and p['due'] and p['due'] <= day]


# The people are NOT listed here: the repo is public. The first 9 were seeded on the Mac on
# 8 Dec 2026 straight into the encrypted state file. New people come from the accept check.
SEED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seed.local.json')  # gitignored


def seed():
    data = rows()
    added = 0
    import json
    if not os.path.exists(SEED_FILE):
        return 0
    for slug, name, stage, last, due, thread, note in json.load(open(SEED_FILE)):
        if slug in data['people']:
            continue
        data['people'][slug] = {'name': name, 'stage': stage, 'last_sent': last, 'due': due,
                                'thread': thread, 'status': 'active', 'replied': False, 'note': note}
        added += 1
    save(NAME, data)
    return added


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'counts'
    data = rows()
    if cmd == 'seed':
        print('added', seed())
    elif cmd == 'due':
        for s in due_today(data):
            p = data['people'][s]
            print(f"{p['name']}: message {p['stage'] + 1} due {p['due']} ({p['note']})")
    else:
        act = sum(1 for p in data['people'].values() if p['status'] == 'active')
        print(f"PUBLIC: {len(data['people'])} people, {act} active, {len(due_today(data))} due today")
