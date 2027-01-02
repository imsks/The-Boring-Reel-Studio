// Growth Studio v2: two tabs (YouTube, Instagram), one Autopilot switch, a gear for Settings. Plain JS, no build.
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const num = (n) => (n === null || n === undefined || n === '' ? '–' : Number(n).toLocaleString());
const pct = (x) => (x === null || x === undefined ? '–' : `${(x * 100).toFixed(1)}%`);
const when = (t) => (t ? new Date(typeof t === 'number' ? t * 1000 : t).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}) : '');
const clock = (s) => (s === null || s === undefined ? '' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`);
const S = {state: null, open: new Set(), dirty: false, uploads: {}, zoom: new Set(), poll: null};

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

function toast(msg, err = false) {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'toast' + (err ? ' err' : '');
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), err ? 9000 : 3500);
}

async function run(fn, okMsg) {
  try {
    const r = await fn();
    if (okMsg) toast(okMsg);
    S.dirty = false;
    await render();
    return r;
  } catch (e) {
    toast(e.message, true);
    return null;
  }
}

function md(src) {
  const lines = esc(src || '').split('\n');
  let out = '', list = false, code = false;
  for (const raw of lines) {
    if (raw.startsWith('```')) { code = !code; out += code ? '<pre>' : '</pre>'; continue; }
    if (code) { out += raw + '\n'; continue; }
    const l = raw.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
    const li = l.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (li) { if (!list) { out += '<ul>'; list = true; } out += `<li>${li[1]}</li>`; continue; }
    if (list) { out += '</ul>'; list = false; }
    const h = l.match(/^#{1,4}\s+(.*)/);
    out += h ? `<h3>${h[1]}</h3>` : l.trim() ? `<p>${l}</p>` : '';
  }
  return out + (list ? '</ul>' : '') + (code ? '</pre>' : '');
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

function weekSection(o) {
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
    <section class="panel">
      <div class="row spread"><h2>This week</h2>
        <span class="small muted">${yt.channel ? esc(yt.channel.title) + ' · ' : ''}updated ${esc(when(yt.last_sync)) || 'never'}
        <button class="link" data-act="sync" ${o.busy.includes('youtube_sync') ? 'disabled' : ''}>${o.busy.includes('youtube_sync') ? 'updating…' : 'update now'}</button></span></div>
      <div class="stats">${cards}</div>
      <div class="row spread"><h3>3 things to do</h3><button class="link" data-act="weekly" ${o.busy.includes('weekly_review') ? 'disabled' : ''}>new plan</button></div>
      ${actions}${reminders}
    </section>`;
}

function videoEditor(v) {
  const d = v.draft && v.draft.status === 'draft' ? v.draft.result || {} : {};
  const title = d.title ?? v.title ?? '';
  const thumbs = v.thumbnails.map((th) => `<div class="${th.chosen ? 'chosen' : ''}"><img src="${esc(th.url)}" alt="">
    <div class="row small"><span>“${esc(th.text)}”</span><button class="link" data-act="use-thumb" data-vid="${esc(v.id)}" data-id="${th.id}">Approve → use on YouTube</button></div></div>`).join('');
  return `<div class="inner" data-editor="${esc(v.id)}">
    ${v.draft && ['queued', 'running'].includes(v.draft.status) ? '<p class="pill busy">The AI is writing a draft…</p>' : ''}
    ${d.title ? '<p class="pill hot">AI draft loaded below: edit anything, then Approve</p>' : ''}
    <form data-form="video-meta" data-vid="${esc(v.id)}">
      <label>Title</label><input class="wide" name="title" value="${esc(title)}" maxlength="100" data-count="60"><div class="counter">${title.length}/60</div>
      <label>Description ${d.description ? '' : '<span class="small">(loaded when you press Generate)</span>'}</label><textarea name="description" rows="6">${esc(d.description ?? '')}</textarea>
      <label>Tags (comma separated)</label><input class="wide" name="tags" value="${esc((d.tags || []).join(', '))}">
      <div class="row"><button type="button" data-act="gen-meta" data-vid="${esc(v.id)}">Generate with AI</button>
        <button class="primary">Approve → update on YouTube</button>
        <span class="small muted">An empty description or tags field leaves YouTube's as it is.</span></div>
    </form>
    <h3>Thumbnail</h3>
    <div class="row"><label class="inline">Upload an image (1280×720, under 2 MB) <input type="file" accept="image/png,image/jpeg" data-thumb-file="${esc(v.id)}"></label></div>
    ${v.project ? `<form class="row mt" data-form="video-thumb" data-vid="${esc(v.id)}">
        <span class="small muted">or make one from the video:</span>
        <label class="inline">at (s) <input name="at" type="number" min="0" step="0.5" value="5" class="w80"></label>
        <label class="inline">words (≤ 4) <input name="text" required placeholder="Graded *every* answer"></label>
        <label class="inline">stamp <input name="stamp" maxlength="6" class="w60"></label><button>Make</button></form>
      <div class="thumbs mt">${thumbs}</div>` : ''}
  </div>`;
}

function uploadCard(u) {
  const open = S.open.has(`up-${u.target_id}`);
  return `<div class="inner">
    <div class="row spread"><span><b>${esc(u.title)}</b> <span class="pill">${u.platform === 'youtube_short' ? 'Short' : 'Long video'}</span>
      ${u.file_exists ? '' : '<span class="pill busy">file not rendered yet</span>'}</span>
      <button data-act="toggle" data-key="up-${u.target_id}" data-item="${u.item_id}">${open ? 'Close' : 'Get it ready'}</button></div>
    ${open ? `<div data-upload="${u.item_id}" data-target="${u.target_id}"><p class="muted">Loading…</p></div>` : ''}
  </div>`;
}

async function uploadForm(itemId, targetId) {
  const it = await api('GET', `/api/items/${itemId}`);
  const t = it.targets.find((x) => x.id === targetId);
  if (!t) return '<p class="muted">Gone.</p>';
  const p = t.package;
  const long = t.platform === 'youtube_long';
  const yt = S.state.youtube;
  const draft = t.draft && t.draft.status === 'draft' ? `<p class="pill hot">AI draft ready</p> <button data-act="use-draft" data-job="${t.draft.id}">Use the AI draft</button>`
    : t.draft && ['queued', 'running'].includes(t.draft.status) ? '<p class="pill busy">The AI is writing a draft…</p>' : '';
  const thumbs = it.thumbnails.map((th) => `<div class="${th.chosen ? 'chosen' : ''}"><img src="${esc(th.url)}" alt="">
    <div class="row small">“${esc(th.text)}” ${th.chosen ? '<span class="pill good">chosen</span>' : `<button class="link" data-act="choose-thumb" data-id="${th.id}">choose</button>`}</div></div>`).join('');
  const blocked = t.checks.filter((c) => c.level === 'fail');
  const why = !yt.connected ? 'connect YouTube first' : !t.file_url ? 'the video file is not there yet' : blocked.length ? `${blocked.length} thing(s) left above` : '';
  return `
    ${t.file_url ? `<video src="${esc(t.file_url)}" controls preload="metadata" id="player-${t.id}"></video>` : ''}
    <div class="row">${draft}<button data-act="draft-pkg" data-item="${it.id}" data-target="${t.id}">${t.draft ? 'New AI draft' : 'Write it with AI'}</button></div>
    <form data-form="package" data-target="${t.id}">
      <label>Title</label><input class="wide" name="title" value="${esc(p.title)}" maxlength="100" data-count="60"><div class="counter">${(p.title || '').length}/60</div>
      <label>Description (the first 150 characters are what people see)</label><textarea name="description" rows="5">${esc(p.description)}</textarea>
      ${long ? `<label>Chapters (one per line: 0:00 Intro)</label><textarea name="chapters" rows="4">${esc(p.chapters)}</textarea>` : ''}
      <label>Tags</label><input class="wide" name="tags" value="${esc((p.tags || []).join(', '))}">
      <div class="row mt"><button>Save</button></div>
    </form>
    ${long ? `<h3>Thumbnail</h3>
      <form class="row" data-form="item-thumb" data-item="${it.id}">
        <label class="inline">at (s) <input name="at" type="number" min="0" step="0.5" value="5" class="w80"></label>
        <label class="inline">words (≤ 4, *word* = green) <input name="text" required placeholder="Graded *every* answer"></label>
        <label class="inline">stamp <input name="stamp" maxlength="6" class="w60"></label><button>Make</button></form>
      <div class="thumbs mt">${thumbs}</div>` : ''}
    <h3>Before it goes out</h3>
    ${Object.entries(it.checklist_labels).filter(([k]) => long || !['end_screen', 'title_promise'].includes(k)).map(([k, l]) => `<label class="inline"><input type="checkbox" data-check="${k}" data-item="${it.id}" ${(it.checklist || {})[k] ? 'checked' : ''}> ${esc(l)}</label><br>`).join('')}
    <ul class="checks mt">${t.checks.map((c) => `<li><span class="pill ${c.level === 'pass' ? 'good' : c.level === 'fail' ? 'bad' : 'busy'}">${c.level === 'pass' ? 'ok' : c.level === 'fail' ? 'to do' : 'tip'}</span> ${esc(c.label)} <span class="small muted">${esc(c.detail)}</span></li>`).join('')}</ul>
    <form class="row mt" data-form="publish" data-target="${t.id}">
      <select name="privacy"><option value="private">private</option><option value="unlisted">unlisted</option><option value="public">public</option></select>
      <label class="inline">or go public on <input type="datetime-local" name="schedule"></label>
      <button class="primary" ${why ? 'disabled' : ''}>Upload…</button>
      <span class="small muted">${why ? esc(why) : `asks before it uploads · ${num(yt.quota_left)} of ${num(yt.quota_daily)} daily units left (an upload uses ~1,650)`}</span>
    </form>`;
}

function commentsSection(o) {
  const c = o.comments;
  const mode = S.settings && S.settings.comment_replies === 'auto_simple' && S.state.autopilot;
  const waiting = c.waiting.map((x) => `
    <div class="comment"><div class="small muted">${esc(x.author)} on <b>${esc(x.video_title || x.video_id)}</b> · ${esc(when(x.published_at))}${x.note ? ` · ${esc(x.note)}` : ''}</div>
      <q>${esc(x.text)}</q>
      <form data-form="reply" data-id="${esc(x.id)}"><textarea name="text" rows="2" placeholder="${x.status === 'new' ? 'No draft yet: type a reply or press Draft replies' : ''}">${esc(x.draft)}</textarea>
        <div class="row"><button class="primary">Approve &amp; post</button><button type="button" data-act="skip" data-id="${esc(x.id)}">Skip</button></div></form></div>`).join('');
  const auto = c.auto.map((x) => `<div class="row small"><span class="pill good">auto-replied</span> “${esc(x.text)}” → “${esc(x.draft)}” <button class="link" data-act="undo" data-id="${esc(x.id)}">undo</button></div>`).join('');
  const drafting = o.busy.includes('comment_replies');
  return `
    <section class="panel">
      <div class="row spread"><h2>Comments</h2>
        <button data-act="draft-replies" ${drafting || !c.waiting.some((x) => x.status === 'new') ? 'disabled' : ''}>${drafting ? 'Drafting replies…' : 'Draft replies'}</button></div>
      <p class="small muted">${mode ? 'Short thank-you comments get their reply posted by themselves (shown below with undo). Everything else waits for you.' : 'Every reply waits for your Approve.'}</p>
      ${waiting || '<p class="muted">No comments waiting. 🎉</p>'}
      ${auto ? `<details ${S.open.has('auto') ? 'open' : ''} data-key="auto"><summary>Auto-replied (${c.auto.length})</summary>${auto}</details>` : ''}
    </section>`;
}

function ideasSection(o) {
  const ideas = o.ideas.list.map((i, n) => `
    <div class="idea"><div class="row spread"><span class="t">${esc(i.title)}</span>
      <button data-act="make-idea" data-n="${n}">Make this</button></div>
      <p>${esc(i.why || '')}</p>
      ${(i.proof || []).length ? `<div class="small muted">Proof: ${(i.proof || []).map((p) => `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)}</a>${p.views ? ` (${num(p.views)} views${p.outlier ? `, ${p.outlier}× their usual` : ''})` : ''}`).join(' · ')}</div>` : ''}</div>`).join('');
  const mine = o.my_ideas.map((it) => `<div class="row small"><span>• ${esc(it.title)}</span><button class="link" data-act="drop-idea" data-id="${it.id}">remove</button></div>`).join('');
  const busy = o.busy.includes('ideas') || o.busy.includes('ideas_research');
  return `
    <section class="panel">
      <div class="row spread"><h2>Ideas</h2>
        <form class="row" data-form="ideas"><input name="topic" placeholder="topic (optional)" size="28"><button ${busy ? 'disabled' : ''}>${busy ? 'Researching…' : 'Refresh'}</button></form></div>
      ${ideas || `<p class="muted">${busy ? 'Looking at what works…' : 'No ideas yet: press Refresh.'}</p>`}
      ${o.ideas.at ? `<p class="small muted">from ${esc(when(o.ideas.at))}</p>` : ''}
      ${mine ? `<h3>Your list</h3>${mine}` : ''}
    </section>`;
}

async function viewYouTube() {
  const o = await api('GET', '/api/youtube/overview');
  S.overview = o;
  if (!o.youtube.connected) {
    return `<section class="panel row spread"><span>Connect YouTube to publish, see analytics and reply to comments.</span>
      <a href="#/settings/youtube"><button>Set up</button></a></section>${ideasSection(o)}`;
  }
  const videos = o.videos.map((v) => {
    const lp = v.leave;
    return `<div class="video"><img src="${esc(v.thumb)}" alt="" loading="lazy">
      <div><div class="t">${esc(v.title)}</div>
        <div class="small muted">${num(v.views)} views · click rate ${pct(v.ctr)} · ${esc(when(v.published))}${v.privacy && v.privacy !== 'public' ? ` · ${esc(v.privacy)}` : ''}</div>
        ${lp ? `<div class="small">Where people leave: <b>${clock(lp.t)}</b>${lp.line ? ` — “${esc(lp.line)}”` : ''} <span class="muted">(−${(lp.drop * 100).toFixed(0)}%)</span></div>` : ''}</div>
      <button data-act="toggle" data-key="v-${esc(v.id)}">${S.open.has(`v-${v.id}`) ? 'Close' : 'Edit'}</button></div>
      ${S.open.has(`v-${v.id}`) ? videoEditor(v) : ''}`;
  }).join('');
  return `
    ${weekSection(o)}
    <section class="panel">
      <div class="row spread"><h2>Videos</h2></div>
      <h3>Upload</h3>
      ${o.uploads.map(uploadCard).join('') || '<p class="small muted">Nothing waiting to upload. Shorts from finished Instagram reels show up here by themselves.</p>'}
      ${o.files.length ? `<form class="row" data-form="add-upload"><span class="small muted">Add a finished video:</span>
        <select name="file">${o.files.map((f) => `<option>${esc(f)}</option>`).join('')}</select>
        <select name="platform"><option value="youtube_long">Long video</option><option value="youtube_short">Short</option></select><button>Add</button></form>` : ''}
      <h3>On your channel</h3>
      ${videos || '<p class="muted">No videos synced yet.</p>'}
    </section>
    ${commentsSection(o)}
    ${ideasSection(o)}`;
}

// --- Instagram -----------------------------------------------------------------------------------------------------

function reelCard(r) {
  const busy = ['queued', 'working', 'rendering'].includes(r.status);
  const cls = r.status === 'canvas' ? 'hot' : r.status === 'ready' ? 'good' : r.status === 'failed' ? 'bad' : busy ? 'busy' : '';
  const last = (r.rounds || [])[r.rounds.length - 1];
  let body = '';
  if (busy) {
    body = `<p class="muted">${esc(r.step || 'Waiting for its turn')}</p>`;
  } else if (r.status === 'canvas' && last) {
    const zoom = S.zoom.has(r.id);
    body = `
      <div class="canvas">
        <div><div class="sb ${zoom ? 'zoom' : ''}" data-act="zoom" data-id="${r.id}">${last.storyboard_url ? `<img src="${esc(last.storyboard_url)}" alt="storyboard">` : '<p class="muted">no image</p>'}</div>
          <p class="small muted">Click the picture to zoom. Round ${last.n}${last.request ? ` (you asked: “${esc(last.request)}”)` : ''}.</p></div>
        <div>
          <h3>What appears when</h3><pre>${esc(last.timeline)}</pre>
          <h3>Captions</h3><pre>${esc(last.captions)}</pre>
          ${last.note ? `<details><summary>Notes from the editor</summary><div class="md">${md(last.note)}</div></details>` : ''}
        </div>
      </div>
      <div class="row mt"><button class="primary big" data-act="reel-approve" data-id="${r.id}">Approve</button>
        <button data-act="toggle" data-key="change-${r.id}">Change…</button></div>
      ${S.open.has(`change-${r.id}`) ? `<form data-form="reel-change" data-id="${r.id}"><label>What should change?</label>
        <textarea name="request" rows="3" placeholder="e.g. bigger captions, drop the logo card at 0:12, end on the CTA"></textarea>
        <button class="primary">Send</button></form>` : ''}
      ${r.rounds.length > 1 ? `<details><summary>Earlier rounds (${r.rounds.length - 1})</summary>${r.rounds.slice(0, -1).reverse().map((x) => `<p class="small">Round ${x.n}${x.request ? `: “${esc(x.request)}”` : ''} ${x.storyboard_url ? `<a href="${esc(x.storyboard_url)}" target="_blank" rel="noopener">canvas</a>` : ''}</p>`).join('')}</details>` : ''}`;
  } else if (r.status === 'ready' || r.status === 'posted') {
    body = `
      <div class="grid2"><div>${r.output_url ? `<video src="${esc(r.output_url)}" controls preload="metadata"></video>` : '<p class="muted">file missing</p>'}</div>
        <div>${r.output_url ? `<p><a href="${esc(r.output_url)}&download=1"><button class="primary">Download</button></a></p>` : ''}
          ${r.status === 'posted' ? `<p>Posted: <a href="${esc(r.posted_url)}" target="_blank" rel="noopener">${esc(r.posted_url)}</a></p>`
            : `<form data-form="reel-posted" data-id="${r.id}"><label>After you post it from your phone, paste the link:</label>
              <div class="row"><input name="url" placeholder="https://www.instagram.com/reel/…" size="34" required><button>Mark as posted</button></div></form>`}
          ${r.item_id ? '<p class="small muted">The YouTube Short version is drafted under YouTube › Videos › Upload (it waits for you).</p>' : ''}</div></div>`;
  } else if (r.status === 'failed') {
    body = `<p class="bad">${esc(r.error)}</p><button class="primary" data-act="reel-retry" data-id="${r.id}">Try again</button>`;
  }
  const canRemove = !busy;
  return `<div class="reel ${r.status === 'canvas' ? 'focus' : ''}">
    <div class="row spread"><span><b>${esc(r.idea ? r.idea.split('\n')[0].slice(0, 70) : r.raw_name)}</b>
      <span class="small muted">${esc(r.account)} · ${esc(when(r.created_at))}</span></span>
      <span class="row"><span class="pill ${cls}">${esc(r.status_words)}</span>${canRemove && r.status !== 'new' ? `<button class="link" data-act="reel-remove" data-id="${r.id}">remove</button>` : ''}</span></div>
    ${body}
    ${r.log && r.status !== 'new' ? `<details><summary>Details</summary><pre>${esc(r.log)}</pre></details>` : ''}
  </div>`;
}

async function viewInstagram() {
  const o = await api('GET', '/api/instagram');
  const fresh = o.reels.filter((r) => r.status === 'new');
  const rest = o.reels.filter((r) => r.status !== 'new');
  const uploading = Object.entries(S.uploads);
  return `
    <section class="panel">
      <label class="drop" id="drop"><input type="file" accept="video/*" multiple hidden id="files">
        <b>Drop your raw video(s) here</b><span class="muted">or click to choose · each video becomes one reel</span></label>
      ${uploading.map(([k, u]) => `<div class="small mt">${esc(u.name)} · ${u.error ? `<span class="bad">${esc(u.error)}</span>` : `${Math.round(u.p * 100)}%`}<div class="bar"><i></i></div></div>`).join('')}
      ${fresh.length ? `
        <form data-form="reel-details" class="inner mt">
          <p><b>${fresh.length} video(s) ready:</b> ${fresh.map((r) => esc(r.raw_name)).join(', ')}
            <button type="button" class="link" data-act="discard-new">remove</button></p>
          <label>Reference reel link (optional)</label><input class="wide" name="reference" placeholder="https://www.instagram.com/reel/…">
          <label>Idea / instructions (optional)</label><textarea name="idea" rows="2" placeholder="e.g. hook on the salary number, keep it under 45 s"></textarea>
          <label>Account</label><select name="account">${o.accounts.map((a) => `<option>${esc(a)}</option>`).join('')}</select>
          <div><button class="primary big">Start</button></div>
          ${S.state.autopilot ? '<p class="small muted">Autopilot starts them by itself in 15 minutes if you don\'t.</p>' : ''}
        </form>` : ''}
    </section>
    ${rest.map(reelCard).join('') || '<p class="muted">Your reels will show up here.</p>'}`;
}

function uploadFiles(files) {
  for (const f of files) {
    const key = `${f.name}-${f.size}-${Date.now()}`;
    S.uploads[key] = {name: f.name, p: 0};
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `/api/instagram/upload?name=${encodeURIComponent(f.name)}`);
    xhr.setRequestHeader('X-Reel', '1');
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) { S.uploads[key].p = e.loaded / e.total; paintUploads(); } };
    xhr.onload = () => {
      if (xhr.status === 200) delete S.uploads[key];
      else S.uploads[key].error = (JSON.parse(xhr.responseText || '{}').error) || `upload failed (${xhr.status})`;
      render();
    };
    xhr.onerror = () => { S.uploads[key].error = 'upload failed'; render(); };
    xhr.send(f);
  }
  render();
}

function paintUploads() {
  const bars = $$('.bar > i');
  Object.values(S.uploads).forEach((u, i) => { if (bars[i]) bars[i].style.width = `${u.p * 100}%`; });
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
      <details class="mt" ${S.open.has('advanced') ? 'open' : ''} data-key="advanced"><summary>Advanced: the AI agent</summary>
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

// --- router + polling ------------------------------------------------------------------------------------------------

function paintTop() {
  const a = $('#autopilot');
  a.classList.toggle('on', !!S.state.autopilot);
  a.querySelector('b').textContent = S.state.autopilot ? 'ON' : 'OFF';
  a.title = S.state.autopilot ? 'Autopilot is ON: syncs, drafts replies and ideas, prepares canvases. Never posts, uploads or renders without you (except short thank-you replies, if allowed in Settings).' : 'Autopilot is OFF: nothing runs in the background; buttons still work.';
}

async function render() {
  const [route, arg] = (location.hash.replace(/^#\/?/, '') || 'youtube').split('/');
  $$('nav a').forEach((a) => a.classList.toggle('on', a.dataset.nav === route));
  $('.gear').classList.toggle('on', route === 'settings');
  const views = {youtube: viewYouTube, instagram: viewInstagram, settings: () => viewSettings(arg)};
  try {
    S.state = await api('GET', '/api/state');
    if (!S.settings) S.settings = await api('GET', '/api/settings');
    paintTop();
    document.body.classList.toggle('welcome', !S.state.has_profile);
    const html = await (S.state.has_profile ? views[route] || viewYouTube : viewWelcome)();
    const y = window.scrollY;
    $('#main').innerHTML = html;
    window.scrollTo(0, y);
    paintUploads();
    for (const el of $$('[data-upload]')) {
      el.innerHTML = await uploadForm(Number(el.dataset.upload), Number(el.dataset.target));
    }
  } catch (e) {
    $('#main').innerHTML = `<section class="panel"><p class="bad">${esc(e.message)}</p></section>`;
  }
  schedulePoll(route);
}

function schedulePoll(route) {
  clearTimeout(S.poll);
  let busy = false;
  if (route === 'instagram') busy = $$('.pill.busy').length > 0 || Object.keys(S.uploads).length > 0;
  if (route === 'youtube' && S.overview) busy = S.overview.busy.length > 0 || $$('.pill.busy').length > 0;
  S.poll = setTimeout(() => {
    const typing = document.activeElement && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName);
    if (S.dirty || typing) return schedulePoll(route);
    render();
  }, busy ? 4000 : 30000);
}

// --- actions -------------------------------------------------------------------------------------------------------

const ACTIONS = {
  autopilot: () => run(() => api('PUT', '/api/autopilot', {on: !S.state.autopilot}).then((r) => toast(`Autopilot ${r.autopilot ? 'ON' : 'OFF'}`))),
  toggle: (el) => { const k = el.dataset.key; S.open.has(k) ? S.open.delete(k) : S.open.add(k); render(); },
  sync: () => run(() => api('POST', '/api/youtube/sync'), 'Updating from YouTube…'),
  weekly: () => run(() => api('POST', '/api/weekly/run'), 'Making a new plan…'),
  'task-done': (el) => run(() => api('POST', `/api/tasks/${el.dataset.id}/done`, {done: true})),
  'yt-connect': () => api('POST', '/api/youtube/connect').then((r) => { location.href = r.url; }).catch((e) => toast(e.message, true)),
  'yt-disconnect': () => confirm('Disconnect YouTube?') && run(() => api('POST', '/api/youtube/disconnect')),
  'gen-meta': (el) => run(() => api('POST', `/api/videos/${el.dataset.vid}/generate`), 'The AI is writing a draft…'),
  'use-thumb': (el) => confirm('Use this thumbnail on YouTube now?') && run(() => api('POST', `/api/videos/${el.dataset.vid}/use-thumbnail`, {id: Number(el.dataset.id)}), 'Thumbnail updated on YouTube'),
  'draft-replies': () => run(() => api('POST', '/api/comments/draft', {}), 'Drafting replies…'),
  skip: (el) => run(() => api('POST', `/api/comments/${el.dataset.id}/skip`)),
  undo: (el) => confirm('Delete this reply from YouTube?') && run(() => api('POST', `/api/comments/${el.dataset.id}/undo`), 'Reply deleted'),
  'make-idea': (el) => run(() => api('POST', '/api/ideas/make', S.overview.ideas.list[Number(el.dataset.n)]), 'Added to your list'),
  'drop-idea': (el) => run(() => api('DELETE', `/api/items/${el.dataset.id}`)),
  'draft-pkg': (el) => run(() => api('POST', `/api/items/${el.dataset.item}/draft`, {target_id: Number(el.dataset.target)}), 'The AI is writing…'),
  'use-draft': (el) => run(() => api('POST', `/api/jobs/${el.dataset.job}/approve`, {}), 'Draft applied: check it, then Save'),
  'choose-thumb': (el) => run(() => api('POST', `/api/thumbnails/${el.dataset.id}/choose`)),
  zoom: (el) => { const id = Number(el.dataset.id); S.zoom.has(id) ? S.zoom.delete(id) : S.zoom.add(id); el.classList.toggle('zoom'); },
  'reel-approve': (el) => confirm('Make the final video from this canvas?') && run(() => api('POST', `/api/reels/${el.dataset.id}/approve`), 'Making the final video…'),
  'reel-retry': (el) => run(() => api('POST', `/api/reels/${el.dataset.id}/retry`)),
  'reel-remove': (el) => confirm('Remove from the list? (the files stay in work/)') && run(() => api('DELETE', `/api/reels/${el.dataset.id}`)),
  'discard-new': () => confirm('Remove these videos from the list? (the files stay in work/)') && run(async () => {
    const o = await api('GET', '/api/instagram');
    for (const r of o.reels.filter((x) => x.status === 'new')) await api('DELETE', `/api/reels/${r.id}`);
  }),
  preset: (el) => { $(`[name="${el.dataset.field}"]`).value = PRESETS[el.dataset.field][el.dataset.preset].map(shq).join(' '); S.dirty = true; },
};

const profileBody = (d) => Object.fromEntries(['name', 'handle', 'spoken', 'language_code', 'captions_in', 'accent', 'look', 'cta', 'jargon'].filter((k) => d.has(k)).map((k) => [k, d.get(k)]));

const FORMS = {
  'yt-client': (f, d) => run(() => api('POST', '/api/youtube/client', {json: d.get('json')}), 'Key saved: now press Connect YouTube'),
  'video-meta': (f, d) => confirm('Update this video on YouTube?') && run(() => api('PUT', `/api/videos/${f.dataset.vid}`, {
    approve: true, title: d.get('title'), description: d.get('description') || null, tags: d.get('tags') ? d.get('tags') : null}), 'Updated on YouTube'),
  'video-thumb': (f, d) => run(() => api('POST', `/api/videos/${f.dataset.vid}/make-thumbnail`, {at: Number(d.get('at')), text: d.get('text'), stamp: d.get('stamp')}), 'Making the thumbnail (~15 s)…'),
  'item-thumb': (f, d) => run(() => api('POST', `/api/items/${f.dataset.item}/thumbnails`, {at: Number(d.get('at')), text: d.get('text'), stamp: d.get('stamp')}), 'Making the thumbnail (~15 s)…'),
  package: (f, d) => run(() => api('PUT', `/api/targets/${f.dataset.target}/package`, Object.fromEntries([...d.entries()])), 'Saved'),
  publish: (f, d) => {
    const s = d.get('schedule');
    if (!confirm(`Upload to YouTube ${s ? `and make it public on ${new Date(s).toLocaleString()}` : `as ${d.get('privacy')}`}?`)) return;
    run(() => api('POST', `/api/targets/${f.dataset.target}/publish`, {confirm: true, privacy: d.get('privacy'), schedule: s || null}), 'Uploading… (watch this page)');
  },
  'add-upload': (f, d) => run(async () => { const it = await api('POST', '/api/uploads', {file: d.get('file'), platform: d.get('platform')}); S.open.add(`up-${it.targets[0].id}`); }),
  reply: (f, d) => run(() => api('POST', `/api/comments/${f.dataset.id}/post`, {text: d.get('text')}), 'Reply posted'),
  ideas: (f, d) => run(() => api('POST', '/api/ideas/refresh', {topic: d.get('topic')}), 'Researching ideas…'),
  'reel-details': (f, d) => run(async () => {
    const o = await api('GET', '/api/instagram');
    for (const r of o.reels.filter((x) => x.status === 'new')) {
      await api('POST', `/api/reels/${r.id}/start`, {reference: d.get('reference'), idea: d.get('idea'), account: d.get('account')});
    }
  }, 'Started: the canvas shows up here when it is ready'),
  'reel-change': (f, d) => run(async () => { await api('POST', `/api/reels/${f.dataset.id}/change`, {request: d.get('request')}); S.open.delete(`change-${f.dataset.id}`); }, 'Working on your changes…'),
  'reel-posted': (f, d) => run(() => api('POST', `/api/reels/${f.dataset.id}/posted`, {url: d.get('url')}), 'Marked as posted'),
  welcome: (f, d) => run(() => api('POST', '/api/profile', profileBody(d)), 'Saved. Welcome!'),
  profile: (f, d) => run(() => api('PUT', '/api/profile', profileBody(d)), 'Saved'),
  advanced: (f, d) => run(() => api('PUT', '/api/settings', {agent_command: d.get('agent_command'), edit_agent_command: d.get('edit_agent_command'), agent_timeout: Number(d.get('agent_timeout'))}), 'Saved'),
  'yt-settings': (f, d) => run(() => api('PUT', '/api/settings', {
    comment_replies: d.get('comment_replies'), idea_topics: d.get('idea_topics').split('\n').map((x) => x.trim()).filter(Boolean),
    youtube: {...S.settings.youtube, privacy: d.get('privacy'), playlist: d.get('playlist'), language: d.get('language'), category: d.get('category')}}), 'Saved'),
  'ig-settings': (f, d) => run(async () => {
    await api('PUT', '/api/settings', {instagram_accounts: d.get('instagram_accounts').split('\n').map((x) => x.trim()).filter(Boolean)});
    await api('PUT', '/api/profile', {look: d.get('look')});
  }, 'Saved'),
};

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (el && ACTIONS[el.dataset.act]) { e.preventDefault(); ACTIONS[el.dataset.act](el, e); }
});
document.addEventListener('submit', (e) => {
  const f = e.target.closest('[data-form]');
  if (!f || !FORMS[f.dataset.form]) return;
  e.preventDefault();
  try { FORMS[f.dataset.form](f, new FormData(f)); } catch (err) { toast(err.message, true); }
});
document.addEventListener('input', (e) => {
  S.dirty = true;
  const el = e.target;
  if (el.dataset && el.dataset.count && el.nextElementSibling) {
    el.nextElementSibling.textContent = `${el.value.length}/${el.dataset.count}`;
    el.nextElementSibling.classList.toggle('over', el.value.length > Number(el.dataset.count));
  }
});
document.addEventListener('change', (e) => {
  const el = e.target;
  if (el.name === 'spoken') { const o = el.form.querySelector('[data-other]'); if (o) o.hidden = el.value !== 'other'; }
  if (el.dataset.check) run(() => api('POST', `/api/items/${el.dataset.item}/checklist`, {key: el.dataset.check, value: el.checked}));
  if (el.id === 'files' && el.files.length) uploadFiles([...el.files]);
  if (el.dataset.thumbFile && el.files.length) {
    const f = el.files[0];
    if (!confirm(`Use ${f.name} as the thumbnail on YouTube now?`)) return;
    run(async () => {
      const r = await fetch(`/api/videos/${el.dataset.thumbFile}/thumbnail`, {method: 'POST', headers: {'X-Reel': '1', 'Content-Type': f.type}, body: f});
      const data = await r.json();
      if (!r.ok) throw new Error(data.error);
      if (data.warning) toast(data.warning);
    }, 'Thumbnail updated on YouTube');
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
window.addEventListener('hashchange', () => { S.dirty = false; render(); });
render();
