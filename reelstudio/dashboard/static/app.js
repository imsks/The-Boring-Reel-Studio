// The Boring Content Studio: a Dashboard brief + YouTube and Instagram pages, one Autopilot switch, a gear for Settings. Plain JS, no build.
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
const S = {state: null, settings: null, yt: null, ig: null, page: 'overview', vids: {}, vq: {kind: 'all', q: '', sort: 'newest', page: 1},
  cm: {tab: 'needs', video: '', list: [], sel: null, checked: new Set(), edits: {}}, open: new Set(), uploads: {}, zoom: new Set(), watch: new Map(),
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
// these run inside the daemon (not as an agent process), so "cancel" could not stop them
const THREAD_JOBS = ['youtube_sync', 'ideas_research', 'thumbnail', 'youtube_upload', 'thumbnail_variants', 'cutout', 'install_rembg'];
const JOB_LABELS = {youtube_upload: 'Uploading to YouTube', youtube_sync: 'Syncing YouTube', ideas: 'Finding ideas', ideas_research: 'Researching ideas',
  comment_replies: 'Drafting replies', package: 'Writing title & description', video_improve: 'Improving a video', video_meta: 'Improving a video',
  weekly_review: 'Weekly review', thumb_text: 'Thinking of thumbnail words', thumbnail: 'Making a thumbnail', thumbnail_variants: 'Rendering thumbnails',
  cutout: 'Cutting out the photo', install_rembg: 'Installing background removal'};
const jobLabel = (j) => JOB_LABELS[j.kind] || j.kind.replace(/_/g, ' ');
const jobPct = (j) => { const m = /(\d{1,3})%\s*$/.exec((j && j.last) || ''); return m ? Math.min(100, Number(m[1])) : null; };
const since = (t) => dur(Math.max(0, Math.round(Date.now() / 1000 - Number(t))));
const dur = (s) => (s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`);

function jobBadge(j, label) {
  if (!j) return '';
  const cancel = THREAD_JOBS.includes(j.kind) ? '' : `<button class="link" data-act="cancel-job" data-id="${j.id}">cancel</button>`;
  if (j.status === 'queued') return `<span class="pill busy">${esc(label)}: waiting for its turn · <b data-since="${j.created_at}">${since(j.created_at)}</b></span> ${cancel}`;
  if (j.status === 'running') {
    const p = jobPct(j);
    return `<span class="pill busy"><i class="spin"></i> ${esc(label)}…${p !== null ? ` <b>${p}%</b>` : ''} · <b data-since="${j.started_at || j.created_at}">${since(j.started_at || j.created_at)}</b></span> ${cancel}
      ${p !== null ? `<progress class="pbar jobbar" max="100" value="${p}">${p}%</progress>` : j.last ? `<span class="small muted last">${esc(j.last)}</span>` : ''}`;
  }
  if (j.status === 'failed') return `<span class="pill bad">${esc(label)} failed</span> <details class="inline"><summary>why</summary><pre>${esc(j.log_tail || 'no details')}</pre></details>`;
  if (j.status === 'cancelled') return `<span class="pill">${esc(label)} cancelled</span>`;
  return `<span class="pill good">${esc(label)}: done in ${dur(j.elapsed)}</span>`;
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
  for (const k of [].concat(w.part || [])) setPart(k, jobBadge(j, w.label), true);
  if (TERMINAL.includes(j.status)) {
    S.watch.delete(j.id);
    if (j.status === 'failed') toast(`${w.label} failed: ${(j.log_tail || '').split('\n').filter(Boolean).slice(-1)[0] || 'see the details'}`, true);
    if (w.onDone) w.onDone(j);
  }
}

setInterval(() => {
  const now = Date.now() / 1000;
  for (const b of $$('[data-since]')) b.textContent = dur(Math.max(0, Math.round(now - Number(b.dataset.since))));
}, 1000);

// what is running right now, on every page: a pill in the top bar (uploads first, with their %)
const JOB_PAGE = {youtube_upload: '#yt/upload', package: '#yt/upload', comment_replies: '#yt/comments', ideas: '#yt/ideas', ideas_research: '#yt/ideas'};
function paintActivity(list) {
  const a = $('#activity');
  if (!a) return;
  a.hidden = !list.length;
  if (!list.length) return;
  const j = list.find((x) => x.kind === 'youtube_upload') || list[0];
  const p = jobPct(j);
  a.href = JOB_PAGE[j.kind] || '#yt';
  setHTML(a, `<i class="spin"></i> ${esc(jobLabel(j))}${p !== null ? ` <b>${p}%</b>` : ''}${list.length > 1 ? ` <span class="muted">+${list.length - 1}</span>` : ''}`);
  a.title = list.map((x) => `${jobLabel(x)}${jobPct(x) !== null ? ` ${jobPct(x)}%` : ''}${x.status === 'queued' ? ' (waiting)' : ''}`).join('\n');
  for (const x of list) if (x.kind === 'youtube_upload' && !S.watch.has(x.id)) watchUpload(x);  // also after a reload or from another tab
}

function watchUpload(job) {
  const tid = typeof job === 'object' ? job.target_id : null;
  watch(job, 'Uploading to YouTube', tid ? [`upsum-${tid}`, `uppub-${tid}`] : [], (j) => {
    if (j.status === 'done') toast(`Uploaded to YouTube ✓${j.result && j.result.url ? ` ${j.result.url}` : ''}`);
    return refreshYT();
  });
}

// --- pulse: cheap change stamps; refresh only what changed ------------------------------------------------------------

async function pulse() {
  clearTimeout(S.pulseTimer);
  try {
    const p = await api('GET', `/api/pulse?jobs=${[...S.watch.keys()].join(',')}`);
    for (const j of Object.values(p.jobs)) tickJob(j);
    paintActivity(p.active || []);
    if (p.autopilot !== S.state.autopilot) { S.state.autopilot = p.autopilot; paintAutopilot(); }
    const busy = p.busy.slice().sort().join(',');
    const changed = (k, v) => { const s = JSON.stringify(v); const c = S.stamps[k] !== undefined && S.stamps[k] !== s; S.stamps[k] = s; return c; };
    const ytChanged = ['week', 'videos', 'uploads', 'comments', 'ideas'].map((k) => changed(k, p.stamps[k])).some(Boolean) || busy !== S.busy;
    const igChanged = changed('reels', p.stamps.reels);
    S.busy = busy;
    if (ytChanged) S.ytStale = true;
    if (igChanged) S.igStale = true;
    if (ytChanged || igChanged) S.dashStale = true;
    if (S.route === 'dashboard' && S.dashStale) await loadDashboard();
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

const PAGES = {overview: 'Overview', videos: 'Videos', comments: 'Comments', ideas: 'Ideas', upload: 'Upload'};

// --- Dashboard: the brief across both platforms ------------------------------------------------------------------------

const PLATFORM_LABEL = {youtube_long: 'YouTube video', youtube_short: 'YouTube Short', instagram_reel: 'Instagram reel'};

function buildDashboard() {
  return `
    <section class="panel"><div class="row spread"><h2>Needs you</h2><span data-part="db-active"></span></div><div data-part="db-needs"></div></section>
    <section class="panel"><h2>This week</h2><div data-part="db-cadence"></div></section>
    <div class="grid2">
      <section class="panel"><div class="row spread"><h2>YouTube</h2><a href="#/youtube">Open →</a></div><div data-part="db-yt"></div></section>
      <section class="panel"><div class="row spread"><h2>Instagram</h2><a href="#/instagram">Open →</a></div><div data-part="db-ig"></div></section>
    </div>
    <section class="panel"><h2>Latest posts</h2><div data-part="db-latest"></div></section>`;
}

async function loadDashboard() {
  const o = await api('GET', '/api/dashboard');
  S.dashStale = false;
  setPart('db-needs', o.needs.length ? `<div class="needlist">${o.needs.map((n) => `<a class="needrow ${n.level}" href="${n.href}"><b>${num(n.n)}</b><span>${esc(n.text)}</span><i>→</i></a>`).join('')}</div>`
    : '<p class="muted">All clear: nothing is waiting for you. ✓</p>');
  setPart('db-active', o.active.length ? `<span class="small muted">${o.active.length} thing(s) running, see the top bar</span>` : '');
  setPart('db-cadence', `<div class="cadence">${Object.entries(o.cadence).map(([k, c]) => {
    const p = c.goal ? Math.min(100, Math.round((c.done / c.goal) * 100)) : 0;
    return `<div class="cad"><div class="row spread"><span>${PLATFORM_LABEL[k]}s</span><b class="${c.done >= c.goal && c.goal ? 'up' : ''}">${c.done} / ${c.goal}</b></div><progress class="pbar" max="100" value="${p}">${p}%</progress></div>`;
  }).join('')}</div><p class="small muted">Published since Monday vs your weekly goal.</p>`);
  const y = o.youtube;
  const w = y.week;
  const subs = y.channel && y.channel.stats ? num(Number(y.channel.stats.subscriberCount)) : '–';
  setPart('db-yt', !y.connected ? `<p class="muted">Not connected. <a href="#/settings/youtube">Set it up</a> to see your numbers.</p>` : `
    <div class="stats three"><div class="stat"><div class="l">Subscribers</div><div class="v">${subs}</div></div>
      <div class="stat"><div class="l">Views this week</div><div class="v">${w ? num(w.this.views) : '–'}</div>${w ? delta(w.this.views, w.last.views, num) : ''}</div>
      <div class="stat"><div class="l">Watch hours</div><div class="v">${w ? num(w.this.watch_hours) : '–'}</div>${w ? delta(w.this.watch_hours, w.last.watch_hours, num) : ''}</div></div>
    <p class="small muted">${y.channel ? esc(y.channel.title) + ' · ' : ''}updated ${esc(when(y.last_sync)) || 'never'}</p>`);
  const ig = o.instagram;
  setPart('db-ig', `<div class="stats four">${[['Being edited', ig.working], ['To approve', ig.canvas], ['Ready to post', ig.ready], ['Posted', ig.posted]]
    .map(([l, v]) => `<div class="stat"><div class="l">${l}</div><div class="v">${num(v)}</div></div>`).join('')}</div>
    <p class="small muted">${esc(ig.accounts.join(' · '))}</p>`);
  setPart('db-latest', o.latest.length ? o.latest.map((x) => `<div class="row spread latest">
      <span class="row"><span class="pill ${x.platform === 'instagram_reel' ? 'ig' : ''}">${PLATFORM_LABEL[x.platform]}</span><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)} ↗</a></span>
      <span class="small muted">${x.views !== null && x.views !== undefined ? `${num(x.views)} views · ` : ''}${x.at ? esc(when(x.at)) : ''}</span></div>`).join('')
    : '<p class="muted">Nothing published yet.</p>');
}
const NEEDS_API = ['videos', 'comments', 'upload'];

function leaveHTML(lp) {
  return lp ? `Where people leave: <b>${clock(lp.t)}</b>${lp.line ? ` — “${esc(lp.line)}”` : ''} <span class="muted">(−${(lp.drop * 100).toFixed(0)}%)</span>` : '';
}

function videoCard(v) {
  return `<div class="vcard" data-act="edit-video" data-vid="${esc(v.id)}" tabindex="0">
      <div class="vthumb"><img src="${esc(v.chosen_thumb || v.thumb)}" alt="" loading="lazy">
        <button class="vplay" data-act="yt-watch" data-vid="${esc(v.id)}" title="Play">▶</button>
        <span class="vkind ${v.kind}">${v.kind === 'short' ? 'Short' : 'Long'}</span></div>
      <div class="vt">${esc(v.title)}</div>
      <div class="small muted">${num(v.views)} views · click rate ${pct(v.ctr)} · ${esc(when(v.published))}${v.privacy && v.privacy !== 'public' ? ` · ${esc(v.privacy)}` : ''}</div>
      <div class="small leave">${leaveHTML(v.leave)}</div></div>`;
}

function uploadRow(u) {
  const open = S.open.has(`up-${u.target_id}`);
  const j = u.job && ['queued', 'running', 'failed'].includes(u.job.status) ? u.job : null;
  return `<div class="row spread"><span><b>${esc(u.title)}</b> <span class="pill">${u.platform === 'youtube_short' ? 'Short' : 'Long video'}</span>
      ${u.file_exists ? '' : '<span class="pill busy">file not rendered yet</span>'}</span>
      <span class="row">${u.file_exists ? `<button data-act="play" data-src="/media?path=${encodeURIComponent(u.file)}" data-title="${esc(u.title)}">▶</button>` : ''}
        <button data-act="designer" data-item="${u.item_id}">Thumbnail</button>
        <button data-act="toggle-upload" data-target="${u.target_id}" data-item="${u.item_id}">${open ? 'Close' : 'Get it ready'}</button>
        <button data-act="link-open" data-target="${u.target_id}" title="It is already on your channel: link it">Already on YouTube?</button>
        <button class="link" data-act="del-target" data-target="${u.target_id}" data-title="${esc(u.title)}" title="Remove from the upload list">Delete</button></span></div>
    ${S.open.has(`link-${u.target_id}`) ? linkForm(u) : ''}
    <div data-part="upsum-${u.target_id}" class="jobline">${j ? jobBadge(j, 'Uploading to YouTube') : ''}</div>`;
}

// link a waiting entry to the video that is already on the channel (Shorts first for a Short, long videos for a long one)
function linkForm(u) {
  const want = u.platform === 'youtube_short' ? 'short' : 'long';
  const all = (S.yt && S.yt.linkable) || [];
  const opts = [...all.filter((v) => v.kind === want), ...all.filter((v) => v.kind !== want)];
  return `<form class="row mt linkform" data-form="link-target" data-target="${u.target_id}">
    <select name="video" class="grow"><option value="">Pick the video on your channel…</option>${opts.map((v) => `<option value="${esc(v.id)}">${v.kind === 'short' ? 'Short' : 'Long'} · ${esc(v.published)} · ${esc(v.title)}</option>`).join('')}</select>
    <input name="url" placeholder="or paste its link" size="24">
    <button class="primary">Link it</button><button type="button" class="link" data-act="link-open" data-target="${u.target_id}">cancel</button></form>`;
}

// one-click real links under a description: your fixed block, this video's other posts, the channel's recent videos
function linkPicker(L) {
  if (!L) return '';
  const chip = (text, label, cls = '') => `<button type="button" class="chip ${cls}" data-act="ins-link" data-text="${esc(text)}" title="${esc(text)}">${esc(label)}</button>`;
  const cut = (s) => (s.length > 42 ? `${s.slice(0, 40)}…` : s);
  const recent = L.recent.map((x) => chip(`${x.label}: ${x.url}`, `${x.kind === 'short' ? 'Short' : 'Video'} · ${cut(x.label)}`));
  return `<div class="linkpick"><span class="small muted">Add a link (replaces a [LINK: …] placeholder, else goes above the hashtags):</span>
    <div class="chips">${L.fixed ? chip(L.fixed, '+ Your links', 'stamp') : '<a class="small" href="#/settings/youtube">Set your links</a>'}
      ${L.related.map((x) => chip(`${x.label}: ${x.url}`, `+ ${cut(x.label)}`, 'stamp')).join('')}</div>
    ${recent.length ? `<details><summary class="small">Earlier videos (${recent.length})</summary><div class="chips">${recent.join('')}</div></details>` : ''}</div>`;
}

const PLACEHOLDER_RE = /\[(?:link|url)[^\]]*\]/i;
function insertLink(ta, text) {
  const v = ta.value;
  const urls = text.match(/https?:\/\/\S+/g) || [];
  if (urls.length && urls.every((u) => v.includes(u))) return toast('Already in the description');
  const m = PLACEHOLDER_RE.exec(v);
  let at;
  if (m) {
    ta.value = v.slice(0, m.index) + text + v.slice(m.index + m[0].length);
    at = m.index + text.length;
  } else {
    const lines = v.replace(/\s+$/, '').split('\n');
    let i = lines.length;
    while (i > 0 && /^\s*(#\w+\s*)+$/.test(lines[i - 1])) i--;  // the hashtag line stays last
    const head = lines.slice(0, i).join('\n').replace(/\s+$/, '');
    const tail = lines.slice(i).join('\n').replace(/^\s+/, '');
    ta.value = `${head}${head ? '\n\n' : ''}${text}${tail ? `\n\n${tail}` : ''}`;
    at = head.length + (head ? 2 : 0) + text.length;
  }
  ta.dispatchEvent(new Event('input', {bubbles: true}));
  ta.focus();
  ta.setSelectionRange(at, at);
  toast(m ? `Replaced ${m[0]}` : 'Link added');
}

function publishedHTML(list) {
  if (!list.length) return '';
  return `<h3>Published</h3>${list.map((u) => {
    const busy = !!u.job && ['queued', 'running'].includes(u.job.status);
    const later = u.scheduled_at && new Date(u.scheduled_at) > new Date();
    const state = busy ? '' : later ? `<span class="pill good">Scheduled · public ${esc(new Date(u.scheduled_at).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}))}</span>`
      : `<span class="pill good">${u.status === 'Published' || u.scheduled_at ? 'Public' : 'Uploaded'}</span>`;
    return `<div class="inner"><div class="row spread"><span><b>${esc(u.title)}</b> <span class="pill">${u.platform === 'youtube_short' ? 'Short' : 'Long video'}</span> ${state}</span>
        <span class="row"><button data-act="edit-video" data-vid="${esc(u.video_id)}" title="Title, description, thumbnail in this studio">Edit here</button>
          <a href="${esc(u.url)}" target="_blank" rel="noopener"><button>Open on YouTube ↗</button></a>
          <a href="https://studio.youtube.com/video/${encodeURIComponent(u.video_id)}/edit" target="_blank" rel="noopener"><button>YouTube Studio ↗</button></a></span></div>
      <div data-part="upsum-${u.target_id}" class="jobline">${u.job && (busy || u.job.status === 'failed') ? jobBadge(u.job, 'Uploading to YouTube') : ''}</div></div>`;
  }).join('')}`;
}

function ideaCards(list) {
  return list.map((i, n) => `
    <div class="icard"><div class="t">${esc(i.title)}</div>
      ${i.format ? `<span class="pill">${i.format === 'short' ? 'Short' : 'Long'}</span>` : ''}
      <p>${esc(i.why || '')}</p>
      ${(i.proof || []).length ? `<div class="small muted">Proof: ${(i.proof || []).map((p) => `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a>${p.views ? ` (${Number.isFinite(Number(p.views)) ? num(p.views) : esc(p.views)} views${p.outlier ? (Number.isFinite(Number(p.outlier)) ? `, ${p.outlier}× their usual` : `, ${esc(p.outlier)}`) : ''})` : ''}`).join(' · ')}</div>` : ''}
      <div class="row mt"><button data-act="make-idea" data-n="${n}">Make this</button></div></div>`).join('');
}

function ideasHTML(o) {
  const mine = o.my_ideas.map((it) => `<div class="row small"><span>• ${esc(it.title)}</span><button class="link" data-act="drop-idea" data-id="${it.id}">remove</button></div>`).join('');
  const busy = o.busy.includes('ideas') || o.busy.includes('ideas_research');
  return `${o.ideas.list.length ? `<div class="igrid">${ideaCards(o.ideas.list)}</div>` : `<p class="muted">${busy ? 'Looking at what works…' : 'No ideas yet: press Refresh.'}</p>`}
      ${o.ideas.at ? `<p class="small muted">from ${esc(when(o.ideas.at))}</p>` : ''}
      ${mine ? `<h3>Your list</h3>${mine}` : ''}`;
}

const CONNECT_CARD = `<section class="panel row spread"><span>Connect YouTube to publish, see analytics and reply to comments.</span>
  <a href="#/settings/youtube"><button>Set up</button></a></section>`;

function buildYouTube() {
  return `<div class="ytlayout">
    <nav class="subnav" data-part="yt-sub"></nav>
    <div>
      <div data-page="overview">
        <div data-part="ov-connect"></div>
        <section class="panel" data-part="yt-week"></section>
        <section class="panel"><h2>Needs you</h2><div data-part="ov-needs"></div></section>
      </div>
      <div data-page="videos" hidden>
        <section class="panel">
          <div class="row spread"><h2>Videos</h2>
            <div class="row"><input type="search" data-vq="q" placeholder="Search titles" size="24">
              <select data-vq="sort"><option value="newest">Newest</option><option value="views">Most viewed</option><option value="dropoff">Worst drop-off</option></select></div></div>
          <div class="row tabs" data-part="v-kinds"></div>
          <div class="vgrid" data-list="vgrid"></div>
          <div class="row pager" data-part="v-pager"></div>
        </section>
      </div>
      <div data-page="comments" hidden>
        <section class="panel">
          <div class="row spread"><h2>Comments</h2><span class="row"><span data-part="cm-bulk"></span><span data-part="cm-btn"></span></span></div>
          <p class="small muted" data-part="cm-mode"></p>
          <div class="row spread"><div class="row tabs" data-part="cm-tabs"></div><select data-cm-video></select></div>
          <div class="inbox">
            <div class="inbox-list" data-list="cm-list"></div>
            <div class="inbox-detail" data-part="cm-detail"></div>
          </div>
          <p class="small muted">Keys: <b>j</b>/<b>k</b> next/previous · <b>a</b> approve &amp; post · <b>s</b> skip · <b>e</b> edit the draft</p>
        </section>
      </div>
      <div data-page="ideas" hidden>
        <section class="panel">
          <div class="row spread"><h2>Ideas</h2>
            <form class="row" data-form="ideas"><input name="topic" placeholder="topic (optional)" size="28"><span data-part="ideas-btn"></span></form></div>
          <div data-part="ideas"></div>
        </section>
      </div>
      <div data-page="upload" hidden>
        <section class="panel">
          <h2>Upload</h2>
          <div data-list="uploads"></div>
          <div data-part="yt-uploaded" class="mt"></div>
        </section>
      </div>
      <div data-part="yt-connect-page"></div>
    </div></div>`;
}

function showPage(page) {
  S.page = PAGES[page] ? page : 'overview';
  const on = S.state.youtube.connected;
  setPart('yt-sub', Object.entries(PAGES).map(([k, l]) => `<a href="#yt/${k}" class="${k === S.page ? 'on' : ''}">${l}${
    k === 'comments' && S.yt && S.yt.needs && S.yt.needs.comments ? ` <span class="count">${S.yt.needs.comments}</span>` : ''}</a>`).join(''), true);
  const blocked = !on && NEEDS_API.includes(S.page);
  for (const p of $$('[data-page]', S.built.youtube)) p.hidden = blocked || p.dataset.page !== S.page;
  setPart('yt-connect-page', blocked ? CONNECT_CARD : '', true);
}

// refresh what the current page shows (and the overview data every page uses)
async function loadYouTube() {
  const o = await api('GET', '/api/youtube/overview');
  S.yt = o;
  S.state.youtube = o.youtube;
  S.ytStale = false;
  const on = o.youtube.connected;
  showPage(S.page);
  const busyIdeas = o.busy.includes('ideas') || o.busy.includes('ideas_research');
  setPart('ideas-btn', `<button ${busyIdeas ? 'disabled' : ''}>${busyIdeas ? 'Researching…' : 'Refresh'}</button>`);
  setPart('ideas', ideasHTML(o));
  setPart('ov-connect', on ? '' : CONNECT_CARD);
  if (!on) {
    setPart('yt-week', '<p class="muted">Your numbers show up here once YouTube is connected.</p>');
    setPart('ov-needs', o.ideas.list.length ? `<h3>Latest ideas</h3>${o.ideas.list.slice(0, 3).map((i) => `<div class="row small">• ${esc(i.title)}</div>`).join('')}<p><a href="#yt/ideas">All ideas →</a></p>` : '<p class="muted">Nothing yet.</p>');
    return;
  }
  setPart('yt-week', weekHTML(o));
  const n = o.needs;
  for (const v of n.dropoff) S.vids[v.id] = v;
  setPart('ov-needs', `
    <div class="needs">
      <a class="need" href="#yt/comments"><b>${num(n.comments)}</b><span>comment${n.comments === 1 ? '' : 's'} waiting for a reply →</span></a>
      <div class="need"><b>Where people leave</b>${n.dropoff.map((v) => `<button class="link left" data-act="edit-video" data-vid="${esc(v.id)}">${esc(v.title)}<br><span class="small muted">${leaveHTML(v.leave)}</span></button>`).join('') || '<span class="small muted">No retention data yet.</span>'}</div>
      <div class="need"><b>Latest ideas</b>${o.ideas.list.slice(0, 3).map((i) => `<a class="small" href="#yt/ideas">• ${esc(i.title)}</a>`).join('') || '<span class="small muted">None yet: <a href="#yt/ideas">get some</a></span>'}</div>
    </div>`);
  reconcile($('[data-list="uploads"]'), o.uploads.map((u) => ({key: `up-${u.target_id}`, html: uploadRow(u), cls: 'inner'})),
    '<p class="small muted">Nothing waiting to upload. Shorts from finished Instagram reels show up here by themselves.</p>');
  setPart('yt-uploaded', publishedHTML(o.published || []), true);
  const drafting = o.busy.includes('comment_replies');
  const mode = S.settings && S.settings.comment_replies === 'auto_simple' && S.state.autopilot;
  setPart('cm-btn', `<button data-act="draft-replies" ${drafting || !n.comments ? 'disabled' : ''}>${drafting ? 'Drafting replies…' : 'Draft replies'}</button>`);
  setPart('cm-mode', mode ? 'Short thank-you comments get their reply posted by themselves (see Auto-replied, with undo). Everything else waits for you.' : 'Every reply waits for your Approve.');
  if (S.page === 'videos') await loadVideos();
  if (S.page === 'comments') await loadComments();
}

// --- Videos page: grid, filters, paging ---

async function loadVideos() {
  const q = S.vq;
  const r = await api('GET', `/api/youtube/videos?${new URLSearchParams({kind: q.kind, q: q.q, sort: q.sort, page: q.page})}`);
  q.page = r.page;
  for (const v of r.videos) S.vids[v.id] = v;
  setPart('v-kinds', [['all', 'All'], ['long', 'Long'], ['short', 'Shorts']].map(([k, l]) => `<button class="tab ${q.kind === k ? 'on' : ''}" data-act="v-kind" data-kind="${k}">${l} <span class="count">${r.counts[k]}</span></button>`).join(''), true);
  reconcile($('[data-list="vgrid"]'), r.videos.map((v) => ({key: `v-${v.id}`, html: videoCard(v), cls: `vcell ${S.drawer === v.id ? 'on' : ''}`})),
    `<p class="muted">${q.q ? 'No video matches that search.' : 'No videos synced yet.'}</p>`);
  setPart('v-pager', r.pages > 1 ? `<button data-act="v-page" data-page="${r.page - 1}" ${r.page <= 1 ? 'disabled' : ''}>← Newer</button>
    <span class="small muted">page ${r.page} of ${r.pages} · ${r.total} videos</span>
    <button data-act="v-page" data-page="${r.page + 1}" ${r.page >= r.pages ? 'disabled' : ''}>Older →</button>` : `<span class="small muted">${r.total} video${r.total === 1 ? '' : 's'}</span>`, true);
}

// --- Comments page: an inbox ---

const CM_TABS = [['needs', 'Needs reply'], ['questions', 'Questions'], ['auto', 'Auto-replied'], ['done', 'Done'], ['skipped', 'Skipped']];

function commentRow(c) {
  const ready = ['new', 'draft'].includes(c.status) && (c.draft || '').trim();
  const canBulk = ['new', 'draft'].includes(c.status);
  return `<div class="crow" data-act="cm-select" data-id="${esc(c.id)}">
      ${canBulk ? `<input type="checkbox" data-cm-check="${esc(c.id)}" ${S.cm.checked.has(c.id) ? 'checked' : ''} title="select">` : '<span class="cbox"></span>'}
      <div class="cbody"><div class="small">${ready ? '<span class="dot" title="draft ready"></span>' : ''}<b>${esc(c.author || 'someone')}</b> <span class="muted">· ${esc(c.video_title || c.video_id)} · ${esc(when(c.published_at))}</span></div>
        <div class="clamp2">${esc(c.text)}</div></div></div>`;
}

function commentDetail(c) {
  if (!c) return `<p class="muted">${S.cm.list.length ? 'Pick a comment on the left.' : 'Nothing here. 🎉'}</p>`;
  const open = ['new', 'draft'].includes(c.status);
  const text = S.cm.edits[c.id] ?? c.draft ?? '';
  return `<div class="small muted"><b>${esc(c.author || 'someone')}</b> · ${esc(when(c.published_at))}${c.note ? ` · ${esc(c.note)}` : ''}</div>
    <p class="small">on <button class="link" data-act="yt-watch" data-vid="${esc(c.video_id)}">▶ ${esc(c.video_title || c.video_id)}</button>
      <a class="small" href="https://www.youtube.com/watch?v=${encodeURIComponent(c.video_id)}&lc=${encodeURIComponent(c.id)}" target="_blank" rel="noopener">open on YouTube ↗</a></p>
    <blockquote class="cfull">${esc(c.text)}</blockquote>
    ${open ? `<form data-form="reply" data-id="${esc(c.id)}">
        <label>Your reply ${c.status === 'new' && !text ? '<span class="muted">(no draft yet: type one, or press Draft replies)</span>' : ''}</label>
        <textarea name="text" rows="5" data-cm-draft="${esc(c.id)}">${esc(text)}</textarea>
        <div class="row mt"><button class="primary">Approve &amp; post <span class="kbd">a</span></button>
          <button type="button" data-act="skip" data-id="${esc(c.id)}">Skip <span class="kbd">s</span></button></div></form>`
      : `<h3>Reply</h3><blockquote class="cfull mine">${esc(c.draft || '(answered elsewhere)')}</blockquote>
        ${c.status === 'posted' ? `<button data-act="undo" data-id="${esc(c.id)}">Undo (delete the reply)</button>` : ''}`}`;
}

async function loadComments(selectAfter) {
  const cm = S.cm;
  const r = await api('GET', `/api/youtube/comments?${new URLSearchParams({tab: cm.tab, video: cm.video})}`);
  cm.list = r.comments;
  cm.checked = new Set([...cm.checked].filter((id) => r.comments.some((c) => c.id === id)));
  setPart('cm-tabs', CM_TABS.map(([k, l]) => `<button class="tab ${cm.tab === k ? 'on' : ''}" data-act="cm-tab" data-tab="${k}">${l} <span class="count">${r.counts[k]}</span></button>`).join(''), true);
  const sel = $('[data-cm-video]');
  if (sel && document.activeElement !== sel) {
    sel.innerHTML = `<option value="">All videos</option>${r.videos.map((v) => `<option value="${esc(v.id)}" ${cm.video === v.id ? 'selected' : ''}>${esc(v.title.slice(0, 60))} (${v.count})</option>`).join('')}`
      + (cm.video && !r.videos.some((v) => v.id === cm.video) ? `<option value="${esc(cm.video)}" selected>(this video)</option>` : '');
  }
  if (selectAfter !== undefined) cm.sel = selectAfter;
  if (!cm.list.some((c) => c.id === cm.sel)) cm.sel = cm.list.length ? cm.list[0].id : null;
  reconcile($('[data-list="cm-list"]'), cm.list.map((c) => ({key: `c-${c.id}`, html: commentRow(c), cls: c.id === cm.sel ? 'on' : ''})),
    '<p class="muted small pad">Nothing here.</p>');
  paintBulk();
  paintDetail(false);
}

function paintDetail(force = true) {
  const c = S.cm.list.find((x) => x.id === S.cm.sel);
  setPart('cm-detail', commentDetail(c), force);
  for (const row of $$('[data-list="cm-list"] > [data-key]')) row.classList.toggle('on', row.dataset.key === `c-${S.cm.sel}`);
}

function selectComment(id, focus = false) {
  if (!id) return;
  S.cm.sel = id;
  paintDetail(true);
  const row = $(`[data-list="cm-list"] > [data-key="c-${CSS.escape(id)}"]`);
  if (row) row.scrollIntoView({block: 'nearest'});
  if (focus) { const t = $('[data-cm-draft]'); if (t) t.focus(); }
}

// the comment after `id` in the list (or before it, at the end): where to go once it is handled
function nextAfter(id) {
  const l = S.cm.list;
  const i = l.findIndex((c) => c.id === id);
  return (l[i + 1] || l[i - 1] || {}).id || null;
}

function moveComment(step) {
  const l = S.cm.list;
  const i = l.findIndex((c) => c.id === S.cm.sel);
  const n = l[Math.min(l.length - 1, Math.max(0, i + step))];
  if (n) selectComment(n.id);
}

function paintBulk() {
  const n = S.cm.checked.size;
  const canSimple = ['needs'].includes(S.cm.tab);
  setPart('cm-bulk', n ? `<span class="small">${n} selected</span> <button class="primary" data-act="cm-bulk-post">Approve all</button> <button class="link" data-act="cm-clear">clear</button>`
    : canSimple ? '<button data-act="cm-simple">Select simple thank-yous</button>' : '', true);
}

async function postComment(id, text) {
  const next = nextAfter(id);
  delete S.cm.edits[id];
  await api('POST', `/api/comments/${id}/post`, {text});
  await loadComments(next);
  toast('Reply posted');
}

async function skipComment(id) {
  const next = nextAfter(id);
  await api('POST', `/api/comments/${id}/skip`);
  await loadComments(next);
}

// --- the side drawer (video editor) ---

function openDrawer(html) {
  let d = $('#drawer');
  if (!d) {
    d = document.createElement('aside');
    d.id = 'drawer';
    d.className = 'drawer';
    document.body.appendChild(d);
  }
  d.innerHTML = `<button class="modal-x" data-act="close-drawer" aria-label="Close">×</button><div class="drawer-body">${html}</div>`;
  document.body.classList.add('drawer-open');
  return d.querySelector('.drawer-body');
}

function closeDrawer() {
  const d = $('#drawer');
  if (!d) return true;
  if (editing(d) && !confirm('Close the editor? Your unsaved changes are lost.')) return false;
  d.remove();
  document.body.classList.remove('drawer-open');
  S.drawer = null;
  for (const c of $$('[data-list="vgrid"] > .on')) c.classList.remove('on');
  return true;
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
  if (S.drawer === vid) return;
  if (S.drawer && !closeDrawer()) return;
  S.drawer = vid;
  for (const c of $$('[data-list="vgrid"] > [data-key]')) c.classList.toggle('on', c.dataset.key === `v-${vid}`);
  const v = S.vids[vid] || {};
  const more = openDrawer(`<h2 class="dtitle">${esc(v.title || vid)}</h2><p class="muted">Loading the current title and description from YouTube…</p>`);
  let m;
  try {
    m = await api('GET', `/api/videos/${vid}/meta`);
  } catch (e) {
    more.innerHTML = `<p class="bad">${esc(e.message)}</p>`;
    return;
  }
  if (S.drawer !== vid) return;
  const c = m.current;
  S.meta = S.meta || {};
  S.meta[vid] = m;
  more.innerHTML = `<div class="editor">
    ${v.thumb ? `<div class="dhead"><button class="thumbbtn" data-act="yt-watch" data-vid="${esc(vid)}"><img src="${esc(v.chosen_thumb || v.thumb)}" alt=""><span>▶</span></button>
      <div><div class="small muted">${num(v.views)} views · click rate ${pct(v.ctr)} · ${v.kind === 'short' ? 'Short' : 'Long video'}</div><div class="small">${leaveHTML(v.leave)}</div></div></div>` : ''}
    <div class="row"><button data-act="improve" data-vid="${esc(vid)}">✨ Improve with AI</button><button data-act="designer" data-vid="${esc(vid)}">Thumbnail…</button><span data-part="vjob-${esc(vid)}"></span></div>
    <div class="cmp">
      <form data-form="video-meta" data-vid="${esc(vid)}">
        <h3>On YouTube now · your version</h3>
        <label>Title</label><input class="wide" name="title" value="${esc(c.title)}" maxlength="100" data-count="60"><div class="counter">${c.title.length}/60</div>
        <label>Description</label><textarea name="description" rows="12">${esc(c.description)}</textarea>
        ${linkPicker(m.links)}
        <label>Tags (comma separated)</label><input class="wide" name="tags" value="${esc(c.tags.join(', '))}">
        <div data-part="vchk-${esc(vid)}">${checksHTML(m.checks)}</div>
        <div data-part="vthumb-${esc(vid)}"></div>
        <div class="row mt"><button class="primary">Approve → update on YouTube</button></div>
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
  const up = t.upload;
  const uploading = up && ['queued', 'running'].includes(up.status);
  const why = uploading ? 'uploading now: the progress is below' : !yt.connected ? 'connect YouTube first' : !t.file_url ? 'the video file is not there yet' : blocked.length ? `${blocked.length} thing(s) left above` : '';
  setHTML(more, `
    <div class="row"><button data-act="draft-pkg" data-item="${it.id}" data-target="${t.id}">✨ Write it with AI</button>
      <span data-part="upjob-${t.id}"></span><span data-part="updraft-${t.id}">${t.draft && t.draft.status === 'draft' ? `<button data-act="use-draft" data-job="${t.draft.id}" data-item="${it.id}" data-target="${t.id}">Use the AI draft</button>` : ''}</span></div>
    <form data-form="package" data-target="${t.id}">
      <label>Title</label><input class="wide" name="title" value="${esc(p.title)}" maxlength="100" data-count="60"><div class="counter">${(p.title || '').length}/60</div>
      <label>Description (the first 150 characters are what people see)</label><textarea name="description" rows="5">${esc(p.description)}</textarea>
      ${linkPicker(t.links)}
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
      <button class="primary" ${why ? 'disabled' : ''}>${uploading ? 'Uploading…' : 'Upload…'}</button>
      <span class="small muted">${why ? esc(why) : `asks before it uploads · ${num(yt.quota_left)} of ${num(yt.quota_daily)} daily units left (an upload uses ~1,650)`}</span>
    </form>
    <div data-part="uppub-${t.id}" class="jobline">${up && (uploading || up.status === 'failed') ? jobBadge(up, 'Uploading to YouTube') : ''}</div>`, force);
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
  const D = S.designer = {ctx, photo: null, cutout: ctx.rembg, source: ctx.sources[0] || null, at: 5, variants: [], picked: null, made: false, busy: false};
  if (!D.source && ctx.photos.length) D.photo = ctx.photos[0].id;
  const step = (n, title, lock) => `<h3 class="dhd"><i data-num="${n}">${n}</i> ${title} <span data-part="d-s${n}"></span></h3>${lock ? `<p class="lockmsg small">${lock}</p>` : ''}`;
  box.innerHTML = `<button class="modal-x" data-act="close-modal" aria-label="Close">×</button>
    <h2>Thumbnail · ${esc(ctx.title)}</h2>
    <div class="dgrid">
      <section class="dstep" data-step="1">
        ${step(1, 'Choose the face')}
        <p class="small muted">${ctx.sources.length ? 'Scrub to a good frame and press <b>Use this frame</b>, or pick one of your photos.' : 'Pick one of your photos, or upload one.'}</p>
        <div data-part="d-frame"></div>
        <div class="row spread mt"><b class="small">Your photos</b>
          <label class="linklike">+ Upload photos<input type="file" accept="image/*,.heic,.heif" multiple hidden data-photo-upload></label></div>
        <div data-part="d-photos" class="photos"></div>
        <div data-part="d-cut" class="mt"></div>
      </section>
      <form data-form="designer" class="dform">
        <fieldset class="dstep" data-step="2">
          ${step(2, 'Words', 'Choose the face first.')}
          <div class="row"><input name="text" class="grow" placeholder="1 to 4 words, *word* = brand colour" maxlength="60" data-words autocomplete="off">
            <button type="button" data-act="d-suggest">✨ Suggest</button></div>
          <div class="small muted" data-part="d-wc"></div>
          <div data-part="d-suggestions" class="chips"></div>
          <label>Stamp (optional): a number or score</label><input name="stamp" maxlength="10" placeholder="4/10 · $500 · ≈550→20" class="w160">
        </fieldset>
        <fieldset class="dstep" data-step="3">
          ${step(3, 'Layouts', 'Type the words first.')}
          <div class="row">${Object.entries(ctx.layouts).map(([k, l]) => `<label class="inline"><input type="checkbox" name="layout" value="${k}" checked> ${esc(l)}</label>`).join('')}</div>
          <div class="row mt"><button class="primary big" data-make>Make the variants</button><span class="small muted" data-part="d-why"></span><span data-part="d-job"></span></div>
        </fieldset>
      </form>
    </div>
    <section class="dstep" data-step="4">
      ${step(4, 'Pick one')}
      <div data-part="d-variants"></div>
      <div data-part="d-pick"></div>
    </section>`;
  paintFrame();
  paintPhotos();
  paintCut();
  paintVariants(ctx.thumbs.map((t) => ({...t, label: 'earlier'})));
}

// Steps unlock in order: face → words → make → pick. Each is "done" only when its input is valid.
function designerState() {
  const D = S.designer;
  const f = $('form[data-form="designer"]');
  const n = f ? words(f.elements.namedItem('text').value) : 0;
  const layouts = f ? f.querySelectorAll('[name="layout"]:checked').length : 0;
  const done = [D.ctx.photos.some((p) => p.id === D.photo), n >= 1 && n <= 4, D.made, !!D.picked];
  const why = !done[0] ? 'Choose the face in step 1' : n > 4 ? 'Cut the words to 4 or fewer' : !n ? 'Type 1 to 4 words' : !layouts ? 'Tick at least one layout' : '';
  return {done, n, why, canMake: !why && !D.busy};
}

function paintSteps() {
  const D = S.designer;
  if (!D) return;
  const {done, n, why, canMake} = designerState();
  const current = done.indexOf(false);
  const locked = [false, !done[0], !(done[0] && done[1]), false];
  document.querySelectorAll('.dstep').forEach((sec) => {
    const i = Number(sec.dataset.step) - 1;
    sec.classList.toggle('done', done[i]);
    sec.classList.toggle('current', i === current);
    sec.classList.toggle('locked', locked[i]);
    if (sec.tagName === 'FIELDSET') sec.disabled = locked[i];
    sec.querySelector('[data-num]').textContent = done[i] ? '✓' : i + 1;
  });
  const p = D.ctx.photos.find((x) => x.id === D.photo);
  setPart('d-s1', p ? `<img class="hdthumb" src="${esc(D.cutout && p.cut ? p.cut_url : p.url)}" alt="">` : '', true);
  setPart('d-wc', n ? `<span class="${n > 4 ? 'bad' : ''}">${n}/4 words${n > 4 ? ' – too many' : ''}</span>` : '', true);
  const make = $('[data-make]');
  if (make) { make.disabled = !canMake; make.textContent = D.busy ? 'Making…' : D.made ? 'Make them again' : 'Make the variants'; }
  setPart('d-why', locked[2] ? '' : why, true);
  const useFrame = $('[data-act="d-use-frame"]');
  if (useFrame) useFrame.classList.toggle('primary', !done[0]);
}

function choosePhoto(id, {focusWords = true} = {}) {
  const D = S.designer;
  D.photo = id;
  paintPhotos();
  paintCut();
  paintSteps();
  const t = $('form[data-form="designer"] [name="text"]');
  if (focusWords && id && t && !t.value.trim()) t.focus({preventScroll: true});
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
      <button type="button" data-act="d-use-frame" class="${D.ctx.photos.some((p) => p.id === D.photo) ? '' : 'primary'}">Use this frame</button></div>`, true);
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
  const card = (t) => `<div class="var ${D.picked === t.id ? 'on' : ''}">
      <img src="${esc(t.url)}?v=${t.id}" alt="" data-act="d-pick" data-id="${t.id}">
      <div class="row spread small"><span>${t.label && t.label !== 'earlier' ? `${esc(t.label)} · ` : ''}${t.width}×${t.height} · ${mb(t.bytes)} ${t.ok === false || t.width !== 1280 || t.height !== 720 || t.bytes >= 2097152 ? '<span class="pill bad">not 1280×720 / < 2 MB</span>' : '<span class="pill good">ok</span>'}</span>
        <button data-act="d-pick" data-id="${t.id}" ${D.picked === t.id ? 'class="primary"' : ''}>${D.picked === t.id ? '✓ Picked' : 'Pick'}</button></div></div>`;
  const fresh = D.variants.filter((t) => t.label !== 'earlier');
  const earlier = D.variants.filter((t) => t.label === 'earlier');
  setPart('d-variants', `${fresh.length ? `<div class="variants">${fresh.map(card).join('')}</div>` : '<p class="small muted">Your new variants show up here after step 3.</p>'}
    ${earlier.length ? `<details data-key="d-earlier" class="mt" ${S.open.has('d-earlier') ? 'open' : ''}><summary>Earlier thumbnails (${earlier.length})</summary><div class="variants">${earlier.map(card).join('')}</div></details>` : ''}`, true);
  paintSteps();
  const picked = D.variants.find((t) => t.id === D.picked);
  setPart('d-pick', !picked ? '' : D.ctx.video ? `<div class="row mt"><button class="primary big" data-act="d-approve">Approve → upload to YouTube</button>
      <span class="small muted">Or close: it is kept as the picked thumbnail and goes up with the video's Approve.</span></div>`
    : '<p class="small muted mt">Picked: it is used when this video is uploaded.</p>', true);
}

async function designerSubmit(f) {
  const D = S.designer;
  const {why, canMake} = designerState();
  if (!canMake) return why && toast(why, true);
  const d = new FormData(f);
  const body = {item_id: D.ctx.item_id, photo: D.photo, cutout: D.cutout && D.ctx.rembg, text: d.get('text').trim(), stamp: d.get('stamp'), layouts: d.getAll('layout')};
  D.busy = true;
  paintSteps();
  const r = await run(() => api('POST', '/api/designer/render', body));
  if (!r) { D.busy = false; paintSteps(); return; }
  watch(r.job, 'Rendering the variants', 'd-job', async (j) => {
    if (!S.designer) return;
    S.designer.busy = false;
    if (j.status !== 'done') return paintSteps();
    const res = j.result || {};
    if (res.note) toast(res.note, true);
    S.designer.made = true;
    paintVariants([...(res.thumbs || []), ...S.designer.variants.filter((v) => v.label === 'earlier')]);
    if (body.cutout) { const p = S.designer.ctx.photos.find((x) => x.id === body.photo); if (p) { p.cut = true; paintPhotos(); paintCut(); } }
    const s4 = $('.dstep[data-step="4"]');
    if (s4) s4.scrollIntoView({behavior: 'smooth', block: 'start'});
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
    <section class="panel hero"><h2>Welcome to The Boring Content Studio</h2>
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
        <label>Links in every description (pasted as written, just above the hashtags; the AI adds matching earlier videos itself)</label>
        <textarea name="description_links" rows="4" placeholder="FOLLOW ON INSTAGRAM:&#10;@you — https://www.instagram.com/you">${esc(s.description_links || '')}</textarea>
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
  let [name, arg] = (location.hash.replace(/^#\/?/, '') || 'dashboard').split('/');
  if (name === 'yt') name = 'youtube';
  const r = S.state.has_profile ? (['dashboard', 'youtube', 'instagram', 'settings'].includes(name) ? name : 'dashboard') : 'welcome';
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
    if (r === 'dashboard') view.innerHTML = buildDashboard();
    if (r === 'youtube') view.innerHTML = buildYouTube();
    if (r === 'instagram') view.innerHTML = buildInstagram();
  }
  try {
    if (r === 'dashboard') await loadDashboard();
    if (r === 'youtube') {
      const page = PAGES[arg] ? arg : S.page;
      const changed = page !== S.page;
      S.page = page;
      showPage(page);
      if (fresh || S.ytStale) await loadYouTube();
      else if (changed && page === 'videos') await loadVideos();
      else if (changed && page === 'comments') await loadComments();
    }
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
  'close-drawer': () => closeDrawer(),
  'v-kind': (el) => { S.vq.kind = el.dataset.kind; S.vq.page = 1; loadVideos(); },
  'v-page': (el) => { S.vq.page = Number(el.dataset.page); loadVideos().then(() => $('[data-page="videos"]').scrollIntoView({block: 'start'})); },
  'cm-tab': (el) => { S.cm.tab = el.dataset.tab; S.cm.sel = null; S.cm.checked.clear(); loadComments(); },
  'cm-select': (el, e) => { if (!e.target.closest('input')) selectComment(el.dataset.id); },
  'cm-simple': () => {
    for (const c of S.cm.list) if (c.simple && ['new', 'draft'].includes(c.status) && (c.draft || '').trim()) S.cm.checked.add(c.id);
    if (!S.cm.checked.size) return toast('No simple thank-you with a drafted reply here (press Draft replies first)', true);
    for (const b of $$('[data-cm-check]')) b.checked = S.cm.checked.has(b.dataset.cmCheck);
    paintBulk();
  },
  'cm-clear': () => { S.cm.checked.clear(); for (const b of $$('[data-cm-check]')) b.checked = false; paintBulk(); },
  'cm-bulk-post': () => {
    const ids = [...S.cm.checked];
    const rows = S.cm.list.filter((c) => S.cm.checked.has(c.id));
    const missing = rows.filter((c) => !(c.draft || '').trim()).length;
    if (missing) return toast(`${missing} selected comment(s) have no drafted reply yet`, true);
    if (!confirm(`Post ${ids.length} replies on YouTube?\n\n${rows.slice(0, 5).map((c) => `“${c.text.slice(0, 50)}” → “${c.draft.slice(0, 50)}”`).join('\n')}${rows.length > 5 ? '\n…' : ''}`)) return;
    run(() => api('POST', '/api/comments/bulk-post', {ids, confirm: true}), '', async (r) => {
      toast(`${r.posted.length} posted${r.failed.length ? `, ${r.failed.length} failed: ${r.failed[0].error}` : ''}`, !!r.failed.length);
      S.cm.checked.clear();
      await loadComments();
    });
  },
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
  'link-open': (el) => {
    const k = `link-${el.dataset.target}`;
    S.open.has(k) ? S.open.delete(k) : S.open.add(k);
    const u = S.yt.uploads.find((x) => String(x.target_id) === el.dataset.target);
    const row = $(`[data-key="up-${el.dataset.target}"]`);
    if (u && row) setHTML(row.firstElementChild, uploadRow(u), true);
  },
  'del-target': (el) => confirm(`Delete "${el.dataset.title}" from the upload list?\nNothing is deleted on YouTube or Instagram, and the video files stay.`) && run(async () => {
    await api('DELETE', `/api/targets/${el.dataset.target}`);
    S.open.delete(`up-${el.dataset.target}`);
    S.open.delete(`link-${el.dataset.target}`);
  }, 'Deleted', refreshYT),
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
  skip: (el) => run(() => skipComment(el.dataset.id)),
  undo: (el) => confirm('Delete this reply from YouTube?') && run(async () => { const next = nextAfter(el.dataset.id); await api('POST', `/api/comments/${el.dataset.id}/undo`); await loadComments(next); }, 'Reply deleted'),
  'make-idea': (el) => run(() => api('POST', '/api/ideas/make', S.yt.ideas.list[Number(el.dataset.n)]), 'Added to your list', refreshYT),
  'drop-idea': (el) => run(() => api('DELETE', `/api/items/${el.dataset.id}`), '', refreshYT),
  designer: (el) => openDesigner(el.dataset.vid ? `video=${encodeURIComponent(el.dataset.vid)}` : `item=${el.dataset.item}`),
  'd-photo': (el) => choosePhoto(el.dataset.id),
  'ins-link': (el) => { const ta = el.closest('form') && el.closest('form').querySelector('textarea[name="description"]'); if (ta) insertLink(ta, el.dataset.text); },
  'd-del-photo': (el) => confirm('Delete this photo from your library?') && run(async () => {
    await api('DELETE', `/api/photos/${el.dataset.id}`);
    const D = S.designer;
    D.ctx.photos = D.ctx.photos.filter((p) => p.id !== el.dataset.id);
    choosePhoto(D.photo === el.dataset.id ? null : D.photo, {focusWords: false});
  }),
  'd-use-frame': () => run(async () => {
    const D = S.designer;
    const p = await api('POST', '/api/photos/frame', {path: D.source.path, at: D.at});
    D.ctx.photos.unshift(p);
    choosePhoto(p.id);
  }, 'Frame chosen'),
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
    return run(() => api('POST', `/api/targets/${f.dataset.target}/publish`, {confirm: true, privacy: d.get('privacy'), schedule: s || null}), 'Upload started: the progress shows on this card and at the top',
      (r) => {
        const b = f.querySelector('button.primary');
        if (b) { b.disabled = true; b.textContent = 'Uploading…'; }
        watchUpload(typeof r.job === 'object' ? r.job : {id: r.job, target_id: Number(f.dataset.target), kind: 'youtube_upload', status: 'running'});
      });
  },
  'link-target': (f, d) => run(() => api('POST', `/api/targets/${f.dataset.target}/link`, {video: (d.get('url') || '').trim() || d.get('video')}),
    'Linked: it is under Published now', async () => { S.open.delete(`link-${f.dataset.target}`); clean(f); await refreshYT(); }),
  reply: (f, d) => run(() => postComment(f.dataset.id, d.get('text'))),
  ideas: (f, d) => run(() => api('POST', '/api/ideas/refresh', {topic: d.get('topic')}), 'Researching ideas…', async () => { clean(f); await refreshYT(); }),
  designer: (f) => designerSubmit(f),
  'reel-details': (f, d) => run(async () => {
    for (const r of S.ig.reels.filter((x) => x.status === 'new')) {
      await api('POST', `/api/reels/${r.id}/start`, {reference: d.get('reference'), idea: d.get('idea'), account: d.get('account')});
    }
  }, 'Started: the canvas shows up here when it is ready', async () => { clean(f); await loadInstagram(); }),
  'reel-change': (f, d) => run(async () => { await api('POST', `/api/reels/${f.dataset.id}/change`, {request: d.get('request')}); S.open.delete(`change-${f.dataset.id}`); }, 'Working on your changes…', async () => { clean(f); await loadInstagram(); }),
  'reel-posted': (f, d) => run(() => api('POST', `/api/reels/${f.dataset.id}/posted`, {url: d.get('url')}), 'Marked as posted', async () => { clean(f); await loadInstagram(); }),
  welcome: (f, d) => run(() => api('POST', '/api/profile', profileBody(d)), 'Saved. Welcome!', async () => { S.state = await api('GET', '/api/state'); location.hash = '#/dashboard'; await route(); }),
  profile: (f, d) => run(() => api('PUT', '/api/profile', profileBody(d)), 'Saved', () => clean(f)),
  advanced: (f, d) => run(() => api('PUT', '/api/settings', {agent_command: d.get('agent_command'), edit_agent_command: d.get('edit_agent_command'), agent_timeout: Number(d.get('agent_timeout'))}), 'Saved', () => clean(f)),
  'yt-settings': (f, d) => run(async () => {
    S.settings = await api('PUT', '/api/settings', {
      comment_replies: d.get('comment_replies'), idea_topics: d.get('idea_topics').split('\n').map((x) => x.trim()).filter(Boolean),
      description_links: d.get('description_links').trim(),
      youtube: {...S.settings.youtube, privacy: d.get('privacy'), playlist: d.get('playlist'), language: d.get('language'), category: d.get('category')}});
  }, 'Saved', () => clean(f)),
  'ig-settings': (f, d) => run(async () => {
    S.settings = await api('PUT', '/api/settings', {instagram_accounts: d.get('instagram_accounts').split('\n').map((x) => x.trim()).filter(Boolean)});
    await api('PUT', '/api/profile', {look: d.get('look')});
  }, 'Saved', () => clean(f)),
};

// --- events ----------------------------------------------------------------------------------------------------------

// a button shows a spinner and ignores clicks while its request is in flight
function busyWhile(btn, r) {
  if (!btn || btn.tagName !== 'BUTTON' || !r || typeof r.then !== 'function') return;
  btn.classList.add('busy');
  btn.setAttribute('aria-busy', 'true');
  r.finally(() => { btn.classList.remove('busy'); btn.removeAttribute('aria-busy'); });
}

document.addEventListener('click', (e) => {
  if (e.target.id === 'modal') return closeModal();  // the backdrop
  const el = e.target.closest('[data-act]');
  if (!el || !ACTIONS[el.dataset.act]) return;
  if (isField(e.target) && e.target !== el) return;  // a checkbox inside a clickable row keeps its own click
  e.preventDefault();
  if (el.classList.contains('busy')) return;
  busyWhile(el, ACTIONS[el.dataset.act](el, e));
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    if ($('#modal')) return closeModal();
    if ($('#drawer')) return closeDrawer();
    if (isField(document.activeElement)) document.activeElement.blur();
    return;
  }
  // inbox keys: only on the Comments page, never while typing or with a modal open
  if (S.route !== 'youtube' || S.page !== 'comments' || $('#modal') || isField(document.activeElement) || e.metaKey || e.ctrlKey || e.altKey) return;
  const id = S.cm.sel;
  const c = S.cm.list.find((x) => x.id === id);
  if (e.key === 'j') moveComment(1);
  else if (e.key === 'k') moveComment(-1);
  else if (e.key === 'e' && c) { e.preventDefault(); selectComment(id, true); }
  else if (e.key === 's' && c && ['new', 'draft'].includes(c.status)) run(() => skipComment(id));
  else if (e.key === 'a' && c && ['new', 'draft'].includes(c.status)) {
    const text = (S.cm.edits[id] ?? c.draft ?? '').trim();
    if (!text) return toast('No reply yet: press e and type one', true);
    run(() => postComment(id, text));
  } else return;
  e.preventDefault();
});
document.addEventListener('submit', (e) => {
  const f = e.target.closest('[data-form]');
  if (!f || !FORMS[f.dataset.form]) return;
  e.preventDefault();
  const btn = e.submitter || f.querySelector('button:not([type="button"])');
  if (btn && btn.classList.contains('busy')) return;
  try { busyWhile(btn, FORMS[f.dataset.form](f, new FormData(f))); } catch (err) { toast(err.message, true); }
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
  if (el.dataset.cmDraft) S.cm.edits[el.dataset.cmDraft] = el.value;  // kept when you move around the inbox
  if (el.dataset.vq === 'q') { clearTimeout(S.vqTimer); S.vqTimer = setTimeout(() => { S.vq.q = el.value; S.vq.page = 1; loadVideos(); }, 300); }
  if (el.dataset.words !== undefined) paintSteps();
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
  if (el.dataset.vq === 'sort') { S.vq.sort = el.value; S.vq.page = 1; loadVideos(); }
  if (el.dataset.cmVideo !== undefined) { S.cm.video = el.value; S.cm.sel = null; loadComments(); }
  if (el.dataset.cmCheck) { el.checked ? S.cm.checked.add(el.dataset.cmCheck) : S.cm.checked.delete(el.dataset.cmCheck); paintBulk(); }
  if (el.dataset.actChange === 'd-source') { S.designer.source = S.designer.ctx.sources[Number(el.value)]; S.designer.at = Math.min(S.designer.at, S.designer.source.duration || 1e9); paintFrame(); }
  if (el.dataset.actChange === 'd-cutout') { S.designer.cutout = el.checked; paintPhotos(); paintCut(); paintSteps(); }
  if (el.name === 'layout' && el.form && el.form.dataset.form === 'designer') paintSteps();
  if (el.dataset.photoUpload !== undefined && el.files.length) {
    const files = [...el.files];
    run(async () => {
      for (const f of files) {
        toast(`Uploading ${f.name}…`);
        const p = await upload(`/api/photos/upload?name=${encodeURIComponent(f.name)}`, f);
        S.designer.ctx.photos.unshift(p);
        choosePhoto(p.id);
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
