# X circle (Ayo go 2026-12-08 "yes, build it")

Finish line: the same circle people (Threads circle rows) who are on X get likes and comments on X from @ayo_deshina, no follows, no DMs. Reading through TwitterAPI.io (no browser). Comments by a cloud writer with the same rules + reply_gate.py (platform x). Likes/comments by Playwright with a saved X login through the phone exit node. Daily caps ramp: week 1 20 likes / 5 comments, week 2 30/8, week 3 45/12, week 4 on 60/15, spread over 4 runs, never bursts. Any X warning/label/verification stops X and emails Ayo. Mac off. First live day checked on X.

Picks (Ayo 8 Dec): same people both apps; ramp above ("what will grant and alex hormozi have done?" then "yes, build it"); no follows.

1. [x] Airtable: X fields on the circle table (X, X latest posts, X plan today, X touch log, X next touch, X touches, X last touch, X start).
2. [x] Find X handles for circle rows (TwitterAPI.io user/info on Threads/IG handle + website or name match); intake does it for new rows.
3. [x] xread: latest own tweets per due row via TwitterAPI.io into X latest posts (GitHub secret TWITTERAPI_IO_KEY).
4. [x] X writer routine (cloud), same comment rules + gate, plan with made/at.
5. [x] xact (code + offline tests; live click untested until login): Playwright like + reply, read back, caps by ramp, spacing, stop on warning, stale plan + 14 day rules.
6. [x] xcheck (code): logged likes/replies visible.
7. [x] login_once.py --x: Ayo logged in 8 Dec ~15:20 UTC, browser.enc pushed (b20a9a2).
8. [ ] circle.yml jobs + clock times deployed.
9. [ ] Dry runs, then first live run read back on X.

STATUS 8 Dec ~14:40 Lagos: code cdb0f55. xfind live: 16 circle rows proven on X, 6 active; xintake live added 4 X-only people (Franz Merz, Danny/falconvision, Kim Agemy, Jon Dwoskin); xread saved 10. X writer routine trig_0147iHE2TnsMjdsvLtYdNQZQ (13:43 UTC) tested: 8 plans, 1 reply (Ramona Shaw), gate PASS; test plans cleared, X next touch reset to 9 Dec. Clock change in clock/worker.js NOT deployed (would fail without secret + login).
BLOCKED ON AYO: (a) GitHub secret TWITTERAPI_IO_KEY (my gh secret set was refused by the permission check); (b) X login: python3 login_once.py --x.
THEN: deploy clock (deploy_clock.py), xact dry run on GitHub, first live xact 14:30 UTC, read back on X.
RISK: Airtable free plan 1,000 calls/month per workspace (My First Workspace shows Over limits for records); X adds ~25 calls/day. Usage page needs the workspace owner login.

UPDATE 8 Dec 15:40 UTC: secret set + xread on GitHub OK (48072514252). X login saved. circle.yml has xintake + xlogin (6a90685). xact dry run 48093365326 + xlogin check 48095819812 running. Clock deploy after xlogin passes. No X plans today (X next touch reset to 9 Dec), so first live likes/replies = 9 Dec 14:30 UTC slot after the 13:43 writer.

UPDATE 8 Dec 16:30 UTC: STOPPED before the clock deploy. X answers 403 Forbidden (empty page) to the headless runner browser: logged in or not, on GitHub through the phone (IP 102.89.84.67) AND on the Mac with the same IP. Login on the Mac worked only because it was a visible browser. That 403 is X's bot detection; getting around it (faking browser hints, hidden headed browser) is detection evasion, which I will not do. Clock NOT deployed (live worker unchanged, X lines only in local clock/worker.js). xread/xfind/xintake (TwitterAPI.io) work. xact now raises LinkDown on a blank notifications page (no blind label check). Needs Ayo: pick a route (official X API for likes/replies, or likes/replies done in a session from the Studying Chrome profile, or X reading only).

UPDATE 9 Dec 07:25 UTC, ROUTE PICKED (Ayo: "lets do chrome"): likes/replies are done by Claude in the Studying Chrome profile during a session, x-engage CIRCLE MODE (~/.claude/skills/x-engage/SKILL.md top section). Code 68d7866: xcircle.py xtodo (today's plans within caps, stale dropped, replies re-gated with platform x, file in ~/.claude/skills/x-engage/runs/) + xdone (writes X touch log "(chrome)", next touch, touches; first real action sets ramp start, pushes state/x_circle.enc). Clock dm-sender-clock DEPLOYED 07:22 UTC code only: xintake 12:00, xfind 12:15, xread 13:25 UTC; NO xact/xcheck (browser 403). Bindings + cron read back OK. X writer routine stays on (13:43 UTC). No X API bought or set up (no keys exist).
8. [x] clock times deployed (reads only). 9. [ ] first Chrome run read back on X + xdone in Airtable.
UPDATE 9 Dec 08:47 Lagos: schedule moved to the morning (Ayo 'why after 2:50 pm???'): clock xintake 6:50, xfind 7:05, xread 7:20 AM Lagos (deployed, read back), X writer cron 43 6 * * * = 7:43 AM Lagos. Today's read + writer run by hand at 8:45 Lagos.
