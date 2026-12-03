/**
 * Gmail sender + reply watcher (3 Dec 2026, Ayo "start building the gmail sender and then the reply watcher").
 * The SAME file goes into one Apps Script project in each of the 10 Scouting Gmail accounts.
 *
 * sendDue()    every 5 min: sends only rows of tab "Send queue" whose From is THIS account, Status "queued" and
 *              Send at (UTC) has come (gmail_plan.py fills that tab from drafts Ayo ticked). Writes back Status sent,
 *              message id, thread id, and appends to tab "Gmail Sent" (read by contacted.py so nobody is emailed twice).
 * watchReplies() every 15 min: any mail into this inbox from a person we emailed goes to tab "Gmail Replies"
 *              (Kind reply / auto / bounce). A real reply cancels that person's queued rows. The DM sender reads
 *              that tab and never DMs someone who replied.
 *              Every real reply is also emailed to Ayo (Sender control B2), with a link to the thread.
 * setup()      run once by hand: makes the two triggers.
 * Follow ups (Kind fu1/fu2/fu3) always reply inside the first email's thread; with no Thread id the thread is found
 *              by subject in Sent; if it cannot be found the row fails and nothing is sent as a new email.
 *
 * Safety, all checked again at send time: tab "Sender control" cell B1 must be TRUE (Ayo's off switch);
 * Monday to Friday; 15:00 to 20:00 Lagos; a row more than 3 hours late is marked missed, never sent; at most
 * MAX_PER_DAY sends per account per day; never send to someone who wrote to this inbox or is in Gmail Replies or
 * Never Contact; a lock and a "sending" mark stop double sends.
 */
var SHEET_ID = '1yfEid4GSL6QuSMENqyLqhn1Vy1Pga6OA_xorsNla31Q';
var MAX_PER_DAY = 15;
var LATE_LIMIT_MIN = 180;
var SENDER_NAME = 'Ayo Adesina';
var LAGOS_OFFSET_H = 1;

function ss_() { return SpreadsheetApp.openById(SHEET_ID); }
function me_() { return Session.getEffectiveUser().getEmail().toLowerCase(); }
function nowIso_() { return new Date().toISOString().slice(0, 16) + 'Z'; }

function table_(name) {
  var sh = ss_().getSheetByName(name);
  if (!sh) return null;
  var v = sh.getDataRange().getValues();
  var head = v[0].map(String);
  var col = {};
  head.forEach(function (h, i) { col[h] = i; });
  return { sh: sh, head: head, col: col, rows: v.slice(1) };
}

function ensureTab_(name, head) {
  var ss = ss_();
  var sh = ss.getSheetByName(name);
  if (!sh) { sh = ss.insertSheet(name); sh.appendRow(head); sh.setFrozenRows(1); }
  return sh;
}

// appends one row by column name; adds any missing column at the end so an existing tab keeps its own order
function appendByHead_(name, head, obj) {
  var sh = ensureTab_(name, head);
  var cur = sh.getRange(1, 1, 1, Math.max(1, sh.getLastColumn())).getValues()[0].map(String);
  Object.keys(obj).forEach(function (k) {
    if (cur.indexOf(k) < 0) { cur.push(k); sh.getRange(1, cur.length).setValue(k); }
  });
  sh.appendRow(cur.map(function (h) { return obj[h] !== undefined ? obj[h] : ''; }));
}

function switchOn_() {
  var sh = ss_().getSheetByName('Sender control');
  if (!sh) return false;
  return String(sh.getRange('B1').getValue()).toUpperCase() === 'TRUE';
}

function lagos_(d) { return new Date(d.getTime() + LAGOS_OFFSET_H * 3600 * 1000); }

function emailsIn_(name, cols) {
  var t = table_(name), out = {};
  if (!t) return out;
  t.rows.forEach(function (r) {
    cols.forEach(function (c) {
      if (t.col[c] === undefined) return;
      String(r[t.col[c]] || '').toLowerCase().replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, function (e) { out[e] = 1; });
    });
  });
  return out;
}

function blockedSet_() {
  var b = emailsIn_('Gmail Replies', ['Email']);
  var t = table_('Contacted');
  if (t && t.col['Never contact'] !== undefined) {
    t.rows.forEach(function (r) {
      if (String(r[t.col['Never contact']]) === 'YES') b[String(r[t.col['Email']]).toLowerCase()] = 1;
    });
  }
  ['Replied Yes', 'Replied No'].forEach(function (n) {
    var e = emailsIn_(n, ['Email', 'From']);
    for (var k in e) b[k] = 1;
  });
  return b;
}

function sendDue() {
  var lock = LockService.getUserLock();
  if (!lock.tryLock(20000)) return;
  try {
    if (!switchOn_()) return;
    var now = new Date(), lg = lagos_(now);
    var dow = lg.getUTCDay(), hr = lg.getUTCHours();
    if (dow === 0 || dow === 6 || hr < 15 || hr >= 20) return;
    var t = table_('Send queue');
    if (!t) return;
    var me = me_(), c = t.col, today = lg.toISOString().slice(0, 10);
    var sentToday = 0;
    t.rows.forEach(function (r) {
      var at = String(r[c['Sent at (UTC)']] || '');
      if (String(r[c['From']]).toLowerCase() === me && String(r[c['Status']]) === 'sent' && at &&
          lagos_(new Date(at)).toISOString().slice(0, 10) === today) sentToday++;
    });
    var blocked = null;
    for (var i = 0; i < t.rows.length; i++) {
      var r = t.rows[i], rowNo = i + 2;
      if (String(r[c['From']]).toLowerCase() !== me || String(r[c['Status']]) !== 'queued') continue;
      var due = new Date(String(r[c['Send at (UTC)']]));
      if (isNaN(due.getTime()) || due > now) continue;
      var cell = function (name) { return t.sh.getRange(rowNo, c[name] + 1); };
      if ((now - due) / 60000 > LATE_LIMIT_MIN) { cell('Status').setValue('missed'); cell('Note').setValue('over 3 hours late, not sent'); continue; }
      if (sentToday >= MAX_PER_DAY) { cell('Note').setValue('daily cap reached'); break; }
      var to = String(r[c['To']]).trim().toLowerCase();
      blocked = blocked || blockedSet_();
      if (blocked[to] || GmailApp.search('from:' + to, 0, 1).length) {
        cell('Status').setValue('cancelled reply'); cell('Note').setValue('person already wrote to us'); continue;
      }
      var body = String(r[c['Body']]), subj = String(r[c['Subject']]);
      if (!to || !subj || !body || !/\nAyo\s*$/.test(body)) { cell('Status').setValue('failed'); cell('Note').setValue('row incomplete'); continue; }
      cell('Status').setValue('sending');
      SpreadsheetApp.flush();
      try {
        var threadId = String(r[c['Thread id']] || '');
        var isFu = /^fu|^followup/i.test(String(r[c['Kind']] || ''));
        if (isFu && !threadId) threadId = findThread_(to, subj);   // follow ups must reply inside the first email's thread
        if (isFu && !threadId) throw new Error('first email thread not found, follow up not sent');
        var msg;
        if (threadId) {   // follow up: reply inside the first email's thread
          var th = GmailApp.getThreadById(threadId);
          // a proper reply: same thread, To = the coach, In-Reply-To/References = our first email (Gmail API).
          // (createDraftReply goes to the last sender, which is us; reply all copies us too: both tested 3 Dec.)
          var mine = th.getMessages().filter(function (x) { return String(x.getFrom()).toLowerCase().indexOf(me) >= 0; });
          if (!mine.length) throw new Error('no message of ours in the thread, follow up not sent');
          msg = sendReply_(th.getId(), mine[0], to, subj, body);
        } else {
          msg = GmailApp.createDraft(to, subj, body, { name: SENDER_NAME }).send();
        }
        var at = nowIso_();
        cell('Status').setValue('sent');
        cell('Sent at (UTC)').setValue(at);
        cell('Message id').setValue(msg.getId());
        cell('Thread id').setValue(msg.getThread().getId());
        appendByHead_('Gmail Sent', ['Email', 'Website', 'Business', 'Sent on', 'From', 'Kind', 'Queue id'],
          { 'Email': to, 'Sent on': at.slice(0, 10), 'From': me, 'Kind': String(r[c['Kind']]), 'Queue id': String(r[c['Id']]) });
        sentToday++;
      } catch (e) {
        cell('Status').setValue('failed');
        cell('Note').setValue(String(e).slice(0, 300));
      }
      SpreadsheetApp.flush();
    }
  } finally {
    lock.releaseLock();
  }
}

function sendReply_(threadId, orig, to, subj, body) {
  var mid = orig.getHeader('Message-ID') || orig.getHeader('Message-Id');
  if (!mid) throw new Error('first email has no Message-ID, follow up not sent');
  var b64 = function (s) { return Utilities.base64Encode(s, Utilities.Charset.UTF_8); };
  var raw = 'From: "' + SENDER_NAME + '" <' + me_() + '>\r\n' + 'To: ' + to + '\r\n' +
    'Subject: =?UTF-8?B?' + b64(subj) + '?=\r\n' + 'In-Reply-To: ' + mid + '\r\n' + 'References: ' + mid + '\r\n' +
    'MIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n' + b64(body);
  var res = Gmail.Users.Messages.send({ raw: Utilities.base64EncodeWebSafe(raw, Utilities.Charset.UTF_8), threadId: threadId }, 'me');
  if (res.threadId !== threadId) console.log('follow up left the thread');
  return GmailApp.getMessageById(res.id);
}

// the thread of the first email this account sent to `to` (subject match without Re:), else the oldest one to them
function findThread_(to, subj) {
  var want = String(subj || '').replace(/^\s*re:\s*/i, '').trim().toLowerCase();
  var th = GmailApp.search('in:sent to:' + to, 0, 20);
  for (var i = 0; i < th.length; i++) {
    if (String(th[i].getFirstMessageSubject() || '').trim().toLowerCase() === want) return th[i].getId();
  }
  return th.length ? th[th.length - 1].getId() : '';
}

// Ayo 3 Dec ("proceed" on the reply alert): every real reply is emailed to the addresses in Sender control B2
function alertTo_() {
  var sh = ss_().getSheetByName('Sender control');
  return sh ? String(sh.getRange('B2').getValue() || '').trim() : '';
}

function sendAlert_(a) {
  var to = alertTo_();
  if (!to) return;
  var link = 'https://mail.google.com/mail/?authuser=' + encodeURIComponent(a.account) + '#all/' + a.thread;
  var body = 'A coach replied to a cold email.\n\n' +
    'We wrote to: ' + a.email + '\n' + 'Reply came from: ' + a.from + '\n' + 'Inbox: ' + a.account + '\n' +
    'Subject: ' + a.subject + '\n\n' + 'What they wrote (start):\n' + a.snippet + '\n\n' +
    'Open the thread: ' + link + '\n\n' +
    'Their other queued emails are cancelled and they get no DMs.';
  GmailApp.sendEmail(to, 'Coach replied: ' + a.from, body, { name: 'Coach reply alert' });
}

var AUTO_RE = /out of (the )?office|automatic reply|auto.?reply|away from|on vacation|on leave|autoresponder|thank you for (your )?(email|message|reaching)/i;

function addrs_(s) { return (String(s || '').toLowerCase().match(/[\w.+-]+@[\w-]+\.[\w.-]+/g) || []); }

// A coach often answers from another address than the one we wrote to (Betty and Cathy did, 2 Dec), so a reply is ANY
// incoming message in a thread where this account wrote to someone we emailed; it is logged under the address we wrote to
// (Email) and the address it came from (From). Both stop DMs.
function watchReplies() {
  var lock = LockService.getUserLock();
  if (!lock.tryLock(20000)) return;
  try {
    var me = me_();
    var q = table_('Send queue');
    var ours = {};   // every address this account has emailed (queue + Gmail Sent)
    if (q) q.rows.forEach(function (r) {
      if (String(r[q.col['From']]).toLowerCase() === me && String(r[q.col['Status']]) === 'sent') ours[String(r[q.col['To']]).toLowerCase()] = 1;
    });
    var gs = table_('Gmail Sent');
    if (gs) gs.rows.forEach(function (r) { if (String(r[gs.col['From']]).toLowerCase() === me) ours[String(r[gs.col['Email']]).toLowerCase()] = 1; });
    var props = PropertiesService.getUserProperties();
    var seen = JSON.parse(props.getProperty('seen') || '{}');
    var RH = ['Email', 'From', 'Account', 'Received (UTC)', 'Kind', 'Subject', 'Snippet', 'Thread id', 'Message id'];
    var threads = GmailApp.search('in:anywhere newer_than:3d', 0, 200);   // never filter on in:sent: a reply thread always holds our email
    var replied = {};
    threads.forEach(function (th) {
      var msgs = th.getMessages();
      var lead = '';   // the person this account wrote to in this thread
      msgs.forEach(function (m) {
        if (addrs_(m.getFrom())[0] !== me) return;
        addrs_(m.getTo() + ',' + m.getCc()).forEach(function (e) { if (!lead && ours[e]) lead = e; });
      });
      msgs.forEach(function (m) {
        var id = m.getId();
        if (seen[id]) return;
        var from = addrs_(m.getFrom())[0] || '';
        if (!from || from === me) return;
        var kind = '', who = '', subj = m.getSubject() || '';
        if (/mailer-daemon|postmaster/.test(from)) {
          var failed = addrs_(m.getHeader('X-Failed-Recipients') + ' ' + (m.getPlainBody() || '')).filter(function (e) { return ours[e]; })[0] || lead;
          if (!failed) return;
          who = failed; kind = 'bounce';
        } else if (ours[from] || lead) {
          who = ours[from] ? from : lead;
          var auto = m.getHeader('Auto-Submitted');
          kind = (auto && auto !== 'no') || AUTO_RE.test(subj) ? 'auto' : 'reply';
        } else {
          return;
        }
        seen[id] = 1;
        appendByHead_('Gmail Replies', RH, { 'Email': who, 'From': from, 'Account': me,
          'Received (UTC)': m.getDate().toISOString().slice(0, 16) + 'Z', 'Kind': kind, 'Subject': subj,
          'Snippet': (m.getPlainBody() || '').replace(/\s+/g, ' ').slice(0, 300), 'Thread id': th.getId(), 'Message id': id });
        if (kind === 'reply') {
          replied[who] = 1;
          try {
            sendAlert_({ email: who, from: from, account: me, subject: subj, thread: th.getId(),
              snippet: (m.getPlainBody() || '').replace(/\s+/g, ' ').slice(0, 500) });
          } catch (e) { console.log('alert failed: ' + e); }
        }
        if (kind === 'bounce' && q) markQueue_(q, who, 'sent', 'bounced');
      });
    });
    if (q) for (var w in replied) markQueue_(q, w, 'queued', 'cancelled reply');
    var keys = Object.keys(seen);
    if (keys.length > 2000) { var keep = {}; keys.slice(-1000).forEach(function (k) { keep[k] = 1; }); seen = keep; }
    props.setProperty('seen', JSON.stringify(seen));
  } finally {
    lock.releaseLock();
  }
}

function markQueue_(q, email, fromStatus, toStatus) {
  q.rows.forEach(function (r, i) {
    if (String(r[q.col['To']]).toLowerCase() === email && String(r[q.col['Status']]) === fromStatus) {
      q.sh.getRange(i + 2, q.col['Status'] + 1).setValue(toStatus);
      r[q.col['Status']] = toStatus;
    }
  });
}

function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('sendDue').timeBased().everyMinutes(5).create();
  ScriptApp.newTrigger('watchReplies').timeBased().everyMinutes(15).create();
  return 'triggers set for ' + me_();
}
