# X circle (Ayo go 2026-12-08 "yes, build it")

Finish line: the same circle people (Threads circle rows) who are on X get likes and comments on X from @ayo_deshina, no follows, no DMs. Reading through TwitterAPI.io (no browser). Comments by a cloud writer with the same rules + reply_gate.py (platform x). Likes/comments by Playwright with a saved X login through the phone exit node. Daily caps ramp: week 1 20 likes / 5 comments, week 2 30/8, week 3 45/12, week 4 on 60/15, spread over 4 runs, never bursts. Any X warning/label/verification stops X and emails Ayo. Mac off. First live day checked on X.

Picks (Ayo 8 Dec): same people both apps; ramp above ("what will grant and alex hormozi have done?" then "yes, build it"); no follows.

1. [x] Airtable: X fields on the circle table (X, X latest posts, X plan today, X touch log, X next touch, X touches, X last touch, X start).
2. [x] Find X handles for circle rows (TwitterAPI.io user/info on Threads/IG handle + website or name match); intake does it for new rows.
3. [x] xread: latest own tweets per due row via TwitterAPI.io into X latest posts (GitHub secret TWITTERAPI_IO_KEY).
4. [x] X writer routine (cloud), same comment rules + gate, plan with made/at.
5. [x] xact (code + offline tests; live click untested until login): Playwright like + reply, read back, caps by ramp, spacing, stop on warning, stale plan + 14 day rules.
6. [x] xcheck (code): logged likes/replies visible.
7. [ ] login_once.py: X tab; Ayo logs into X once (BLOCKED ON AYO).
8. [ ] circle.yml jobs + clock times deployed.
9. [ ] Dry runs, then first live run read back on X.

STATUS 8 Dec ~14:40 Lagos: code cdb0f55. xfind live: 16 circle rows proven on X, 6 active; xintake live added 4 X-only people (Franz Merz, Danny/falconvision, Kim Agemy, Jon Dwoskin); xread saved 10. X writer routine trig_0147iHE2TnsMjdsvLtYdNQZQ (13:43 UTC) tested: 8 plans, 1 reply (Ramona Shaw), gate PASS; test plans cleared, X next touch reset to 9 Dec. Clock change in clock/worker.js NOT deployed (would fail without secret + login).
BLOCKED ON AYO: (a) GitHub secret TWITTERAPI_IO_KEY (my gh secret set was refused by the permission check); (b) X login: python3 login_once.py --x.
THEN: deploy clock (deploy_clock.py), xact dry run on GitHub, first live xact 14:30 UTC, read back on X.
RISK: Airtable free plan 1,000 calls/month per workspace (My First Workspace shows Over limits for records); X adds ~25 calls/day. Usage page needs the workspace owner login.
