# LinkedIn message automation (Ayo go 2026-12-08: phone route)

Finish line: due LinkedIn messages (sponsor method, up to 8 per coach) are drafted in the cloud, approved by Ayo on the Outbox page, sent from his login through the phone exit node in US weekday hours (3 PM to 11 PM Lagos), replies stop the sequence and alert him, Mac off. First unattended day checked.

1. [x] (8 Dec 00:05 UTC phonetest run 47949672557: reachable, right country, try 1) Phone route cause found (8 Dec): phone Tailscale OFFLINE since about 6 Dec, same as 30 Nov. Runner auth fine. Needs Ayo: Tailscale on, Always-on VPN, battery Unrestricted.
2. [ ] Phone offline alert: the circle ALREADY emails on every failure (14 delivered 6 to 7 Dec, Resend checked), but the subject "Threads circle ERROR: act run failed" hides the cause and repeats 7 times a day. LinkedIn sender: ONE email a day, subject "Your phone is offline: turn Tailscale on". Same change to circle.yml only with Ayo's word (outside this task).
3. [x] (8 Dec: linkedin/tracker.py + encrypted state, 9 seeded, 7 due 8 Dec, rules tested; no names in code) Tracker: one row per coach (stage 1 to 8, due date, replied, thread id); load the 9 in sequence (2 sent by hand 7 Dec 17:04).
4. [ ] Collector on the runner: newest posts + site text for coaches with a message due.
5. [ ] Writer: Claude cloud routine, skill section 13 rules (unique shape, gap from what they teach, Hormozi + Cardone + build check).
6. [x] (8 Dec 04:10 UTC, Ayo "deploy": worker version 40f0a9dd live, LI_SECRET on worker + GitHub secrets LI_SECRET and LI_PAGE_URL, env lines in linkedin.yml, KV li seeded with Ninia + Caroline message 2 as queued, live /m/li/state read back; bad key gives 404) Outbox page: LinkedIn drafts, approve/edit/deny, NO auto send.
7. [~] (8 Dec: linkedin/sender.py + linkedin.yml schedule Mon to Fri 14:10 UTC + up to 40 min random; login saved state/linkedin_browser.enc; read only check run 47952708966 OK; dry run 47953972651 OK, both threads opened, last message mine, screenshots looked at; LIVE typing/Send/read back first runs 9 Dec) Sender: Playwright + saved LinkedIn login (login_once), exit node required, scattered start, minutes between people, profile open + scroll + human typing, read back, stop day on warning/CAPTCHA/login wall + email.
8. [ ] Reply watcher: inbox read each run, pause sequence, email Ayo, reply draft on page.
9. [~] Dry run DONE 8 Dec. Live: the 2 approved message 2s (outbox) go out by the 9 Dec schedule; read back both threads after.
10. [ ] First unattended day checked.
