// Growth Studio: two tabs (YouTube, Instagram), one Autopilot switch, a gear for Settings. Plain JS, no build.
// No reloads: each tab is built once and kept alive; data refreshes patch only the parts (and keyed rows) whose HTML
// changed, never a node that holds focus or a form with unsaved typing. Jobs are polled via /api/pulse and update only
// their badge. Videos play in a modal; thumbnails are made in the designer modal.
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const num = (n) => (n === null || n === undefined || n === '' ? '–' : Number(n).toLocaleString());
const pct = (x) => (x === null || x === undefined ? '–' : `${(x * 100).toFixed(1)}%`);
const mb = (b) => `${(b / 1e6).toFixed(2)} MB`;
const when = (t) => (t ? new Date(typeof t === 'number' ? t * 1000 : t).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}) : '');
const clock = (s) => (s === null || s === undefined ? '' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`);
const words = (t) => (t || '').replace(/[*_]/g, ' ').split(/\s+/).filter(Boolean).length;
const S = {state: null, settings: null, yt: null, ig: null, open: new Set(), uploads: {}, zoom: new Set(), watch: new Map(),
  stamps: {}, busy: '', picked: {}, route: null, built: {}, scroll: {}};

async function api(method, path, body) {
  const opt = {method, headers: {'X-Reel': '1'}};
  if (body !== undefined) {
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

async function upload(path, file) {
  const r = await fetch(path, {method: 'POST', headers: {'X-Reel': '1', 'Content-Type': file.type || 'application/octet-stream'}, body: file});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

function toast(msg, err = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast' + (err ? ' err' : '');
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), err ? 9000 : 3500);
}

// run an action; `after` refreshes only what it changed (no page render)
async function run(fn, okMsg, after) {
  try {
    const r = await fn();
    if (okMsg) toast(okMsg);
    if (after) await after(r);
    kick();
    return r;
  } catch (e) {
    toast(e.message, true);
    return null;
  }
}

// --- partial DOM updates ---------------------------------------------------------------------------------------------

const hash = (s) => { let x = 5381; for (let i = 0; i < s.length; i++) x = ((x << 5) + x + s.charCodeAt(i)) | 0; return String(x); };
const isField = (el) => el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName);

function editing(el) {
  const a = document.activeElement;
  return (isField(a) && el.contains(a)) || !!el.querySelector('form[data-dirty]') || (el.matches && el.matches('form[data-dirty]'));
}

// replace el's content only when the HTML changed and nobody is typing in it
function setHTML(el, html, force = false) {
  if (!el) return false;
  const k = hash(html);
  if (el.dataset.h === k) return true;
  if (!force && editing(el)) { el.dataset.stale = '1'; return false; }
  el.innerHTML = html;
  el.dataset.h = k;
  delete el.dataset.stale;
  return true;
}

const part = (key) => $(`[data-part="${key}"]`);
const setPart = (key, html, force) => setHTML(part(key), html, force);

// keyed rows: each row = <div data-key><div class="sum">summary</div><div class="more">kept as is</div></div>
function reconcile(box, rows, empty = '') {
  if (!box) return;
  const keys = new Set(rows.map((r) => r.key));
  for (const el of [...box.children]) if (!el.dataset.key || !keys.has(el.dataset.key)) { if (!el.dataset.key || !editing(el)) el.remove(); }
  let prev = null;
  for (const r of rows) {
    let el = [...box.children].find((c) => c.dataset.key === r.key);
    if (!el) {
      el = document.createElement('div');
      el.dataset.key = r.key;
      el.className = r.cls || '';
      el.innerHTML = '<div class="sum"></div><div class="more"></div>';
    }
    setHTML(el.firstElementChild, r.html);
    if (r.cls !== undefined) el.className = r.cls;
    const want = prev ? prev.nextElementSibling : box.firstElementChild;
    if (want !== el) box.insertBefore(el, want);
    prev = el;
  }
  if (!rows.length && empty && !box.querySelector('[data-key]')) setHTML(box, empty);
}

// --- jobs: badges with live seconds, cancel, errors --------------------------------------------------------------------

const TERMINAL = ['done', 'draft', 'applied', 'failed', 'cancelled', 'rejected'];

function jobBadge(j, label) {
  if (!j) return '';
  const cancel = `<button class="link" data-act="cancel-job" data-id="${j.id}">cancel</button>`;
  if (j.status === 'queued') return `<span class="pill busy">${esc(label)}: waiting for its turn · <b data-since="${j.created_at}"></b></span> ${cancel}`;
  if (j.status === 'running') {
    return `<span class="pill busy">${esc(label)}… <b data-since="${j.started_at || j.created_at}"></b></span> ${cancel}
      ${j.last ? `<span class="small muted last">${esc(j.last)}</span>` : ''}`;
  }
  if (j.status === 'failed') return `<span class="pill bad">${esc(label)} failed</span> <details class="inline"><summary>why</summary><pre>${esc(j.log_tail || 'no details')}</pre></details>`;
  if (j.status === 'cancelled') return `<span class="pill">${esc(label)} cancelled</span>`;
  return `<span class="pill good">${esc(label)}: done in ${j.elapsed}s</span>`;
}

// follow a job: its badge part is patched on every pulse; onDone runs once when it ends
function watch(job, label, partKey, onDone) {
  if (!job) return;
  const id = typeof job === 'object' ? job.id : job;
  S.watch.set(id, {label, part: partKey, onDone});
  if (typeof job === 'object') tickJob(job);
  kick();
}

function tickJob(j) {
  const w = S.watch.get(j.id);
  if (!w) return;
  if (w.part) setPart(w.part, jobBadge(j, w.label), true);
  if (TERMINAL.includes(j.status)) {
    S.watch.delete(j.id);
    if (j.status === 'failed') toast(`${w.label} failed: ${(j.log_tail || '').split('\n').filter(Boolean).slice(-1)[0] || 'see the details'}`, true);
    if (w.onDone) w.onDone(j);
  }
}

setInterval(() => {
  const now = Date.now() / 1000;
  for (const b of $$('[data-since]')) b.textContent = `${Math.max(0, Math.round(now - Number(b.dataset.since)))}s`;
}, 1000);

// --- pulse: cheap change stamps; refresh only what changed ------------------------------------------------------------

async function pulse() {
  clearTimeout(S.pulseTimer);
  try {
    const p = await api('GET', `/api/pulse?jobs=${[...S.watch.keys()].join(',')}`);
    for (const j of Object.values(p.jobs)) tickJob(j);
    if (p.autopilot !== S.state.autopilot) { S.state.autopilot = p.autopilot; paintAutopilot(); }
    const busy = p.busy.slice().sort().join(',');
    const changed = (k, v) => { const s = JSON.stringify(v); const c = S.stamps[k] !== undefined && S.stamps[k] !== s; S.stamps[k] = s; return c; };
    const ytChanged = ['week', 'videos', 'uploads', 'comments', 'ideas'].map((k) => changed(k, p.stamps[k])).some(Boolean) || busy !== S.busy;
    const igChanged = changed('reels', p.stamps.reels);
    S.busy = busy;
    if (ytChanged) S.ytStale = true;
    if (igChanged) S.igStale = true;
    if (S.route === 'youtube' && (S.ytStale || staleParts())) await loadYouTube();
    if (S.route === 'instagram' && (S.igStale || staleParts())) await loadInstagram();
    S.pulseTimer = setTimeout(pulse, S.watch.size || p.busy.length || Object.keys(S.uploads).length ? 2500 : 15000);
  } catch (e) {
    S.pulseTimer = setTimeout(pulse, 15000);
  }
}
const kick = () => { clearTimeout(S.pulseTimer); S.pulseTimer = setTimeout(pulse, 400); };
const staleParts = () => !!$('[data-stale]') && !editing($('#main'));

// --- modals -----------------------------------------------------------------------------------------------------------

function openModal(html, cls = '') {
  closeModal();
  const m = document.createElement('div');
  m.id = 'modal';
  m.className = 'modal-back';
  m.innerHTML = `<div class="modal ${cls}" role="dialog" aria-modal="true"><button class="modal-x" data-act="close-modal" aria-label="Close">×</button>${html}</div>`;
  document.body.appendChild(m);
  document.body.classList.add('modal-open');
  return m.firstElementChild;
}

function closeModal() {
  const m = $('#modal');
  if (!m) return;
  for (const v of $$('video', m)) { v.pause(); v.removeAttribute('src'); v.load(); }
  m.remove();
  document.body.classList.remove('modal-open');
  S.designer = null;
}

function play(src, title) {
  openModal(`<h3>${esc(title || '')}</h3><video src="${esc(src)}" controls autoplay preload="metadata" class="player"></video>`, 'video-modal');
}

// --- YouTube ------------------------------------------------------------------------------------------------------

function setupGuide(yt) {
  return `
    <ol class="steps">
      <li><b>Create a Google Cloud project.</b> Open <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noopener">console.cloud.google.com → New project</a>, any name (e.g. "reel studio"). Free, no billing.</li>
      <li><b>Turn on three YouTube APIs.</b> In that project: APIs &amp; Services → Library → enable <b>YouTube Data API v3</b>, <b>YouTube Analytics API</b> and <b>YouTube Reporting API</b>.</li>
      <li><b>Set up the consent screen.</b> <a href="https://console.cloud.google.com/apis/credentials/consent" target="_blank" rel="noopener">OAuth consent screen</a> (or Google Auth Platform): type <b>External</b>, an app name, your email, and add <b>yourself as a test user</b>.</li>
      <li><b>Create the key and paste it here.</b> Credentials (Clients) → Create → <b>OAuth client ID</b> → <b>Desktop app</b> → Download JSON. Open the file, copy everything, paste it below:
        <form data-form="yt-client"><textarea name="json" rows="4" placeholder='{"installed": {"client_id": "…", "client_secret": "…", …}}'></textarea>
          <div class="row"><button>Save the key</button>${yt.client ? '<span class="pill good">key saved</span>' : ''}</div></form></li>
    </ol>
    <div class="row"><button class="primary big" data-act="yt-connect" ${yt.client ? '' : 'disabled'}>Connect YouTube</button>
      <span class="small muted">Google asks which account to use: pick your channel's. While the app is in "Testing", Google asks you to connect again every 7 days.</span></div>`;
}

function delta(a, b, fmt = num) {
  if (a === null || a === undefined || b === null || b === undefined || b === 0) return '<span class="muted small">vs last week: –</span>';
  const d = (a - b) / Math.abs(b);
  return `<span class="small ${d >= 0 ? 'up' : 'down'}">${d >= 0 ? '▲' : '▼'} ${Math.abs(d * 100).toFixed(0)}%</span> <span class="muted small">(${fmt(b)} last week)</span>`;
}

function weekHTML(o) {
  const w = o.week, yt = o.youtube;
  const cards = w ? [['Views', w.this.views, w.last.views, num], ['Watch hours', w.this.watch_hours, w.last.watch_hours, num],
    ['Subscribers', w.this.subscribers, w.last.subscribers, (x) => (x > 0 ? '+' : '') + num(x)],
    ['Click rate', w.this.click_rate, w.last.click_rate, pct]].map(([l, a, b, f]) => `
      <div class="stat"><div class="l">${l}</div><div class="v">${f(a)}</div>${delta(a, b, f)}</div>`).join('')
    : '<p class="muted">The numbers appear after the first sync (click rate needs about 2 days more).</p>';
  const actions = o.review && o.review.actions.length ? `<ol>${o.review.actions.slice(0, 3).map((a) => `<li>${esc(typeof a === 'string' ? a : a.title || a.action || JSON.stringify(a))}</li>`).join('')}</ol>`
    : `<p class="muted">${o.busy.includes('weekly_review') ? 'Thinking about your week…' : 'No plan yet.'}</p>`;
  const reminders = o.reminders.map((t) => `<div class="row small"><button class="link" data-act="task-done" data-id="${t.id}">✓</button> ${esc(t.title)}</div>`).join('');
  return `
      <div class="row spread"><h2>This week</h2>
        <span class="small muted">${yt.channel ? esc(yt.channel.title) + ' · ' : ''}updated ${esc(when(yt.last_sync)) || 'never'}
        <button class="link" data-act="sync" ${o.busy.includes('youtube_sync') ? 'disabled' : ''}>${o.busy.includes('youtube_sync') ? 'updating…' : 'update now'}</button></span></div>
      <div class="stats">${cards}</div>
      <div class="row spread"><h3>3 things to do</h3><button class="link" data-act="weekly" ${o.busy.includes('weekly_review') ? 'disabled' : ''}>new plan</button></div>
      ${actions}${reminders}`;
}

function videoRow(v) {
  const lp = v.leave;
  const open = S.open.has(`v-${v.id}`);
  return `<div class="video">
      <button class="thumbbtn" data-act="yt-watch" data-vid="${esc(v.id)}" title="Open on YouTube"><img src="${esc(v.chosen_thumb || v.thumb)}" alt="" loading="lazy"><span>▶</span></button>
      <div><div class="t">${esc(v.title)}</div>
        <div class="small muted">${num(v.views)} views · click rate ${pct(v.ctr)} · ${esc(when(v.published))}${v.privacy && v.privacy !== 'public' ? ` · ${esc(v.privacy)}` : ''}</div>
        ${lp ? `<div class="small">Where people leave: <b>${clock(lp.t)}</b>${lp.line ? ` — “${esc(lp.line)}”` : ''} <span class="muted">(−${(lp.drop * 100).toFixed(0)}%)</span></div>` : ''}</div>
      <div class="row"><button data-act="designer" data-vid="${esc(v.id)}">Thumbnail</button>
        <button data-act="edit-video" data-vid="${esc(v.id)}">${open ? 'Close' : 'Edit'}</button></div></div>`;
}

function uploadRow(u) {
  const open = S.open.has(`up-${u.target_id}`);
  return `<div class="row spread"><span><b>${esc(u.title)}</b> <span class="pill">${u.platform === 'youtube_short' ? 'Short' : 'Long video'}</span>
      ${u.file_exists ? '' : '<span class="pill busy">file not rendered yet</span>'}</span>
      <span class="row">${u.file_exists ? `<button data-act="play" data-src="/media?path=${encodeURIComponent(u.file)}" data-title="${esc(u.title)}">▶</button>` : ''}
        <button data-act="designer" data-item="${u.item_id}">Thumbnail</button>
        <button data-act="toggle-upload" data-target="${u.target_id}" data-item="${u.item_id}">${open ? 'Close' : 'Get it ready'}</button></span></div>`;
}

function commentRow(x) {
  return `<div class="comment"><div class="small muted">${esc(x.author)} on <b>${esc(x.video_title || x.video_id)}</b> · ${esc(when(x.published_at))}${x.note ? ` · ${esc(x.note)}` : ''}</div>
      <q>${esc(x.text)}</q>
      <form data-form="reply" data-id="${esc(x.id)}"><textarea name="text" rows="2" placeholder="${x.status === 'new' ? 'No draft yet: type a reply or press Draft replies' : ''}">${esc(x.draft)}</textarea>
        <div class="row"><button class="primary">Approve &amp; post</button><button type="button" data-act="skip" data-id="${esc(x.id)}">Skip</button></div></form></div>`;
}

function ideasHTML(o) {
  const ideas = o.ideas.list.map((i, n) => `
    <div class="idea"><div class="row spread"><span class="t">${esc(i.title)}</span>
      <button data-act="make-idea" data-n="${n}">Make this</button></div>
      <p>${esc(i.why || '')}</p>
      ${(i.proof || []).length ? `<div class="small muted">Proof: ${(i.proof || []).map((p) => `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a>${p.views ? ` (${num(p.views)} views${p.outlier ? `, ${p.outlier}× their usual` : ''})` : ''}`).join(' · ')}</div>` : ''}</div>`).join('');
  const mine = o.my_ideas.map((it) => `<div class="row small"><span>• ${esc(it.title)}</span><button class="link" data-act="drop-idea" data-id="${it.id}">remove</button></div>`).join('');
  const busy = o.busy.includes('ideas') || o.busy.includes('ideas_research');
  return `${ideas || `<p class="muted">${busy ? 'Looking at what works…' : 'No ideas yet: press Refresh.'}</p>`}
      ${o.ideas.at ? `<p class="small muted">from ${esc(when(o.ideas.at))}</p>` : ''}
      ${mine ? `<h3>Your list</h3>${mine}` : ''}`;
}

function buildYouTube() {
  return `
    <div data-part="yt-connect"></div>
    <section class="panel" data-part="yt-week" data-yt></section>
    <section class="panel" data-yt>
      <h2>Videos</h2>
      <h3>Upload</h3>
      <div data-list="uploads"></div>
      <div data-part="yt-files"></div>
      <h3>On your channel</h3>
      <div data-list="videos"></div>
    </section>
    <section class="panel" data-yt>
      <div class="row spread"><h2>Comments</h2><span data-part="cm-btn"></span></div>
      <p class="small muted" data-part="cm-mode"></p>
      <div data-list="comments"></div>
      <div data-part="cm-auto"></div>
    </section>
    <section class="panel">
      <div class="row spread"><h2>Ideas</h2>
        <form class="row" data-form="ideas"><input name="topic" placeholder="topic (optional)" size="28"><span data-part="ideas-btn"></span></form></div>
      <div data-part="ideas"></div>
    </section>`;
}

async function loadYouTube() {
  const o = await api('GET', '/api/youtube/overview');
  S.yt = o;
  S.ytStale = false;
  const on = o.youtube.connected;
  for (const s of $$('[data-yt]', S.built.youtube)) s.hidden = !on;
  setPart('yt-connect', on ? '' : `<section class="panel row spread"><span>Connect YouTube to publish, see analytics and reply to comments.</span>
      <a href="#/settings/youtube"><button>Set up</button></a></section>`);
  const busyIdeas = o.busy.includes('ideas') || o.busy.includes('ideas_research');
  setPart('ideas-btn', `<button ${busyIdeas ? 'disabled' : ''}>${busyIdeas ? 'Researching…' : 'Refresh'}</button>`);
  setPart('ideas', ideasHTML(o));
  if (!on) return;
  setPart('yt-week', weekHTML(o));
  reconcile($('[data-list="uploads"]'), o.uploads.map((u) => ({key: `up-${u.target_id}`, html: uploadRow(u), cls: 'inner'})),
    '<p class="small muted">Nothing waiting to upload. Shorts from finished Instagram reels show up here by themselves.</p>');
  setPart('yt-files', o.files.length ? `<form class="row" data-form="add-upload"><span class="small muted">Add a finished video:</span>
        <select name="file">${o.files.map((f) => `<option>${esc(f)}</option>`).join('')}</select>
        <select name="platform"><option value="youtube_long">Long video</option><option value="youtube_short">Short</option></select><button>Add</button></form>` : '');
  reconcile($('[data-list="videos"]'), o.videos.map((v) => ({key: `v-${v.id}`, html: videoRow(v)})), '<p class="muted">No videos synced yet.</p>');
  const drafting = o.busy.includes('comment_replies');
  const mode = S.settings && S.settings.comment_replies === 'auto_simple' && S.state.autopilot;
  setPart('cm-btn', `<button data-act="draft-replies" ${drafting || !o.comments.waiting.some((x) => x.status === 'new') ? 'disabled' : ''}>${drafting ? 'Drafting replies…' : 'Draft replies'}</button>`);
  setPart('cm-mode', mode ? 'Short thank-you comments get their reply posted by themselves (shown below with undo). Everything else waits for you.' : 'Every reply waits for your Approve.');
  reconcile($('[data-list="comments"]'), o.comments.waiting.map((x) => ({key: `c-${x.id}`, html: commentRow(x)})), '<p class="muted">No comments waiting. 🎉</p>');
  const auto = o.comments.auto.map((x) => `<div class="row small"><span class="pill good">auto-replied</span> “${esc(x.text)}” → “${esc(x.draft)}” <button class="link" data-act="undo" data-id="${esc(x.id)}">undo</button></div>`).join('');
  setPart('cm-auto', auto ? `<details data-key="auto" ${S.open.has('auto') ? 'open' : ''}><summary>Auto-replied (${o.comments.auto.length})</summary>${auto}</details>` : '');
}

// --- the video editor: current (from YouTube) | suggested (AI), per-field "Use this", checks, Approve ---------------

const FIELDS = [['title', 'Title'], ['description', 'Description'], ['tags', 'Tags']];

function suggestedHTML(vid, j) {
  if (!j || !['draft', 'applied'].includes(j.status)) return '<p class="muted small">Press <b>Improve with AI</b>: it reads the transcript and drafts a better title, description (hook, chapters, hashtags) and tags.</p>';
  const r = j.result || {};
  if (!r.title && !r.description) return `<p class="bad small">The AI answered without a usable draft.</p><details><summary>its answer</summary><pre>${esc(j.draft)}</pre></details>`;
  const val = (k) => (k === 'tags' ? (r.tags || []).join(', ') : r[k] || '');
  return FIELDS.map(([k, l]) => `<div class="sug"><div class="row spread"><label>${l}${k === 'title' ? ` (${val(k).length}/60)` : ''}</label>
      ${val(k) ? `<button type="button" class="link" data-act="use-field" data-vid="${esc(vid)}" data-field="${k}">Use this →</button>` : ''}</div>
      <div class="box ${k === 'description' ? 'tall' : ''}">${esc(val(k)) || '<span class="muted">–</span>'}</div></div>`).join('')
    + (r.why ? `<p class="small muted">Why: ${esc(r.why)}</p>` : '')
    + `<div class="row"><button type="button" class="link" data-act="use-all" data-vid="${esc(vid)}">Use all →</button></div>`;
}

const checksHTML = (cs) => `<ul class="checks">${cs.map((c) => `<li><span class="pill ${c.level === 'pass' ? 'good' : c.level === 'fail' ? 'bad' : 'busy'}">${c.level === 'pass' ? 'ok' : c.level === 'fail' ? 'fix' : 'tip'}</span> ${esc(c.label)} <span class="small muted">${esc(c.detail)}</span></li>`).join('')}</ul>`;

async function openVideoEditor(vid) {
  const row = $(`[data-key="v-${CSS.escape(vid)}"]`);
  if (!row) return;
  const more = row.querySelector('.more');
  if (S.open.has(`v-${vid}`)) {
    if (editing(more) && !confirm('Close the editor? Your unsaved changes are lost.')) return;
    S.open.delete(`v-${vid}`);
    more.innerHTML = '';
    setHTML(row.firstElementChild, videoRow(S.yt.videos.find((v) => v.id === vid)));
    return;
  }
  S.open.add(`v-${vid}`);
  setHTML(row.firstElementChild, videoRow(S.yt.videos.find((v) => v.id === vid)));
  more.innerHTML = '<div class="inner"><p class="muted">Loading the current title and description from YouTube…</p></div>';
  let m;
  try {
    m = await api('GET', `/api/videos/${vid}/meta`);
  } catch (e) {
    more.innerHTML = `<div class="inner"><p class="bad">${esc(e.message)}</p></div>`;
    return;
  }
  const c = m.current;
  S.meta = S.meta || {};
  S.meta[vid] = m;
  more.innerHTML = `<div class="inner editor">
    <div class="row"><button data-act="improve" data-vid="${esc(vid)}">✨ Improve with AI</button><span data-part="vjob-${esc(vid)}"></span></div>
    <div class="cmp">
      <form data-form="video-meta" data-vid="${esc(vid)}">
        <h3>On YouTube now · your version</h3>
        <label>Title</label><input class="wide" name="title" value="${esc(c.title)}" maxlength="100" data-count="60"><div class="counter">${c.title.length}/60</div>
        <label>Description</label><textarea name="description" rows="12">${esc(c.description)}</textarea>
        <label>Tags (comma separated)</label><input class="wide" name="tags" value="${esc(c.tags.join(', '))}">
        <div data-part="vchk-${esc(vid)}">${checksHTML(m.checks)}</div>
        <div data-part="vthumb-${esc(vid)}"></div>
        <div class="row mt"><button class="primary">Approve → update on YouTube</button>
          <button type="button" data-act="designer" data-vid="${esc(vid)}">Thumbnail…</button></div>
        <p class="small muted">${esc(m.note)}</p>
      </form>
      <div><h3>Suggested by AI</h3><div data-part="vsug-${esc(vid)}">${suggestedHTML(vid, m.job)}</div></div>
    </div></div>`;
  paintPicked(vid);
  if (m.job && ['queued', 'running'].includes(m.job.status)) watchImprove(vid, m.job);
  else if (m.job && m.job.status === 'failed') setPart(`vjob-${vid}`, jobBadge(m.job, 'Improve'), true);
}

function watchImprove(vid, job) {
  watch(job, 'The AI is improving it', `vjob-${vid}`, async (j) => {
    const full = await api('GET', `/api/jobs/${j.id}`);
    if (S.meta && S.meta[vid]) S.meta[vid].job = full;
    setPart(`vsug-${vid}`, suggestedHTML(vid, full), true);  // the suggested column only: your typing stays
  });
}

function paintPicked(vid) {
  const t = S.picked[vid];
  setPart(`vthumb-${vid}`, t ? `<div class="row picked"><img src="${esc(t.url)}" alt=""><span class="small">New thumbnail picked (${t.width}×${t.height}, ${mb(t.bytes)}): uploaded with Approve.
    <button type="button" class="link" data-act="unpick" data-vid="${esc(vid)}">remove</button></span></div>` : '', true);
}

function useField(vid, field) {
  const j = S.meta[vid] && S.meta[vid].job;
  const r = (j && j.result) || {};
  const f = $(`form[data-form="video-meta"][data-vid="${CSS.escape(vid)}"]`);
  if (!f) return;
  const el = f.elements.namedItem(field);
  el.value = field === 'tags' ? (r.tags || []).join(', ') : r[field] || '';
  el.dispatchEvent(new Event('input', {bubbles: true}));
}

let checkTimer = null;
function recheck(f) {
  clearTimeout(checkTimer);
  checkTimer = setTimeout(async () => {
    const d = new FormData(f);
    const cs = await api('POST', '/api/meta-checks', {title: d.get('title'), description: d.get('description')}).catch(() => null);
    if (cs) setPart(`vchk-${f.dataset.vid}`, checksHTML(cs), true);
  }, 400);
}

// --- upload card (items waiting to go to YouTube) ---------------------------------------------------------------------

async function openUpload(itemId, targetId) {
  const row = $(`[data-key="up-${targetId}"]`);
  if (!row) return;
  const more = row.querySelector('.more');
  const key = `up-${targetId}`;
  if (S.open.has(key)) {
    if (editing(more) && !confirm('Close? Unsaved changes are lost.')) return;
    S.open.delete(key);
    more.innerHTML = '';
  } else {
    S.open.add(key);
    await paintUpload(itemId, targetId);
  }
  setHTML(row.firstElementChild, uploadRow(S.yt.uploads.find((u) => u.target_id === targetId)));
}

async function paintUpload(itemId, targetId, force = true) {
  const more = $(`[data-key="up-${targetId}"] .more`);
  if (!more) return;
  const it = await api('GET', `/api/items/${itemId}`);
  const t = it.targets.find((x) => x.id === targetId);
  if (!t) { more.innerHTML = '<p class="muted">Gone.</p>'; return; }
  const p = t.package;
  const long = t.platform === 'youtube_long';
  const yt = S.state.youtube;
  const chosen = it.thumbnails.find((th) => th.chosen);
  const blocked = t.checks.filter((c) => c.level === 'fail');
  const why = !yt.connected ? 'connect YouTube first' : !t.file_url ? 'the video file is not there yet' : blocked.length ? `${blocked.length} thing(s) left above` : '';
  setHTML(more, `
    <div class="row"><button data-act="draft-pkg" data-item="${it.id}" data-target="${t.id}">✨ Write it with AI</button>
      <span data-part="upjob-${t.id}"></span><span data-part="updraft-${t.id}">${t.draft && t.draft.status === 'draft' ? `<button data-act="use-draft" data-job="${t.draft.id}" data-item="${it.id}" data-target="${t.id}">Use the AI draft</button>` : ''}</span></div>
    <form data-form="package" data-target="${t.id}">
      <label>Title</label><input class="wide" name="title" value="${esc(p.title)}" maxlength="100" data-count="60"><div class="counter">${(p.title || '').length}/60</div>
      <label>Description (the first 150 characters are what people see)</label><textarea name="description" rows="5">${esc(p.description)}</textarea>
      ${long ? `<label>Chapters (one per line: 0:00 Intro)</label><textarea name="chapters" rows="4">${esc(p.chapters)}</textarea>` : ''}
      <label>Tags</label><input class="wide" name="tags" value="${esc((p.tags || []).join(', '))}">
      <div class="row mt"><button>Save</button></div>
    </form>
    ${long ? `<h3>Thumbnail</h3><div class="row">${chosen ? `<img class="mini-thumb" src="${esc(chosen.url)}" alt=""> <span class="small muted">${chosen.width}×${chosen.height} · ${mb(chosen.bytes)}</span>` : '<span class="small muted">none chosen yet</span>'}
      <button data-act="designer" data-item="${it.id}">${chosen ? 'Change…' : 'Make one…'}</button></div>` : ''}
    <h3>Before it goes out</h3>
    ${Object.entries(it.checklist_labels).filter(([k]) => long || !['end_screen', 'title_promise'].includes(k)).map(([k, l]) => `<label class="inline"><input type="checkbox" data-check="${k}" data-item="${it.id}" data-target="${t.id}" ${(it.checklist || {})[k] ? 'checked' : ''}> ${esc(l)}</label><br>`).join('')}
    <div data-part="upchecks-${t.id}">${checksHTML(t.checks)}</div>
    <form class="row mt" data-form="publish" data-target="${t.id}">
      <select name="privacy"><option value="private">private</option><option value="unlisted">unlisted</option><option value="public">public</option></select>
      <label class="inline">or go public on <input type="datetime-local" name="schedule"></label>
      <button class="primary" ${why ? 'disabled' : ''}>Upload…</button>
      <span class="small muted">${why ? esc(why) : `asks before it uploads · ${num(yt.quota_left)} of ${num(yt.quota_daily)} daily units left (an upload uses ~1,650)`}</span>
    </form>`, force);
  if (t.draft && ['queued', 'running'].includes(t.draft.status)) watchPackage(it.id, t.id, t.draft.id);
}

function watchPackage(itemId, targetId, job) {
  watch(job, 'The AI is writing', `upjob-${targetId}`, (j) => {
    if (j.status === 'draft') setPart(`updraft-${targetId}`, `<button data-act="use-draft" data-job="${j.id}" data-item="${itemId}" data-target="${targetId}">Use the AI draft</button>`, true);
  });
}

// --- the thumbnail designer (modal) ------------------------------------------------------------------------------------

async function openDesigner(q) {
  const box = openModal('<p class="muted">Loading…</p>', 'designer');
  let ctx;
  try {
    ctx = await api('GET', `/api/designer?${q}`);
  } catch (e) {
    box.innerHTML = `<button class="modal-x" data-act="close-modal">×</button><p class="bad">${esc(e.message)}</p>`;
    return;
  }
  const D = S.designer = {ctx, photo: null, cutout: ctx.rembg, source: ctx.sources[0] || null, at: 5, layouts: new Set(Object.keys(ctx.layouts)), variants: [], picked: null};
  if (!D.source && ctx.photos.length) D.photo = ctx.photos[0].id;
  box.innerHTML = `<button class="modal-x" data-act="close-modal" aria-label="Close">×</button>
    <h2>Thumbnail · ${esc(ctx.title)}</h2>
    <div class="dgrid">
      <div>
        <h3>1 · Photo</h3>
        <div data-part="d-frame"></div>
        <div class="row spread mt"><b class="small">Your photos</b>
          <label class="linklike">+ Upload photos<input type="file" accept="image/*,.heic,.heif" multiple hidden data-photo-upload></label></div>
        <div data-part="d-photos" class="photos"></div>
        <div data-part="d-cut" class="mt"></div>
      </div>
      <div>
        <h3>2 · Words</h3>
        <form data-form="designer" class="dform">
          <div class="row"><input name="text" class="grow" placeholder="≤ 4 words, *word* = brand colour" maxlength="60" data-words>
            <button type="button" data-act="d-suggest">✨ Suggest</button></div>
          <div class="small muted" data-part="d-wc"></div>
          <div data-part="d-suggestions" class="chips"></div>
          <label>Stamp (optional): a number or score</label><input name="stamp" maxlength="10" placeholder="4/10 · $500 · ≈550→20" class="w160">
          <h3>3 · Layouts</h3>
          <div class="row">${Object.entries(ctx.layouts).map(([k, l]) => `<label class="inline"><input type="checkbox" name="layout" value="${k}" checked> ${esc(l)}</label>`).join('')}</div>
          <div class="row mt"><button class="primary big">Make the variants</button><span data-part="d-job"></span></div>
        </form>
      </div>
    </div>
    <h3>4 · Pick one</h3>
    <div data-part="d-variants" class="variants"></div>
    <div data-part="d-pick"></div>`;
  paintFrame();
  paintPhotos();
  paintCut();
  paintVariants(ctx.thumbs.map((t) => ({...t, label: 'earlier'})));
}

function paintFrame() {
  const D = S.designer;
  if (!D) return;
  const s = D.source;
  setPart('d-frame', !D.ctx.sources.length ? '<p class="small muted">No video file for this one: upload a photo below.</p>' : `
    <div class="row"><select data-act-change="d-source" class="grow">${D.ctx.sources.map((x, i) => `<option value="${i}" ${x === s ? 'selected' : ''}>${esc(x.label)}</option>`).join('')}</select></div>
    <img class="frame" data-frame alt="frame" src="/api/designer/frame?path=${encodeURIComponent(s.path)}&at=${D.at}">
    <div class="row"><input type="range" class="grow" min="0" max="${Math.floor(s.duration || 600)}" step="0.5" value="${D.at}" data-scrub>
      <span class="small" data-part="d-at">${clock(D.at)}</span>
      <button type="button" data-act="d-use-frame">Use this frame</button></div>`, true);
}

function paintPhotos() {
  const D = S.designer;
  if (!D) return;
  setPart('d-photos', D.ctx.photos.map((p) => `<div class="ph ${p.id === D.photo ? 'on' : ''}">
      <img src="${esc(D.cutout && p.cut ? p.cut_url : p.url)}" alt="" data-act="d-photo" data-id="${p.id}" title="${esc(p.name)}">
      <button class="link x" data-act="d-del-photo" data-id="${p.id}" title="Delete">×</button></div>`).join('') || '<p class="small muted">No photos yet: upload some, or use a frame of the video.</p>', true);
}

function paintCut(job) {
  const D = S.designer;
  if (!D) return;
  const p = D.ctx.photos.find((x) => x.id === D.photo);
  let html = `<label class="inline"><input type="checkbox" data-act-change="d-cutout" ${D.cutout ? 'checked' : ''} ${D.ctx.rembg ? '' : 'disabled'}> Remove the background (face on a clean brand background)</label>`;
  if (!D.ctx.rembg) html += `<p class="small muted">Background removal is not installed, so the photo is used as it is. <button type="button" data-act="d-install">Install</button> (about a minute, plus a 170 MB model the first time).</p>`;
  else if (D.cutout && p && !p.cut) html += '<p class="small muted">The cutout is made when you press Make the variants (the first one also downloads the model).</p>';
  else if (D.cutout && p && p.cut) html += `<div class="row"><img class="cutprev" src="${esc(p.cut_url)}" alt=""><span class="small muted">cutout ready</span></div>`;
  setPart('d-cut', html + '<span data-part="d-cutjob"></span>', true);
  if (job) watch(job, 'Installing', 'd-cutjob', async (j) => {
    if (j.status !== 'done' || !S.designer) return;
    S.designer.ctx.rembg = true;
    S.designer.cutout = true;
    paintCut();
    toast('Background removal installed');
  });
}

function paintVariants(list) {
  const D = S.designer;
  if (!D) return;
  if (list) D.variants = list;
  setPart('d-variants', D.variants.map((t) => `<div class="var ${D.picked === t.id ? 'on' : ''}">
      <img src="${esc(t.url)}?v=${t.id}" alt="">
      <div class="row spread small"><span>${esc(t.label || '')} · ${t.width}×${t.height} · ${mb(t.bytes)} ${t.ok === false || t.width !== 1280 || t.height !== 720 || t.bytes >= 2097152 ? '<span class="pill bad">not 1280×720 / < 2 MB</span>' : '<span class="pill good">ok</span>'}</span>
        <button data-act="d-pick" data-id="${t.id}" ${D.picked === t.id ? 'class="primary"' : ''}>${D.picked === t.id ? 'Picked' : 'Pick'}</button></div></div>`).join('') || '<p class="small muted">Your variants show up here.</p>', true);
  const picked = D.variants.find((t) => t.id === D.picked);
  setPart('d-pick', !picked ? '' : D.ctx.video ? `<div class="row mt"><button class="primary big" data-act="d-approve">Approve → upload to YouTube</button>
      <span class="small muted">Or close: it is kept as the picked thumbnail and goes up with the video's Approve.</span></div>`
    : '<p class="small muted mt">Picked: it is used when this video is uploaded.</p>', true);
}

async function designerSubmit(f) {
  const D = S.designer;
  const d = new FormData(f);
  const text = (d.get('text') || '').trim();
  if (!text || words(text) > 4) return toast('Type 1 to 4 words', true);
  const body = {item_id: D.ctx.item_id, photo: D.photo, cutout: D.cutout && D.ctx.rembg, text, stamp: d.get('stamp'), layouts: d.getAll('layout')};
  if (!body.photo) return toast('Pick a photo or use a frame of the video first', true);
  const r = await run(() => api('POST', '/api/designer/render', body));
  if (!r) return;
  watch(r.job, 'Rendering the variants', 'd-job', async (j) => {
    if (j.status !== 'done' || !S.designer) return;
    const res = j.result || {};
    if (res.note) toast(res.note, true);
    paintVariants([...(res.thumbs || []), ...S.designer.variants.filter((v) => v.label === 'earlier')]);
    if (body.cutout) { const p = S.designer.ctx.photos.find((x) => x.id === body.photo); if (p) { p.cut = true; paintPhotos(); paintCut(); } }
  });
}

// --- Instagram -----------------------------------------------------------------------------------------------------

function reelHTML(r) {
  const busy = ['queued', 'working', 'rendering'].includes(r.status);
  const cls = r.status === 'canvas' ? 'hot' : r.status === 'ready' ? 'good' : r.status === 'failed' ? 'bad' : busy ? 'busy' : '';
  const last = (r.rounds || [])[r.rounds.length - 1];
  let body = '';
  if (busy) {
    body = `<p class="muted">${esc(r.step || 'Waiting for its turn')}</p>`;
  } else if (r.status === 'canvas' && last) {
    body = `
      <div class="canvas">
        <div><div class="sb ${S.zoom.has(r.id) ? 'zoom' : ''}" data-act="zoom" data-id="${r.id}">${last.storyboard_url ? `<img src="${esc(last.storyboard_url)}" alt="storyboard">` : '<p class="muted">no image</p>'}</div>
          <p class="small muted">Click the picture to zoom. Round ${last.n}${last.request ? ` (you asked: “${esc(last.request)}”)` : ''}.</p></div>
        <div>
          <h3>What appears when</h3><pre>${esc(last.timeline)}</pre>
          <h3>Captions</h3><pre>${esc(last.captions)}</pre>
          ${last.note ? `<details><summary>Notes from the editor</summary><pre>${esc(last.note)}</pre></details>` : ''}
        </div>
      </div>
      <div class="row mt"><button class="primary big" data-act="reel-approve" data-id="${r.id}">Approve</button>
        <button data-act="reel-change-open" data-id="${r.id}">Change…</button></div>
      ${S.open.has(`change-${r.id}`) ? `<form data-form="reel-change" data-id="${r.id}"><label>What should change?</label>
        <textarea name="request" rows="3" placeholder="e.g. bigger captions, drop the logo card at 0:12, end on the CTA"></textarea>
        <button class="primary">Send</button></form>` : ''}
      ${r.rounds.length > 1 ? `<details><summary>Earlier rounds (${r.rounds.length - 1})</summary>${r.rounds.slice(0, -1).reverse().map((x) => `<p class="small">Round ${x.n}${x.request ? `: “${esc(x.request)}”` : ''} ${x.storyboard_url ? `<a href="${esc(x.storyboard_url)}" target="_blank" rel="noopener">canvas</a>` : ''}</p>`).join('')}</details>` : ''}`;
  } else if (r.status === 'ready' || r.status === 'posted') {
    body = `
      <div class="row">${r.output_url ? `<button class="playcard" data-act="play" data-src="${esc(r.output_url)}" data-title="${esc(r.raw_name)}">▶ Watch</button>
          <a href="${esc(r.output_url)}&download=1"><button class="primary">Download</button></a>` : '<p class="muted">file missing</p>'}</div>
      ${r.status === 'posted' ? `<p>Posted: <a href="${esc(r.posted_url)}" target="_blank" rel="noopener">${esc(r.posted_url)}</a></p>`
        : `<form data-form="reel-posted" data-id="${r.id}"><label>After you post it from your phone, paste the link:</label>
          <div class="row"><input name="url" placeholder="https://www.instagram.com/reel/…" size="34" required><button>Mark as posted</button></div></form>`}
      ${r.item_id ? '<p class="small muted">The YouTube Short version is drafted under YouTube › Videos › Upload (it waits for you).</p>' : ''}`;
  } else if (r.status === 'failed') {
    body = `<p class="bad">${esc(r.error)}</p><button class="primary" data-act="reel-retry" data-id="${r.id}">Try again</button>`;
  }
  return `<div class="row spread"><span><b>${esc(r.idea ? r.idea.split('\n')[0].slice(0, 70) : r.raw_name)}</b>
      <span class="small muted">${esc(r.account)} · ${esc(when(r.created_at))}</span></span>
      <span class="row"><span class="pill ${cls}">${esc(r.status_words)}</span>${!busy ? `<button class="link" data-act="reel-remove" data-id="${r.id}">remove</button>` : ''}</span></div>
    ${body}
    ${r.log ? `<details><summary>Details</summary><pre>${esc(r.log)}</pre></details>` : ''}`;
}

function buildInstagram() {
  return `
    <section class="panel">
      <label class="drop" id="drop"><input type="file" accept="video/*" multiple hidden id="files">
        <b>Drop your raw video(s) here</b><span class="muted">or click to choose · each video becomes one reel</span></label>
      <div data-part="ig-uploads"></div>
      <div data-part="ig-fresh"></div>
    </section>
    <div data-list="reels"></div>`;
}

async function loadInstagram() {
  const o = await api('GET', '/api/instagram');
  S.ig = o;
  S.igStale = false;
  const fresh = o.reels.filter((r) => r.status === 'new');
  setPart('ig-fresh', fresh.length ? `
        <form data-form="reel-details" class="inner mt">
          <p><b>${fresh.length} video(s) ready:</b> ${fresh.map((r) => esc(r.raw_name)).join(', ')}
            <button type="button" class="link" data-act="discard-new">remove</button></p>
          <label>Reference reel link (optional)</label><input class="wide" name="reference" placeholder="https://www.instagram.com/reel/…">
          <label>Idea / instructions (optional)</label><textarea name="idea" rows="2" placeholder="e.g. hook on the salary number, keep it under 45 s"></textarea>
          <label>Account</label><select name="account">${o.accounts.map((a) => `<option>${esc(a)}</option>`).join('')}</select>
          <div><button class="primary big">Start</button></div>
          ${S.state.autopilot ? '<p class="small muted">Autopilot starts them by itself in 15 minutes if you don\'t.</p>' : ''}
        </form>` : '');
  reconcile($('[data-list="reels"]'), o.reels.filter((r) => r.status !== 'new').map((r) => ({key: `r-${r.id}`, html: reelHTML(r), cls: `reel ${r.status === 'canvas' ? 'focus' : ''}`})),
    '<p class="muted">Your reels will show up here.</p>');
}

function paintUploads() {
  setPart('ig-uploads', Object.entries(S.uploads).map(([k, u]) => `<div class="small mt" data-up="${esc(k)}">${esc(u.name)} · <span data-pct>${u.error ? `<span class="bad">${esc(u.error)}</span>` : `${Math.round(u.p * 100)}%`}</span><div class="bar"><i></i></div></div>`).join(''), true);
  for (const [k, u] of Object.entries(S.uploads)) { const b = $(`[data-up="${CSS.escape(k)}"] .bar > i`); if (b) b.style.width = `${u.p * 100}%`; }
}

function uploadFiles(files) {
  for (const f of files) {
    const key = `${f.name}-${f.size}-${Date.now()}`;
    S.uploads[key] = {name: f.name, p: 0};
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `/api/instagram/upload?name=${encodeURIComponent(f.name)}`);
    xhr.setRequestHeader('X-Reel', '1');
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      S.uploads[key].p = e.loaded / e.total;
      const el = $(`[data-up="${CSS.escape(key)}"]`);
      if (el) { el.querySelector('.bar > i').style.width = `${S.uploads[key].p * 100}%`; el.querySelector('[data-pct]').textContent = `${Math.round(S.uploads[key].p * 100)}%`; }
    };
    xhr.onload = () => {
      if (xhr.status === 200) delete S.uploads[key];
      else S.uploads[key].error = (JSON.parse(xhr.responseText || '{}').error) || `upload failed (${xhr.status})`;
      paintUploads();
      loadInstagram();
    };
    xhr.onerror = () => { S.uploads[key].error = 'upload failed'; paintUploads(); };
    xhr.send(f);
  }
  paintUploads();
}

// --- Settings ------------------------------------------------------------------------------------------------------

const PRESETS = {
  agent_command: {
    copilot: ['copilot', '-p', '{prompt}', '-s', '--no-color', '--no-ask-user', '--allow-tool', 'read', '--allow-tool', 'shell(./reel:*)', '--allow-tool', 'url', '--deny-tool', 'write', '--deny-tool', 'shell(git push)'],
    claude: ['claude', '-p', '{prompt}', '--allowedTools', 'Read,Grep,Glob,WebSearch,WebFetch,Bash(./reel:*)', '--disallowedTools', 'Write,Edit'],
    codex: ['codex', 'exec', '--sandbox', 'read-only', '{prompt}'],
  },
  edit_agent_command: {
    copilot: ['copilot', '-p', '{prompt}', '-s', '--no-color', '--no-ask-user', '--allow-tool', 'read', '--allow-tool', 'write({project}/**)', '--allow-tool', 'write({root}/styles/**)', '--allow-tool', 'shell(./reel:*)', '--allow-tool', 'url', '--deny-tool', 'shell(git push)', '--deny-tool', 'shell(git commit)'],
    claude: ['claude', '-p', '{prompt}', '--allowedTools', 'Read,Grep,Glob,Edit,Write,WebSearch,WebFetch,Bash(./reel:*)', '--permission-mode', 'acceptEdits'],
    codex: ['codex', 'exec', '--sandbox', 'workspace-write', '{prompt}'],
  },
};
// like Python's shlex.join: the server splits it back with shlex.split
const shq = (a) => (/^[\w@%+=:,./-]+$/.test(a) ? a : `'${a.replace(/'/g, `'"'"'`)}'`);

function profileFields(p, welcome) {
  const spoken = Object.entries(p.spoken_choices).map(([k, l]) => `<option value="${k}" ${k === p.spoken ? 'selected' : ''}>${esc(l)}</option>`).join('');
  const looks = p.looks.map((l) => `<option value="${esc(l.name)}" ${l.name === p.look ? 'selected' : ''}>${esc(l.label)}</option>`).join('');
  return `
    <div class="grid2">
      <div><label>Your name</label><input class="wide" name="name" value="${esc(p.name)}" required></div>
      <div><label>Main handle</label><input class="wide" name="handle" value="${esc(p.handle)}" placeholder="@yourname"></div>
      <div><label>Language you speak in your videos</label><select class="wide" name="spoken">${spoken}</select>
        <div data-other ${p.spoken === 'other' ? '' : 'hidden'}><label>Language code (e.g. es, fr, ta)</label><input name="language_code" value="${esc(p.spoken === 'other' ? p.language_code : '')}" size="4"></div></div>
      <div><label>Captions in</label><select class="wide" name="captions_in">
        <option value="english" ${p.captions_in === 'english' ? 'selected' : ''}>English</option>
        <option value="hinglish" ${p.captions_in === 'hinglish' ? 'selected' : ''}>Romanized Hinglish</option></select></div>
      <div><label>Brand colour</label><input type="color" name="accent" value="${esc(p.accent)}"></div>
      ${welcome ? `<div><label>Default reel look</label><select class="wide" name="look">${looks}</select></div>` : ''}
      <div><label>Call to action (optional)</label><input class="wide" name="cta" value="${esc(p.cta)}" placeholder="Follow for more"></div>
      <div><label>Names &amp; jargon to recognise (optional)</label><input class="wide" name="jargon" value="${esc(p.jargon)}" placeholder="e.g. Anthropic, LLM, PM, Razorpay"></div>
    </div>`;
}

async function viewWelcome() {
  const p = await api('GET', '/api/profile');
  return `
    <section class="panel hero"><h2>Welcome to Growth Studio</h2>
      <p class="muted">A few questions once, so your reels sound and look like you. You can change them later in ⚙.</p></section>
    <form class="panel" data-form="welcome">${profileFields(p, true)}
      <div class="mt"><button class="primary big">Save and start</button></div></form>`;
}

const SECTIONS = {profile: 'Profile', youtube: 'YouTube', instagram: 'Instagram'};

async function viewSettings(section) {
  section = SECTIONS[section] ? section : 'profile';
  const [s, p] = await Promise.all([api('GET', '/api/settings'), api('GET', '/api/profile')]);
  S.settings = s;
  const yt = S.state.youtube;
  let body;
  if (section === 'profile') {
    const presets = (field) => Object.keys(PRESETS[field]).map((k) => `<button type="button" class="link" data-act="preset" data-field="${field}" data-preset="${k}">${k}</button>`).join(' ');
    body = `
      <form data-form="profile">${profileFields(p, false)}<div class="mt"><button class="primary">Save</button></div></form>
      <h3>Autopilot</h3>
      <div class="row"><button class="switch ${S.state.autopilot ? 'on' : ''}" data-act="autopilot">Autopilot <i></i><b>${S.state.autopilot ? 'ON' : 'OFF'}</b></button>
        <span class="small muted">ON: works in the background (YouTube every 6 hours, reply drafts, ideas, canvases for dropped videos). OFF: only what you click.</span></div>
      <details class="mt" data-key="advanced"><summary>Advanced: the AI agent</summary>
        <form data-form="advanced">
          <p class="small muted">The command the studio runs in the background. {prompt} = the task, {root} = the studio folder, {project} = the reel's folder. Presets (check your CLI's flags):</p>
          <label>For drafts (replies, titles, ideas, weekly plan), read-only · ${presets('agent_command')}</label>
          <textarea name="agent_command" rows="3">${esc(s.agent_command_text)}</textarea>
          <label>For editing Instagram reels, may write only in the reel's folder · ${presets('edit_agent_command')}</label>
          <textarea name="edit_agent_command" rows="3">${esc(s.edit_agent_command_text)}</textarea>
          <label>Time limit per run (seconds)</label><input name="agent_timeout" type="number" min="60" value="${esc(s.agent_timeout)}">
          <div class="mt"><button>Save</button></div></form></details>`;
  } else if (section === 'youtube') {
    body = `
      ${yt.connected ? `<p><span class="pill good">connected</span> ${yt.channel ? esc(yt.channel.title) : ''} · ${num(yt.quota_used)} of ${num(yt.quota_daily)} daily units used
        <button class="danger" data-act="yt-disconnect">Disconnect</button></p>` : `<p class="muted">Not connected yet. One-time setup, about 10 minutes, free; the key stays on this Mac.</p>${setupGuide(yt)}`}
      <form data-form="yt-settings">
        <h3>Comment replies</h3>
        <label class="inline"><input type="radio" name="comment_replies" value="auto_simple" ${s.comment_replies === 'auto_simple' ? 'checked' : ''}> Post short thank-you replies by themselves (only while Autopilot is on); everything else waits for me</label><br>
        <label class="inline"><input type="radio" name="comment_replies" value="draft" ${s.comment_replies === 'draft' ? 'checked' : ''}> Every reply waits for my Approve</label>
        <h3>Ideas</h3>
        <label>Topics to research (one per line; empty = ideas for you in general)</label>
        <textarea name="idea_topics" rows="2">${esc((s.idea_topics || []).join('\n'))}</textarea>
        <h3>Uploads</h3>
        <div class="row">
          <label class="inline">visibility <select name="privacy">${['private', 'unlisted', 'public'].map((x) => `<option ${x === s.youtube.privacy ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
          <label class="inline">playlist id <input name="playlist" value="${esc(s.youtube.playlist)}" size="24"></label>
          <label class="inline">language <input name="language" value="${esc(s.youtube.language)}" size="4"></label>
          <label class="inline">category <input name="category" value="${esc(s.youtube.category)}" size="4"></label>
        </div>
        <div class="mt"><button class="primary">Save</button></div></form>`;
  } else {
    body = `
      <form data-form="ig-settings">
        <label>Your accounts (one per line)</label><textarea name="instagram_accounts" rows="4">${esc(s.instagram_accounts.join('\n'))}</textarea>
        <label>Default look for reels</label>
        <select name="look">${p.looks.map((l) => `<option value="${esc(l.name)}" ${l.name === p.look ? 'selected' : ''}>${esc(l.label)}</option>`).join('')}</select>
        <p class="small muted">${esc((p.looks.find((l) => l.name === p.look) || {}).use_when || '')}</p>
        <div class="mt"><button class="primary">Save</button></div></form>`;
  }
  return `<div class="settings">
    <nav class="subnav">${Object.entries(SECTIONS).map(([k, l]) => `<a href="#/settings/${k}" class="${k === section ? 'on' : ''}">${l}</a>`).join('')}</nav>
    <section class="panel"><h2>${SECTIONS[section]}</h2>${body}</section></div>`;
}

// --- router: each tab is built once and kept alive ---------------------------------------------------------------------

function paintAutopilot() {
  for (const a of $$('[data-act="autopilot"]')) {
    a.classList.toggle('on', !!S.state.autopilot);
    a.querySelector('b').textContent = S.state.autopilot ? 'ON' : 'OFF';
  }
  $('#autopilot').title = S.state.autopilot ? 'Autopilot is ON: syncs, drafts replies and ideas, prepares canvases. Never posts, uploads or renders without you (except short thank-you replies, if allowed in Settings).' : 'Autopilot is OFF: nothing runs in the background; buttons still work.';
}

async function route() {
  const [name, arg] = (location.hash.replace(/^#\/?/, '') || 'youtube').split('/');
  const r = S.state.has_profile ? (['youtube', 'instagram', 'settings'].includes(name) ? name : 'youtube') : 'welcome';
  if (S.route) S.scroll[S.route] = window.scrollY;
  S.route = r;
  $$('nav a').forEach((a) => a.classList.toggle('on', a.dataset.nav === r));
  $('.gear').classList.toggle('on', r === 'settings');
  document.body.classList.toggle('welcome', r === 'welcome');
  const main = $('#main');
  for (const v of $$('[data-view]', main)) v.hidden = v.dataset.view !== r;
  let view = $(`[data-view="${r}"]`, main);
  const fresh = !view;
  if (!view) {
    view = document.createElement('div');
    view.dataset.view = r;
    main.appendChild(view);
    S.built[r] = view;
    if (r === 'youtube') view.innerHTML = buildYouTube();
    if (r === 'instagram') view.innerHTML = buildInstagram();
  }
  try {
    if (r === 'youtube' && (fresh || S.ytStale)) await loadYouTube();
    if (r === 'instagram' && (fresh || S.igStale)) { paintUploads(); await loadInstagram(); }
    if (r === 'settings') view.innerHTML = await viewSettings(arg);  // a form page: rebuilt when you open it
    if (r === 'welcome') view.innerHTML = await viewWelcome();
  } catch (e) {
    view.innerHTML = `<section class="panel"><p class="bad">${esc(e.message)}</p></section>`;
  }
  window.scrollTo(0, S.scroll[r] || 0);
}

async function start() {
  S.state = await api('GET', '/api/state');
  S.settings = await api('GET', '/api/settings');
  paintAutopilot();
  $('#main').innerHTML = '';
  await route();
  pulse();
}

// --- actions -------------------------------------------------------------------------------------------------------

const vidOf = (el) => el.dataset.vid;
const refreshYT = () => loadYouTube();

const ACTIONS = {
  autopilot: () => run(async () => { const r = await api('PUT', '/api/autopilot', {on: !S.state.autopilot}); S.state.autopilot = r.autopilot; paintAutopilot(); toast(`Autopilot ${r.autopilot ? 'ON' : 'OFF'}`); }),
  'close-modal': () => closeModal(),
  play: (el) => play(el.dataset.src, el.dataset.title),
  'yt-watch': (el) => openModal(`<iframe class="player" src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(vidOf(el))}?autoplay=1&rel=0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen title="video"></iframe>`, 'video-modal'),
  sync: () => run(() => api('POST', '/api/youtube/sync'), 'Updating from YouTube…', refreshYT),
  weekly: () => run(() => api('POST', '/api/weekly/run'), 'Making a new plan…', refreshYT),
  'task-done': (el) => run(() => api('POST', `/api/tasks/${el.dataset.id}/done`, {done: true}), '', refreshYT),
  'yt-connect': () => api('POST', '/api/youtube/connect').then((r) => { location.href = r.url; }).catch((e) => toast(e.message, true)),
  'yt-disconnect': () => confirm('Disconnect YouTube?') && run(() => api('POST', '/api/youtube/disconnect'), 'Disconnected', () => location.reload()),
  'edit-video': (el) => openVideoEditor(vidOf(el)),
  improve: (el) => run(async () => {
    const vid = vidOf(el);
    const r = await api('POST', `/api/videos/${vid}/improve`);
    watchImprove(vid, r.job);
  }),
  'cancel-job': (el) => run(() => api('POST', `/api/jobs/${el.dataset.id}/cancel`), 'Cancelled'),
  'use-field': (el) => useField(vidOf(el), el.dataset.field),
  'use-all': (el) => FIELDS.forEach(([k]) => useField(vidOf(el), k)),
  unpick: (el) => { delete S.picked[vidOf(el)]; paintPicked(vidOf(el)); },
  'toggle-upload': (el) => openUpload(Number(el.dataset.item), Number(el.dataset.target)),
  'draft-pkg': (el) => run(async () => {
    const r = await api('POST', `/api/items/${el.dataset.item}/draft`, {target_id: Number(el.dataset.target)});
    watchPackage(Number(el.dataset.item), Number(el.dataset.target), r.job);
  }),
  'use-draft': (el) => {
    const more = $(`[data-key="up-${el.dataset.target}"] .more`);
    if (more && editing(more) && !confirm('Replace what you typed with the AI draft?')) return;
    run(() => api('POST', `/api/jobs/${el.dataset.job}/approve`, {}), 'Draft applied: check it, then Save',
      () => paintUpload(Number(el.dataset.item), Number(el.dataset.target), true));
  },
  'draft-replies': () => run(() => api('POST', '/api/comments/draft', {}), 'Drafting replies…', refreshYT),
  skip: (el) => run(() => api('POST', `/api/comments/${el.dataset.id}/skip`), '', refreshYT),
  undo: (el) => confirm('Delete this reply from YouTube?') && run(() => api('POST', `/api/comments/${el.dataset.id}/undo`), 'Reply deleted', refreshYT),
  'make-idea': (el) => run(() => api('POST', '/api/ideas/make', S.yt.ideas.list[Number(el.dataset.n)]), 'Added to your list', refreshYT),
  'drop-idea': (el) => run(() => api('DELETE', `/api/items/${el.dataset.id}`), '', refreshYT),
  designer: (el) => openDesigner(el.dataset.vid ? `video=${encodeURIComponent(el.dataset.vid)}` : `item=${el.dataset.item}`),
  'd-photo': (el) => { S.designer.photo = el.dataset.id; paintPhotos(); paintCut(); },
  'd-del-photo': (el) => confirm('Delete this photo from your library?') && run(async () => {
    await api('DELETE', `/api/photos/${el.dataset.id}`);
    const D = S.designer;
    D.ctx.photos = D.ctx.photos.filter((p) => p.id !== el.dataset.id);
    if (D.photo === el.dataset.id) D.photo = null;
    paintPhotos();
    paintCut();
  }),
  'd-use-frame': () => run(async () => {
    const D = S.designer;
    const p = await api('POST', '/api/photos/frame', {path: D.source.path, at: D.at});
    D.ctx.photos.unshift(p);
    D.photo = p.id;
    paintPhotos();
    paintCut();
  }, 'Frame added to your photos'),
  'd-install': () => run(async () => { const r = await api('POST', '/api/rembg/install'); if (r.installed) { S.designer.ctx.rembg = true; paintCut(); } else paintCut(r.job); }),
  'd-suggest': () => run(async () => {
    const r = await api('POST', '/api/designer/suggest', {item_id: S.designer.ctx.item_id});
    watch(r.job, 'Thinking of words', 'd-suggestions', async (j) => {
      if (!S.designer || !['draft', 'applied'].includes(j.status)) return;
      const res = (await api('GET', `/api/jobs/${j.id}`)).result || {};
      const opts = (res.texts || []).filter((t) => words(t) <= 4);
      setPart('d-suggestions', opts.map((t) => `<button type="button" class="chip" data-act="d-text" data-text="${esc(t)}">${esc(t)}</button>`).join('')
        + (res.stamps || []).map((t) => `<button type="button" class="chip stamp" data-act="d-stamp" data-text="${esc(t)}">${esc(t)}</button>`).join('') || '<span class="small muted">no usable suggestions</span>', true);
    });
  }),
  'd-text': (el) => { const i = $('form[data-form="designer"] [name="text"]'); i.value = el.dataset.text; i.dispatchEvent(new Event('input', {bubbles: true})); },
  'd-stamp': (el) => { $('form[data-form="designer"] [name="stamp"]').value = el.dataset.text; },
  'd-pick': (el) => run(async () => {
    const D = S.designer;
    const id = Number(el.dataset.id);
    await api('POST', `/api/thumbnails/${id}/choose`);
    D.picked = id;
    if (D.ctx.video) S.picked[D.ctx.video] = D.variants.find((t) => t.id === id);
    paintVariants();
    if (D.ctx.video) paintPicked(D.ctx.video);
  }),
  'd-approve': () => {
    const D = S.designer;
    if (!confirm('Upload this thumbnail to YouTube now?')) return;
    run(() => api('POST', `/api/videos/${D.ctx.video}/use-thumbnail`, {id: D.picked}), 'Thumbnail updated on YouTube', () => {
      delete S.picked[D.ctx.video];
      paintPicked(D.ctx.video);
      closeModal();
      return refreshYT();
    });
  },
  zoom: (el) => { const id = Number(el.dataset.id); S.zoom.has(id) ? S.zoom.delete(id) : S.zoom.add(id); el.classList.toggle('zoom'); },
  'reel-change-open': (el) => {
    const k = `change-${el.dataset.id}`;
    S.open.has(k) ? S.open.delete(k) : S.open.add(k);
    const r = S.ig.reels.find((x) => String(x.id) === el.dataset.id);
    const row = $(`[data-key="r-${el.dataset.id}"]`);
    if (r && row) setHTML(row.firstElementChild, reelHTML(r), true);
    const ta = row && row.querySelector('textarea[name="request"]');
    if (ta) ta.focus();
  },
  'reel-approve': (el) => confirm('Make the final video from this canvas?') && run(() => api('POST', `/api/reels/${el.dataset.id}/approve`), 'Making the final video…', loadInstagram),
  'reel-retry': (el) => run(() => api('POST', `/api/reels/${el.dataset.id}/retry`), '', loadInstagram),
  'reel-remove': (el) => confirm('Remove from the list? (the files stay in work/)') && run(() => api('DELETE', `/api/reels/${el.dataset.id}`), '', loadInstagram),
  'discard-new': () => confirm('Remove these videos from the list? (the files stay in work/)') && run(async () => {
    for (const r of S.ig.reels.filter((x) => x.status === 'new')) await api('DELETE', `/api/reels/${r.id}`);
  }, '', async () => { const f = part('ig-fresh').querySelector('form'); if (f) clean(f); await loadInstagram(); }),
  preset: (el) => { const t = $(`[name="${el.dataset.field}"]`); t.value = PRESETS[el.dataset.field][el.dataset.preset].map(shq).join(' '); t.form.dataset.dirty = '1'; },
};

const profileBody = (d) => Object.fromEntries(['name', 'handle', 'spoken', 'language_code', 'captions_in', 'accent', 'look', 'cta', 'jargon'].filter((k) => d.has(k)).map((k) => [k, d.get(k)]));
const clean = (f) => { delete f.dataset.dirty; };

const FORMS = {
  'yt-client': (f, d) => run(() => api('POST', '/api/youtube/client', {json: d.get('json')}), 'Key saved: now press Connect YouTube', async () => { S.state = await api('GET', '/api/state'); $('[data-view="settings"]').innerHTML = await viewSettings('youtube'); }),
  'video-meta': (f, d) => {
    const vid = f.dataset.vid;
    const thumb = S.picked[vid];
    if (!confirm(`Update this video on YouTube${thumb ? ' (title, description, tags and the new thumbnail)' : ''}?`)) return;
    run(() => api('PUT', `/api/videos/${vid}`, {approve: true, title: d.get('title'), description: d.get('description') || null, tags: d.get('tags'), thumbnail_id: thumb ? thumb.id : null}),
      'Updated on YouTube', async () => { clean(f); delete S.picked[vid]; paintPicked(vid); await refreshYT(); });
  },
  package: (f, d) => run(() => api('PUT', `/api/targets/${f.dataset.target}/package`, Object.fromEntries([...d.entries()])), 'Saved', async () => {
    clean(f);
    const it = await api('GET', `/api/items/${$(`[data-target="${f.dataset.target}"][data-act="draft-pkg"]`).dataset.item}`);
    const t = it.targets.find((x) => String(x.id) === f.dataset.target);
    if (t) setPart(`upchecks-${t.id}`, checksHTML(t.checks), true);
  }),
  publish: (f, d) => {
    const s = d.get('schedule');
    if (!confirm(`Upload to YouTube ${s ? `and make it public on ${new Date(s).toLocaleString()}` : `as ${d.get('privacy')}`}?`)) return;
    run(() => api('POST', `/api/targets/${f.dataset.target}/publish`, {confirm: true, privacy: d.get('privacy'), schedule: s || null}), 'Uploading… (watch this card)',
      (r) => watch(r.job, 'Uploading', `upjob-${f.dataset.target}`, refreshYT));
  },
  'add-upload': (f, d) => run(async () => { const it = await api('POST', '/api/uploads', {file: d.get('file'), platform: d.get('platform')}); S.open.add(`up-${it.targets[0].id}`); return it; }, '',
    async (it) => { await refreshYT(); await paintUpload(it.id, it.targets[0].id); }),
  reply: (f, d) => run(() => api('POST', `/api/comments/${f.dataset.id}/post`, {text: d.get('text')}), 'Reply posted', async () => { clean(f); await refreshYT(); }),
  ideas: (f, d) => run(() => api('POST', '/api/ideas/refresh', {topic: d.get('topic')}), 'Researching ideas…', async () => { clean(f); await refreshYT(); }),
  designer: (f) => designerSubmit(f),
  'reel-details': (f, d) => run(async () => {
    for (const r of S.ig.reels.filter((x) => x.status === 'new')) {
      await api('POST', `/api/reels/${r.id}/start`, {reference: d.get('reference'), idea: d.get('idea'), account: d.get('account')});
    }
  }, 'Started: the canvas shows up here when it is ready', async () => { clean(f); await loadInstagram(); }),
  'reel-change': (f, d) => run(async () => { await api('POST', `/api/reels/${f.dataset.id}/change`, {request: d.get('request')}); S.open.delete(`change-${f.dataset.id}`); }, 'Working on your changes…', async () => { clean(f); await loadInstagram(); }),
  'reel-posted': (f, d) => run(() => api('POST', `/api/reels/${f.dataset.id}/posted`, {url: d.get('url')}), 'Marked as posted', async () => { clean(f); await loadInstagram(); }),
  welcome: (f, d) => run(() => api('POST', '/api/profile', profileBody(d)), 'Saved. Welcome!', async () => { S.state = await api('GET', '/api/state'); location.hash = '#/youtube'; await route(); }),
  profile: (f, d) => run(() => api('PUT', '/api/profile', profileBody(d)), 'Saved', () => clean(f)),
  advanced: (f, d) => run(() => api('PUT', '/api/settings', {agent_command: d.get('agent_command'), edit_agent_command: d.get('edit_agent_command'), agent_timeout: Number(d.get('agent_timeout'))}), 'Saved', () => clean(f)),
  'yt-settings': (f, d) => run(async () => {
    S.settings = await api('PUT', '/api/settings', {
      comment_replies: d.get('comment_replies'), idea_topics: d.get('idea_topics').split('\n').map((x) => x.trim()).filter(Boolean),
      youtube: {...S.settings.youtube, privacy: d.get('privacy'), playlist: d.get('playlist'), language: d.get('language'), category: d.get('category')}});
  }, 'Saved', () => clean(f)),
  'ig-settings': (f, d) => run(async () => {
    S.settings = await api('PUT', '/api/settings', {instagram_accounts: d.get('instagram_accounts').split('\n').map((x) => x.trim()).filter(Boolean)});
    await api('PUT', '/api/profile', {look: d.get('look')});
  }, 'Saved', () => clean(f)),
};

// --- events ----------------------------------------------------------------------------------------------------------

document.addEventListener('click', (e) => {
  if (e.target.id === 'modal') return closeModal();  // the backdrop
  const el = e.target.closest('[data-act]');
  if (el && ACTIONS[el.dataset.act]) { e.preventDefault(); ACTIONS[el.dataset.act](el, e); }
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && $('#modal')) closeModal(); });
document.addEventListener('submit', (e) => {
  const f = e.target.closest('[data-form]');
  if (!f || !FORMS[f.dataset.form]) return;
  e.preventDefault();
  try { FORMS[f.dataset.form](f, new FormData(f)); } catch (err) { toast(err.message, true); }
});
let scrubTimer = null;
document.addEventListener('input', (e) => {
  const el = e.target;
  if (el.form && !el.closest('.modal')) el.form.dataset.dirty = '1';  // the form keeps what you type until you save it
  if (el.dataset && el.dataset.count && el.nextElementSibling) {
    el.nextElementSibling.textContent = `${el.value.length}/${el.dataset.count}`;
    el.nextElementSibling.classList.toggle('over', el.value.length > Number(el.dataset.count));
  }
  if (el.form && el.form.dataset.form === 'video-meta') recheck(el.form);
  if (el.dataset.words !== undefined) { const n = words(el.value); setPart('d-wc', `${n}/4 words${n > 4 ? ' – too many' : ''}`, true); }
  if (el.dataset.scrub !== undefined && S.designer) {
    S.designer.at = Number(el.value);
    setPart('d-at', clock(S.designer.at), true);
    clearTimeout(scrubTimer);
    scrubTimer = setTimeout(() => { const img = $('[data-frame]'); if (img) img.src = `/api/designer/frame?path=${encodeURIComponent(S.designer.source.path)}&at=${S.designer.at}`; }, 200);
  }
});
document.addEventListener('change', (e) => {
  const el = e.target;
  if (el.name === 'spoken') { const o = el.form.querySelector('[data-other]'); if (o) o.hidden = el.value !== 'other'; }
  if (el.dataset.check) {
    run(() => api('POST', `/api/items/${el.dataset.item}/checklist`, {key: el.dataset.check, value: el.checked}), '', async (it) => {
      const t = it.targets.find((x) => String(x.id) === el.dataset.target);
      if (t) setPart(`upchecks-${t.id}`, checksHTML(t.checks), true);
    });
  }
  if (el.id === 'files' && el.files.length) uploadFiles([...el.files]);
  if (el.dataset.actChange === 'd-source') { S.designer.source = S.designer.ctx.sources[Number(el.value)]; S.designer.at = Math.min(S.designer.at, S.designer.source.duration || 1e9); paintFrame(); }
  if (el.dataset.actChange === 'd-cutout') { S.designer.cutout = el.checked; paintPhotos(); paintCut(); }
  if (el.dataset.photoUpload !== undefined && el.files.length) {
    const files = [...el.files];
    run(async () => {
      for (const f of files) {
        toast(`Uploading ${f.name}…`);
        const p = await upload(`/api/photos/upload?name=${encodeURIComponent(f.name)}`, f);
        S.designer.ctx.photos.unshift(p);
        S.designer.photo = p.id;
        paintPhotos();
        paintCut();
      }
    }, 'Added to your photos');
  }
});
document.addEventListener('toggle', (e) => {
  const d = e.target;
  if (d.dataset && d.dataset.key) d.open ? S.open.add(d.dataset.key) : S.open.delete(d.dataset.key);
}, true);
for (const ev of ['dragenter', 'dragover']) {
  document.addEventListener(ev, (e) => { const z = e.target.closest && e.target.closest('#drop'); if (z) { e.preventDefault(); z.classList.add('over'); } });
}
document.addEventListener('dragleave', (e) => { const z = e.target.closest && e.target.closest('#drop'); if (z) z.classList.remove('over'); });
document.addEventListener('drop', (e) => {
  const z = e.target.closest && e.target.closest('#drop');
  if (!z) return;
  e.preventDefault();
  z.classList.remove('over');
  const files = [...e.dataTransfer.files].filter((f) => f.type.startsWith('video/') || /\.(mp4|mov|m4v|webm|mkv)$/i.test(f.name));
  if (!files.length) return toast('Drop video files (mp4, mov…)', true);
  uploadFiles(files);
});
window.addEventListener('hashchange', () => route());
start().catch((e) => { $('#main').innerHTML = `<section class="panel"><p class="bad">${esc(e.message)}</p></section>`; });
