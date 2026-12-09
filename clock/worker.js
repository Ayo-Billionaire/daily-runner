// runner-clock (17 Nov 2026). GitHub never fired the dm-sender schedule on this repo, so this Worker is the clock.
// Every minute (UTC; the DM jobs weekdays only, finder and tick every day):
//  1. starts the workflow due at this minute (12:35 sync, send slots from config.json slots_utc, 22:45 summary),
//     but SKIPS a send slot while another send run is still running or waiting (two runs at once broke the state save);
//  2. a run still waiting for an ubuntu-slim machine after 4 minutes is cancelled and restarted on ubuntu-24.04
//     (slim had no free machine on 17 Nov; standard minutes cost 4x, so slim stays the first choice).
const SLOTS = ["13:04", "13:31", "13:57", "14:26", "14:49", "15:18", "15:44", "16:13", "16:37", "17:06", "17:33", "17:58", "18:27", "18:51", "19:19", "19:46", "20:12", "20:41", "21:07", "21:36"];
const REPO = 'Ayo-Billionaire/daily-runner'; // same name the repo URL shows
const FALLBACK = 'ubuntu-24.04';
// 17 Nov 2026 18:51 UTC: GitHub refused ubuntu-slim with "recent account payments have failed or your spending limit needs
// to be increased"; ubuntu-24.04 runs fine. Start on 24.04 until the owner's billing page says slim is covered.
const FIRST = 'ubuntu-24.04';

function gh(env, path, init = {}, repo = REPO) {
  return fetch(`https://api.github.com/repos/${repo}${path}`, { ...init,
    headers: { Authorization: 'Bearer ' + env.GH_DISPATCH_TOKEN, Accept: 'application/vnd.github+json',
               'User-Agent': 'runner-clock', 'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json' } });
}

async function note(env, msg) { console.log(msg); }

async function dispatch(env, wf, inputs, repo = REPO) {
  const r = await gh(env, `/actions/workflows/${wf}/dispatches`, { method: 'POST', body: JSON.stringify({ ref: 'main', inputs }) }, repo);
  await note(env, `${new Date().toISOString()} dispatch ${repo} ${wf} ${JSON.stringify(inputs)} -> ${r.status}`);
  return r.status;
}

async function activeRuns(env, wf) {
  const out = [];
  for (const st of ['in_progress', 'queued', 'waiting', 'pending']) {
    const r = await gh(env, `/actions/workflows/${wf}/runs?status=${st}&per_page=10`);
    if (r.ok) out.push(...(await r.json()).workflow_runs);
  }
  return out;
}

async function rescueStuck(env, wf, inputs, now) {
  // A run whose job never got a machine: status queued, older than 4 min, its job still queued on ubuntu-slim.
  const r = await gh(env, `/actions/workflows/${wf}/runs?status=queued&per_page=5`);
  if (!r.ok) return;
  for (const run of (await r.json()).workflow_runs) {
    if (now - Date.parse(run.created_at) < 4 * 60000) continue;
    const j = await gh(env, `/actions/runs/${run.id}/jobs`);
    if (!j.ok) continue;
    const jobs = (await j.json()).jobs || [];
    const waitingSlim = jobs.length > 0 && jobs.every(x => x.status === 'queued' && (x.labels || []).includes('ubuntu-slim'));
    if (!waitingSlim) continue;
    const c = await gh(env, `/actions/runs/${run.id}/cancel`, { method: 'POST' });
    await note(env, `cancel stuck slim run ${run.id} -> ${c.status}`);
    await dispatch(env, wf, { ...inputs, runner: FALLBACK });
  }
}

const SEND = { limit: '10', dry_run: 'false', force: 'false', only: '' };

// 22 Nov 2026: GitHub's own schedule has never fired on this repo, so the lead finder and the approval tick start here too, every
// day of the week. Tick slots (UTC): 11:30 lands before the 12:35 DM sync, 17:30 and 21:30 catch the rest of the day.
const TICKS = ['11:30', '17:30', '21:30'];
// 2 Dec 2026 (Ayo "proceed"): 2 runs x 6 = 12 a day could not cover 13 due on 2 Dec and 17 on 3 Dec. Four runs x 6 = 24 a day.
// A run keeps its human pace (70 to 200 s between coaches, about 18 min), so more runs, not bigger ones: each slot sits just
// after a send slot and ends before the next one (13:57/14:26, 15:18/15:44, 16:37/17:06, 18:27/18:51), and clear of the
// 17:30 tick, so no send or tick is cancelled in the shared "runner" queue.
const CIRCLE_ACT = ['14:00', '15:20', '16:40', '18:40'];

function due(d) {
  const day = d.getUTCDay();
  const hm = d.toISOString().slice(11, 16);
  const out = [];
  if (hm === '04:23') out.push(['leads.yml', null]);
  // 3 Dec 2026 (Ayo: "we can remove lumina since we are now using gmail"): the Lumina approval tick no longer runs.
  // 30 Nov 2026 Threads relationship circle, every day: read posts 12:50, the writer routine plans at 13:13, touches at 15:20 and 18:40.
  if (hm === '12:50') out.push(['circle.yml', { job: 'read', limit: '12', dry_run: 'false' }]);
  if (CIRCLE_ACT.includes(hm)) out.push(['circle.yml', { job: 'act', limit: '6', dry_run: 'false' }]);
  // 1 Dec 2026 (Ayo: "how will you remember to do it if i am not available?"): read-only check of every touch logged today,
  // after the 18:40 act; emails Ayo the result every day, problems first.
  if (hm === '19:30') out.push(['circle.yml', { job: 'check', limit: '12', dry_run: 'false' }]);
  // 2 Dec 2026 (Ayo: "check the one that suits the criteria and add it"): read-only intake from the lead sheet + Threads search,
  // 10:30 is clear of the 04:23 finder and the 11:30 tick. 8 Dec 2026 (Ayo): coaches AND service business owners, US/UK/Europe,
  // 10 a day (week cap 70 in intake.py), likes and comments only.
  if (hm === '10:30') out.push(['circle.yml', { job: 'intake', limit: '10', dry_run: 'false' }]);
  // 8 Dec 2026 X circle (Ayo: "yes, build it"): same people on X, likes + replies, ramped daily caps in xcircle.py.
  // xintake/xfind/xread use only TwitterAPI.io (a few minutes, no phone). 12:00 and 12:15 sit after the 11:30 tick and before
  // the 12:35 sync; xread 13:25 after the 12:50 Threads read; the X writer routine plans at 13:43.
  // 9 Dec 2026 later: moved to the morning (xintake 05:50, xfind 06:05, xread 06:20 UTC, writer 06:43 UTC = 7:43 Lagos) so a
  // Chrome run can happen any time after 7:45 Lagos. 9 Dec 2026 (Ayo: "lets do chrome"): X answers 403 to the runner browser, so xact/xcheck are NOT on the
  // clock; Claude carries out the plans in the Studying Chrome profile (xcircle.py xtodo / xdone).
  if (hm === '05:50') out.push(['circle.yml', { job: 'xintake', limit: '5', dry_run: 'false' }]);
  if (hm === '06:05') out.push(['circle.yml', { job: 'xfind', limit: '60', dry_run: 'false' }]);
  if (hm === '06:20') out.push(['circle.yml', { job: 'xread', limit: '60', dry_run: 'false' }]);
  // 2 Dec 2026 one-off cloud tests of the finder fix (4e1fb11) and the first real intake, in the only clear window of a weekday:
  // after the 21:36 send, and intake after the 22:45 summary so it never cancels a waiting summary in the shared queue.
  if (d.toISOString().slice(0, 10) === '2026-12-02') {
    if (hm === '21:40') out.push(['leads.yml', null]);
    if (hm === '23:30') out.push(['circle.yml', { job: 'intake', limit: '2', dry_run: 'false' }]);
  }
  if (day === 0 || day === 6) return out;
  if (hm === '12:35') out.push(['daily.yml', { job: 'sync' }]);
  if (hm === '22:45') out.push(['daily.yml', { job: 'summary' }]);
  if (SLOTS.includes(hm)) out.push(['send.yml', SEND]);
  return out;
}

// 26 Nov 2026 (Ayo: "why the fuck was it skipped? fix it"): GitHub's own schedule skipped the posting jobs as well
// (autopost feed ran 1 of 5 timed slots, cards 0 of 1, billio-videos pipeline 0 of 1). This clock starts them now, at the
// same minutes their yml schedules used; those schedules are removed so nothing runs twice. Every day of the week.
function others(d) {
  const h = d.getUTCHours(), m = d.getUTCMinutes(), out = [];
  if (m === 23 && h % 3 === 1) out.push(['Ayo-Billionaire/autopost', 'feed.yml']);
  if (m === 41 && h % 3 === 2) out.push(['Ayo-Billionaire/autopost', 'cards.yml']);
  // The clock always starts it; the video lane pauses itself with the STOP file in billio-data (plan.py exits on it).
  if (m === 23) out.push(['Ayo-Billionaire/billio-videos', 'pipeline.yml']);
  if (m === 41 && h === 2 && d.getUTCDay() === 0) out.push(['Ayo-Billionaire/billio-videos', 'pictures.yml']);
  return out;
}

async function tick(env, when) {
  for (const [repo, wf] of others(new Date(when))) await dispatch(env, wf, {}, repo);
  for (const [wf, inputs] of due(new Date(when))) {
    if (wf === 'send.yml') {
      const busy = await activeRuns(env, 'send.yml');
      if (busy.length) { await note(env, `skip send slot: run ${busy[0].id} still ${busy[0].status}`); continue; }
    }
    await dispatch(env, wf, inputs === null ? {} : { ...inputs, runner: FIRST });
  }
  await rescueStuck(env, 'send.yml', SEND, when);
  await rescueStuck(env, 'daily.yml', { job: 'sync' }, when);
}

export default {
  async scheduled(ev, env, ctx) { ctx.waitUntil(tick(env, ev.scheduledTime)); },
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname === '/next') {
      const now = new Date(); const list = [];
      for (let m = 0; m < 60 * 24 * 3 && list.length < 12; m++) {
        const d = new Date(Math.ceil(now.getTime() / 60000) * 60000 + m * 60000);
        for (const [wf] of due(d)) list.push(`${d.toISOString().slice(0, 16)}Z ${wf}`);
        for (const [repo, wf] of others(d)) list.push(`${d.toISOString().slice(0, 16)}Z ${repo.split('/')[1]} ${wf}`);
      }
      return new Response(list.join('\n'));
    }
    return new Response('runner-clock ok');
  },
};
