// Growth Studio - the dashboard UI. No build step: plain JS, hash routes, one delegated event handler.
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fmtN = (n) => (n === null || n === undefined || n === '' ? '–' : Number(n).toLocaleString());
const fmtDate = (t) => (t ? new Date(typeof t === 'number' ? t * 1000 : t).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}) : '–');
const PLAT = {youtube_long: 'YT', youtube_short: 'Short', instagram_reel: 'IG'};
const S = {state: null, settings: null, watching: new Set()};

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
  toast.timer = setTimeout(() => (t.hidden = true), err ? 9000 : 4000);
}

async function run(fn) {
  try {
    return await fn();
  } catch (e) {
    toast(e.message, true);
    return null;
  }
}

// a background job: poll until it ends, then refresh the page
function watch(job, label) {
  if (!job) return;
  S.watching.add(job);
  toast(`${label || 'Job'} #${job} started`);
  const tick = async () => {
    const j = await api('GET', `/api/jobs/${job}`).catch(() => null);
    if (j && ['queued', 'running'].includes(j.status)) return setTimeout(tick, 2000);
    S.watching.delete(job);
    if (j) toast(`${label || j.kind} #${job}: ${j.status}` + (j.status === 'failed' ? `\n${(j.log || '').trim().split('\n').slice(-3).join('\n')}` : ''), j.status === 'failed');
    render();
  };
  setTimeout(tick, 1500);
}

// --- tiny markdown (escaped first) ---
function md(src) {
  const lines = esc(src || '').split('\n');
  let out = '', inCode = false, inList = false;
  for (const raw of lines) {
    if (raw.startsWith('```')) {
      if (inList) { out += '</ul>'; inList = false; }
      out += inCode ? '</pre>' : '<pre>';
      inCode = !inCode;
      continue;
    }
    if (inCode) { out += raw + '\n'; continue; }
    let l = raw.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/(https?:\/\/[^\s)&]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    const h = l.match(/^(#{1,3})\s+(.*)/);
    const li = l.match(/^\s*[-*]\s+(.*)/) || l.match(/^\s*\d+\.\s+(.*)/);
    if (li) { if (!inList) { out += '<ul>'; inList = true; } out += `<li>${li[1]}</li>`; continue; }
    if (inList) { out += '</ul>'; inList = false; }
    if (h) out += `<h${h[1].length + 1}>${h[2]}</h${h[1].length + 1}>`;
    else if (l.trim().startsWith('|')) out += `<div class="small"><code>${l}</code></div>`;
    else out += l.trim() ? `<p>${l}</p>` : '';
  }
  return out + (inList ? '</ul>' : '') + (inCode ? '</pre>' : '');
}

const pill = (s) => `<span class="pill ${esc(s)}">${esc(s)}</span>`;
const minStatus = (it) => {
  const idx = it.targets.map((t) => S.state.statuses.indexOf(t.status));
  return S.state.statuses[idx.length ? Math.min(...idx) : 0];
};

// --- views --------------------------------------------------------------------------------------------------------

async function viewBoard() {
  const items = await api('GET', '/api/items');
  const accounts = S.settings.instagram_accounts || [];
  const cols = S.state.statuses.map((st) => {
    const cards = items.filter((it) => minStatus(it) === st).map((it) => `
      <div class="card" draggable="true" data-item="${it.id}" data-col="${esc(st)}">
        <a class="title" href="#/item/${it.id}">${esc(it.title)}</a>
        ${it.pillar ? `<div class="small muted">${esc(it.pillar)}</div>` : ''}
        ${it.targets.map((t) => `
          <div class="chip"><span class="plat" title="${esc(S.state.platforms[t.platform])} ${esc(t.account)}">${PLAT[t.platform]}</span>
            <span class="st">${esc(t.status)}</span>
            <button class="mini" data-act="move" data-target="${t.id}" data-to="${esc(S.state.statuses[S.state.statuses.indexOf(t.status) - 1] || '')}" title="back">◀</button>
            <button class="mini" data-act="move" data-target="${t.id}" data-to="${esc(S.state.statuses[S.state.statuses.indexOf(t.status) + 1] || '')}" title="next">▶</button>
          </div>`).join('')}
      </div>`).join('');
    return `<div class="col" data-drop="${esc(st)}"><h3>${esc(st)} <span>${items.filter((it) => minStatus(it) === st).length}</span></h3>${cards}</div>`;
  }).join('');
  return `
    <div class="row">
      <h1>Pipeline</h1>
      <form class="row" data-form="new-item">
        <input name="title" placeholder="New idea / video title" required size="34">
        <label class="inline"><input type="checkbox" name="youtube_long" checked> YouTube</label>
        <label class="inline"><input type="checkbox" name="youtube_short"> Short</label>
        <label class="inline"><input type="checkbox" name="instagram_reel"> Instagram</label>
        <select name="account">${accounts.map((a) => `<option>${esc(a)}</option>`).join('')}</select>
        <button class="primary">Add</button>
      </form>
      <button data-act="import" title="work/*/plan.json + output/*.mp4 -> items">Import projects</button>
    </div>
    <p class="muted small">Drag a card to move every platform at that stage, or use ◀ ▶ per platform. Scheduled/Published are set by publishing or "mark as published".</p>
    <div class="board">${cols}</div>`;
}

function packageEditor(t) {
  const p = t.package || {};
  const titles = p.titles || [];
  const desc = p.description || '';
  return `
    <form data-form="package" data-target="${t.id}">
      <label>Title candidates (pick one)</label>
      <ul class="titles">${titles.map((x, i) => `
        <li><input type="radio" name="pick" value="${i}" ${x.text === p.title ? 'checked' : ''}>
          <span>${esc(x.text)}</span>${x.score ? ` <span class="pill">${esc(x.score)}</span>` : ''}
          <span class="small muted">${esc(x.why || '')} · ${x.text.length} chars</span></li>`).join('') || '<li class="muted small">none yet - generate with the agent or type one</li>'}
      </ul>
      <label>Title</label>
      <input class="wide" name="title" value="${esc(p.title || '')}" maxlength="100" data-count="60">
      <div class="counter">${(p.title || '').length}/60</div>
      <label>Description <span class="hook-marker">(the first 150 chars are the hook)</span></label>
      <textarea name="description" rows="6" data-count="5000">${esc(desc)}</textarea>
      <div class="counter">hook: “${esc(desc.slice(0, 150))}”</div>
      <label>Chapters (one per line: 0:00 Intro)</label>
      <textarea name="chapters" rows="4">${esc(p.chapters || '')}</textarea>
      <label>Tags (comma separated)</label>
      <input class="wide" name="tags" value="${esc((p.tags || []).join(', '))}">
      <label>Pinned comment</label>
      <textarea name="pinned_comment" rows="2">${esc(p.pinned_comment || '')}</textarea>
      <div class="row"><button class="primary">Save package</button>
        <button type="button" data-act="agent-package" data-target="${t.id}">Generate with agent → draft</button></div>
    </form>`;
}

function checksList(t) {
  return `<ul class="checks">${t.checks.map((c) => `<li>${pill(c.level)} ${esc(c.label)} <span class="small muted">${esc(c.detail)}</span></li>`).join('')}</ul>`;
}

function publishBox(t, it) {
  const yt = S.state.youtube;
  if (t.platform.startsWith('youtube')) {
    if (t.external_id) {
      return `<p>Uploaded: <a href="https://youtu.be/${esc(t.external_id)}" target="_blank" rel="noopener">youtu.be/${esc(t.external_id)}</a>
        ${t.scheduled_at ? ` · public at ${esc(fmtDate(t.scheduled_at))}` : ''}</p>
        <p class="small">Not in the API: <a href="https://studio.youtube.com/video/${esc(t.external_id)}/editor" target="_blank" rel="noopener">end screen</a> ·
        <a href="https://studio.youtube.com/video/${esc(t.external_id)}/edit" target="_blank" rel="noopener">Test &amp; Compare thumbnails</a></p>`;
    }
    const why = !yt.connected ? 'connect YouTube in Settings' : t.blocked ? `${t.blocked} required check(s) failing` : !t.file_exists ? 'no video file' : '';
    return `
      <form data-form="publish" data-target="${t.id}" class="row">
        <select name="privacy"><option value="private">private</option><option value="unlisted">unlisted</option><option value="public">public</option></select>
        <label class="inline">or schedule <input type="datetime-local" name="schedule"></label>
        <button class="primary" ${why ? 'disabled' : ''}>Upload to YouTube…</button>
      </form>
      <p class="small muted">${why ? `Disabled: ${esc(why)}.` : 'Asks for confirmation.'} Costs ~${1600 + 50} quota units (${fmtN(yt.quota_left)} left today).</p>`;
  }
  if (t.status === 'Published' || t.status === 'Reviewed') {
    return `<p>Published ${esc(fmtDate(t.published_at))}: <a href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.url)}</a></p>`;
  }
  const accounts = S.settings.instagram_accounts || [];
  return `
    <form data-form="ig-published" data-target="${t.id}" class="row">
      <input name="url" placeholder="https://www.instagram.com/reel/…" size="34" required>
      <input type="date" name="date" value="${new Date().toISOString().slice(0, 10)}">
      <select name="account">${accounts.map((a) => `<option ${a === t.account ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select>
      <button class="primary">Mark as published</button>
    </form>`;
}

function metricsForm(t) {
  const m = (t.metrics && t.metrics.data) || {};
  const keys = ['views', 'likes', 'comments', 'saves', 'shares', 'follows'];
  return `
    <form data-form="metrics" data-target="${t.id}" class="row">
      ${keys.map((k) => `<label class="inline">${k} <input name="${k}" type="number" min="0" size="6" value="${esc(m[k] ?? '')}"></label>`).join('')}
      <button>Save numbers</button>
      <span class="small muted">${t.metrics ? `last: ${esc(fmtDate(t.metrics.captured_at))} (${esc(t.metrics.source)})` : ''}</span>
    </form>`;
}

function jobsList(jobs) {
  if (!jobs.length) return '<p class="muted small">No jobs yet.</p>';
  return jobs.map((j) => `
    <div class="panel inner">
      <div class="row">${pill(j.status)} <b>${esc(j.kind)}</b> #${j.id} <span class="small muted">${esc(fmtDate(j.created_at))}${j.topic ? ` · ${esc(j.topic)}` : ''}</span></div>
      ${j.status === 'draft' ? `
        <label>Draft (edit before approving if you like)</label>
        <textarea id="draft-${j.id}" rows="10">${esc(j.draft)}</textarea>
        <div class="row"><button class="primary" data-act="approve" data-job="${j.id}">Approve &amp; apply</button>
          <button class="danger" data-act="reject" data-job="${j.id}">Reject</button></div>` : ''}
      ${j.status === 'applied' && j.draft ? `<details><summary>Applied draft</summary><div class="md">${md(j.draft)}</div></details>` : ''}
      ${j.log ? `<details ${['running', 'queued'].includes(j.status) ? 'open' : ''}><summary>Log</summary><pre class="log">${esc(j.log)}</pre></details>` : ''}
    </div>`).join('');
}

async function viewItem(id) {
  const it = await api('GET', `/api/items/${id}`);
  const preview = it.targets.find((t) => t.file_url)?.file_url || it.files.find((f) => f.url && /\.(mp4|mov|webm|m4v)$/i.test(f.path))?.url;
  const cfg = S.settings.thumbnail || {};
  const platforms = Object.keys(S.state.platforms).map((p) => `<option value="${p}">${esc(S.state.platforms[p])}</option>`).join('');
  const targets = it.targets.map((t) => `
    <div class="panel">
      <div class="row"><h2>${esc(S.state.platforms[t.platform])}${t.account ? ` · ${esc(t.account)}` : ''}</h2>
        <select data-act-change="status" data-target="${t.id}">${S.state.statuses.map((s) => `<option ${s === t.status ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
        <button class="mini danger" data-act="del-target" data-target="${t.id}">remove</button></div>
      <form class="row" data-form="target" data-target="${t.id}">
        <label class="inline">video file <input name="file" value="${esc(t.file)}" size="40" placeholder="output/name.mp4"></label>
        ${t.file ? (t.file_exists ? '<span class="pill pass">exists</span>' : '<span class="pill warn">not rendered yet</span>') : ''}
        <button class="mini">Save</button>
      </form>
      <div class="grid2">
        <div>${t.platform === 'instagram_reel' ? '<p class="muted small">Instagram: the caption lives in the app; use the checklist + mark as published.</p>' : packageEditor(t)}</div>
        <div>
          <h3>Pre-publish checks</h3>${checksList(t)}
          <h3>Publish</h3>${publishBox(t, it)}
          ${t.status === 'Published' || t.status === 'Reviewed' ? `<h3>Numbers</h3>${metricsForm(t)}` : ''}
        </div>
      </div>
    </div>`).join('');
  const thumbs = it.thumbnails.map((th) => `
    <div class="thumb ${th.chosen ? 'chosen' : ''}">
      ${th.exists ? `<img src="${esc(th.url)}" alt="">` : '<div class="muted small">file missing</div>'}
      <div class="meta"><span>“${esc(th.text)}” ${th.stamp ? pill(th.stamp) : ''}<br><span class="muted">${th.width}×${th.height} · ${(th.bytes / 1e6).toFixed(2)} MB · @${th.at}s</span></span>
        ${th.chosen ? pill('chosen') : `<button class="mini" data-act="choose" data-thumb="${th.id}">Choose</button>`}</div>
    </div>`).join('');
  return `
    <p><a href="#/board">← Pipeline</a></p>
    <form data-form="item" data-item="${it.id}" class="panel">
      <div class="row"><input name="title" value="${esc(it.title)}" size="50" required>
        <button class="primary">Save</button><button type="button" class="danger" data-act="del-item" data-item="${it.id}">Delete item</button></div>
      <div class="grid3">
        <div><label>Idea</label><textarea name="idea" rows="2">${esc(it.idea)}</textarea></div>
        <div><label>Pillar</label><input class="wide" name="pillar" value="${esc(it.pillar)}">
          <label>Project folder</label><input class="wide" name="project" value="${esc(it.project)}" placeholder="work/my_video"></div>
        <div><label>Source video</label><input class="wide" name="source" value="${esc(it.source)}">
          <label>Blueprint (.md in the studio)</label><input class="wide" name="blueprint" value="${esc(it.blueprint)}"></div>
      </div>
    </form>
    <div class="grid2">
      <div class="panel"><h2>Preview</h2>
        ${preview ? `<video id="player" src="${esc(preview)}" controls preload="metadata"></video>` : '<p class="muted">No rendered video yet.</p>'}
        ${it.storyboard_url ? `<p><a href="${esc(it.storyboard_url)}" target="_blank" rel="noopener">Storyboard</a></p>` : ''}
        <ul class="small">${it.files.map((f) => `<li>${esc(f.path)} ${f.exists ? pill('pass') : '<span class="pill warn">missing</span>'}</li>`).join('')}</ul>
      </div>
      <div class="panel"><h2>Checklist</h2>
        ${Object.entries(it.checklist_labels).map(([k, label]) => `<label class="inline"><input type="checkbox" data-act-change="check" data-item="${it.id}" data-key="${k}" ${(it.checklist || {})[k] ? 'checked' : ''}> ${esc(label)}</label><br>`).join('')}
        <h2>Tasks</h2>
        ${it.tasks.length ? it.tasks.map((t) => `<div class="row small"><button class="mini" data-act="task-done" data-task="${t.id}">done</button> ${esc(t.title)} <span class="muted">${esc(fmtDate(t.due_at))}</span></div>`).join('') : '<p class="muted small">Nothing due.</p>'}
      </div>
    </div>
    ${targets}
    <form class="panel row" data-form="add-target" data-item="${it.id}">
      <b>Add a platform</b><select name="platform">${platforms}</select>
      <select name="account"><option value="">(account)</option>${(S.settings.instagram_accounts || []).map((a) => `<option>${esc(a)}</option>`).join('')}</select>
      <button>Add</button>
    </form>
    <div class="panel"><h2>Thumbnails</h2>
      <form class="row" data-form="thumbnail" data-item="${it.id}">
        <label class="inline">at (s) <input name="at" type="number" step="0.1" min="0" value="${esc(cfg.at ?? 5)}" size="6"></label>
        <button type="button" class="mini" data-act="use-time">use player time</button>
        <label class="inline">text (≤ 4 words, *word* = lime) <input name="text" required size="28" placeholder="Graded *every* answer"></label>
        <label class="inline">stamp <input name="stamp" value="${esc(cfg.stamp || '')}" size="5" maxlength="6"></label>
        <select name="side"><option value="left" ${cfg.side !== 'right' ? 'selected' : ''}>text left</option><option value="right" ${cfg.side === 'right' ? 'selected' : ''}>text right</option></select>
        <button class="primary">Render variant</button>
      </form>
      <p class="small muted">1280×720, under 2 MB, face + ≤ 4 words + one number/stamp. Pick one; it is uploaded with the long-form.</p>
      <div class="thumbs">${thumbs || '<p class="muted small">No variants yet.</p>'}</div>
    </div>
    <div class="grid2">
      <div class="panel"><h2>Research notes</h2>
        <form data-form="research-notes" data-item="${it.id}"><textarea name="research" rows="10">${esc(it.research)}</textarea>
          <div class="row"><button>Save notes</button><button type="button" data-act="agent-research" data-item="${it.id}">Research this with the agent</button></div></form>
      </div>
      <div class="panel"><h2>Blueprint</h2>${it.blueprint_text ? `<div class="md scroll">${md(it.blueprint_text)}</div>` : '<p class="muted small">No blueprint file.</p>'}</div>
    </div>
    <div class="panel"><h2>Agent jobs</h2>${jobsList(it.jobs)}</div>`;
}

async function viewResearch() {
  const [agentJobs, ytJobs, items] = await Promise.all([
    api('GET', '/api/jobs?kind=research'), api('GET', '/api/jobs?kind=youtube_research'), api('GET', '/api/items')]);
  const yt = S.state.youtube;
  const outliers = ytJobs.filter((j) => j.status === 'done' && j.result && j.result.outliers).map((j) => `
    <div class="panel inner"><h3>${esc(j.result.topic)} <span class="small muted">${esc(fmtDate(j.created_at))}</span></h3>
      <table><tr><th>Video</th><th>Channel</th><th class="num">Views</th><th class="num">Channel median</th><th class="num">Outlier</th></tr>
      ${j.result.outliers.map((o) => `<tr><td><a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.title)}</a></td><td>${esc(o.channel)}</td>
        <td class="num">${fmtN(o.views)}</td><td class="num">${fmtN(Math.round(o.median))}</td><td class="num ${o.outlier >= 3 ? 'good' : ''}">${o.outlier ? o.outlier + '×' : '–'}</td></tr>`).join('')}</table></div>`).join('');
  const ideas = (j) => ((j.result && j.result.ideas) || []).map((idea) => `
    <div class="row small"><button class="mini" data-act="idea" data-title="${esc(idea.title || idea)}">Turn into idea</button> ${esc(idea.title || idea)} <span class="muted">${esc(idea.why || '')}</span></div>`).join('');
  const reports = await Promise.all(agentJobs.slice(0, 10).map((j) => api('GET', `/api/jobs/${j.id}`)));
  return `
    <h1>Research</h1>
    <form class="panel row" data-form="research">
      <input name="topic" placeholder="Topic, e.g. product manager interview questions" size="50" required>
      <select name="item_id"><option value="">(no item)</option>${items.map((it) => `<option value="${it.id}">${esc(it.title)}</option>`).join('')}</select>
      <label class="inline"><input type="checkbox" name="youtube" ${yt.connected ? 'checked' : 'disabled'}> YouTube outliers (~${100 + 60} units)</label>
      <button class="primary">Research</button>
    </form>
    <p class="muted small">The agent follows skills/viral-research/SKILL.md; with YouTube connected the dashboard first finds outliers (views ÷ channel median of its last 15 uploads).</p>
    ${outliers}
    ${reports.map((j) => `<div class="panel"><div class="row">${pill(j.status)} <b>${esc(j.topic || 'research')}</b> <span class="small muted">#${j.id} · ${esc(fmtDate(j.created_at))}</span></div>
      ${j.status === 'draft' || j.status === 'applied' ? `<div class="md">${md(j.draft)}</div>${ideas(j)}` : ''}
      ${jobsList([j].filter((x) => x.status !== 'applied'))}</div>`).join('') || '<p class="muted">No research yet.</p>'}`;
}

function retentionChart(v) {
  const c = v.retention || [];
  if (!c.length) return '<p class="muted small">No retention curve yet (synced for the latest 10 videos).</p>';
  const W = 600, H = 200, maxY = Math.max(1, ...c.map((p) => p[1]));
  const x = (r) => 30 + r * (W - 40), y = (w) => H - 20 - (w / maxY) * (H - 30);
  const pts = c.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ');
  const drops = (v.drops || []).map((d) => {
    const p = c.find((q) => q[0] === d.ratio) || [d.ratio, 0];
    return `<circle class="drop" cx="${x(d.ratio)}" cy="${y(p[1])}" r="4"></circle>`;
  }).join('');
  const grid = [0.25, 0.5, 0.75, 1].map((g) => `<line class="grid" x1="30" x2="${W - 10}" y1="${y(g * maxY)}" y2="${y(g * maxY)}"></line><text x="2" y="${y(g * maxY) + 3}">${Math.round(g * maxY * 100)}%</text>`).join('');
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${grid}<polyline class="curve" points="${pts}"></polyline>${drops}</svg>
    <ul class="small">${(v.drops || []).map((d) => `<li><b>${d.t !== null ? `${Math.floor(d.t / 60)}:${String(Math.round(d.t % 60)).padStart(2, '0')}` : ''}</b> −${(d.drop * 100).toFixed(1)}% ${d.line ? `· “${esc(d.line)}”` : '<span class="muted">(no words.json for this video)</span>'}</li>`).join('')}</ul>`;
}

async function viewAnalytics() {
  const a = await api('GET', '/api/analytics');
  const yt = a.youtube;
  const ch = yt.channel;
  const rows = a.videos.map((v) => {
    const an = v.analytics || {};
    return `<tr class="click" data-act="toggle" data-row="ret-${esc(v.id)}">
      <td>${esc(v.title)} ${v.item_id ? `<a href="#/item/${v.item_id}">item</a>` : ''}</td><td>${esc(fmtDate(v.published))}</td>
      <td class="num">${fmtN(v.views)}</td><td class="num">${an.estimatedMinutesWatched !== undefined ? fmtN(Math.round(an.estimatedMinutesWatched / 60)) : '–'}</td>
      <td class="num">${an.averageViewDuration !== undefined ? `${Math.floor(an.averageViewDuration / 60)}:${String(an.averageViewDuration % 60).padStart(2, '0')}` : '–'}</td>
      <td class="num">${fmtN(an.subscribersGained)}</td><td class="num">${fmtN(v.impressions)}</td>
      <td class="num ${v.ctr !== null && v.ctr !== undefined && v.ctr < 0.03 ? 'bad' : ''}">${v.ctr !== null && v.ctr !== undefined ? (v.ctr * 100).toFixed(1) + '%' : '–'}</td>
      <td class="num">${(v.unanswered || []).length || ''}</td></tr>
      <tr id="ret-${esc(v.id)}" hidden><td colspan="9">${retentionChart(v)}</td></tr>`;
  }).join('');
  const ig = a.instagram.map((t) => `<tr><td><a href="#/item/${t.item_id}">${esc(t.title)}</a></td><td>${esc(t.account)}</td><td>${esc(t.status)}</td>
    <td>${t.url ? `<a href="${esc(t.url)}" target="_blank" rel="noopener">post</a>` : ''}</td>
    ${['views', 'likes', 'comments', 'saves', 'shares', 'follows'].map((k) => `<td class="num">${fmtN(t.metrics[k])}</td>`).join('')}</tr>`).join('');
  return `
    <h1>Analytics</h1>
    <div class="panel"><div class="row"><h2>YouTube</h2>
      ${yt.connected ? `<span>${esc(ch ? ch.title : '')}</span> <span class="muted small">subs ${fmtN(ch && ch.stats && ch.stats.subscriberCount)} · views ${fmtN(ch && ch.stats && ch.stats.viewCount)} · last sync ${esc(fmtDate(yt.last_sync))} · quota ${fmtN(yt.quota_used)}/${fmtN(yt.quota_daily)}</span>
        <button data-act="sync">Sync now</button>` : '<span class="muted">Not connected - <a href="#/settings">Settings</a></span>'}</div>
      <p class="small muted">Click a row for the retention curve and the transcript line at the biggest drops. CTR + impressions come from the Reporting API (first data ~48 h after connecting). Red CTR = under 3%: swap the thumbnail.</p>
      <table><tr><th>Video</th><th>Published</th><th class="num">Views</th><th class="num">Watch h</th><th class="num">AVD</th><th class="num">Subs</th><th class="num">Impr.</th><th class="num">CTR</th><th class="num">Unanswered</th></tr>${rows || '<tr><td colspan="9" class="muted">No synced videos.</td></tr>'}</table>
    </div>
    <div class="panel"><h2>Instagram (manual numbers)</h2>
      <p class="small muted">Type the numbers on the item page after publishing (Instagram has no API here).</p>
      <table><tr><th>Item</th><th>Account</th><th>Status</th><th>Link</th><th class="num">Views</th><th class="num">Likes</th><th class="num">Comments</th><th class="num">Saves</th><th class="num">Shares</th><th class="num">Follows</th></tr>${ig || '<tr><td colspan="10" class="muted">No Instagram targets.</td></tr>'}</table>
    </div>`;
}

async function viewMentor() {
  const m = await api('GET', '/api/mentor');
  const label = {youtube_long: 'Long-form', youtube_short: 'Shorts', instagram_reel: 'Instagram Reels'};
  const cad = Object.entries(m.cadence).map(([p, c]) => `<div><div class="row"><b>${esc(label[p] || p)}</b><span class="muted">${c.done}/${c.goal} this week</span></div>
    <progress max="${Math.max(c.goal, 1)}" value="${Math.min(c.done, Math.max(c.goal, 1))}"></progress></div>`).join('');
  const r = m.report;
  const actions = r && r.result && r.result.actions ? r.result.actions : [];
  return `
    <h1>Mentor</h1>
    <div class="panel"><h2>Cadence</h2><div class="grid3">${cad}</div></div>
    <div class="grid2">
      <div class="panel"><div class="row"><h2>This week's report</h2><button data-act="mentor-run">Run the review now</button></div>
        ${r ? `<p>${pill(r.status)} <span class="small muted">#${r.id} · ${esc(fmtDate(r.created_at))}</span></p>
          ${actions.length ? `<h3>3 actions</h3><ol>${actions.map((x) => `<li>${esc(typeof x === 'string' ? x : x.title || x.action || JSON.stringify(x))}</li>`).join('')}</ol>` : ''}
          ${r.status === 'draft' ? jobsList([r]) : `<div class="md">${md(r.draft)}</div>`}` : '<p class="muted">No report yet. The daemon runs it on Sundays (skills/channel-review/SKILL.md).</p>'}
      </div>
      <div class="panel"><h2>Tasks &amp; reminders</h2>
        ${m.tasks.length ? m.tasks.map((t) => `<div class="row small"><button class="mini" data-act="task-done" data-task="${t.id}">done</button>
          ${t.item_id ? `<a href="#/item/${t.item_id}">${esc(t.title)}</a>` : esc(t.title)} <span class="muted">${esc(fmtDate(t.due_at))}</span></div>`).join('') : '<p class="muted">Nothing due.</p>'}
      </div>
    </div>`;
}

const AGENT_PRESETS = {
  copilot: ['copilot', '-p', '{prompt}', '-s', '--no-color', '--no-ask-user', '--allow-tool', 'read', '--allow-tool', 'shell(./reel:*)', '--allow-tool', 'url', '--deny-tool', 'write', '--deny-tool', 'shell(git push)'],
  claude: ['claude', '-p', '{prompt}', '--output-format', 'text', '--allowedTools', 'Read,Grep,Glob,WebSearch,WebFetch,Bash(./reel:*)', '--disallowedTools', 'Write,Edit'],
  codex: ['codex', 'exec', '--sandbox', 'read-only', '{prompt}'],
  gemini: ['gemini', '-p', '{prompt}'],
};

async function viewSettings() {
  const s = await api('GET', '/api/settings');
  const yt = await api('GET', '/api/youtube');
  S.settings = s;
  return `
    <h1>Settings</h1>
    <div class="panel"><h2>YouTube</h2>
      <p>${yt.connected ? `${pill('pass')} Connected${yt.channel ? ` to <b>${esc(yt.channel.title)}</b>` : ''}` : yt.client ? `${pill('warn')} Client saved - press Connect` : `${pill('fail')} Not set up`}
        · quota today ${fmtN(yt.quota_used)}/${fmtN(yt.quota_daily)} (upload ${yt.costs['videos.insert']}, thumbnail ${yt.costs['thumbnails.set']}, search ${yt.costs['search.list']} units)</p>
      <ol class="guide">
        <li>Open <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noopener">Google Cloud → New project</a> (any name, e.g. "reel studio"). It is free; no billing needed.</li>
        <li>APIs &amp; Services → Library: enable <b>YouTube Data API v3</b>, <b>YouTube Analytics API</b> and <b>YouTube Reporting API</b>.</li>
        <li>APIs &amp; Services → <a href="https://console.cloud.google.com/apis/credentials/consent" target="_blank" rel="noopener">OAuth consent screen</a>: User type <b>External</b>, app name, your email; add yourself under <b>Test users</b>. (Testing mode is fine; tokens of test apps expire after 7 days - just press Connect again, or publish the app for yourself.)</li>
        <li>Scopes are requested by the studio: <code>${yt.scopes.map(esc).join('</code>, <code>')}</code>.</li>
        <li>Credentials → Create credentials → <b>OAuth client ID</b> → Application type <b>Desktop app</b>.</li>
        <li>Download the client JSON and paste it below (it is stored in ~/.config/reelstudio/ with 0600 permissions, never in the repo).</li>
        <li>Press <b>Connect</b>, pick your channel's Google account and allow. Google sends you back to <code>${esc(yt.redirect_uri)}</code>.</li>
      </ol>
      <form data-form="yt-client"><textarea name="json" rows="4" placeholder='{"installed": {"client_id": "…", "client_secret": "…", …}}'></textarea>
        <div class="row"><button>Save client JSON</button>
          <button type="button" class="primary" data-act="yt-connect" ${yt.client ? '' : 'disabled'}>Connect</button>
          ${yt.connected ? '<button type="button" data-act="sync">Sync now</button><button type="button" class="danger" data-act="yt-disconnect">Disconnect</button>' : ''}</div></form>
      <p class="small muted">Not in the API (do these in YouTube Studio): Test &amp; Compare thumbnails, end-screen elements, pinning a comment.</p>
    </div>
    <form class="panel" data-form="settings">
      <h2>Agent</h2>
      <p class="small muted">The daemon runs this command for packages, research and the weekly review. <code>{prompt}</code> is replaced by the job prompt, <code>{root}</code> by the studio folder. Results are drafts you approve. Presets:
        ${Object.keys(AGENT_PRESETS).map((k) => `<button type="button" class="mini" data-act="preset" data-preset="${k}">${k}</button>`).join(' ')} (check your CLI's flags).</p>
      <textarea name="agent_command" rows="3">${esc(JSON.stringify(s.agent_command))}</textarea>
      <label>Timeout (s)</label><input name="agent_timeout" type="number" min="60" value="${esc(s.agent_timeout)}">
      <div class="grid3">
        <div><h2>Instagram accounts</h2><textarea name="instagram_accounts" rows="4">${esc((s.instagram_accounts || []).join('\n'))}</textarea></div>
        <div><h2>Cadence per week</h2>
          ${Object.entries(s.cadence).map(([k, v]) => `<label>${esc(k)}</label><input type="number" min="0" name="cadence.${k}" value="${esc(v)}">`).join('')}</div>
        <div><h2>Thumbnail defaults</h2>
          <label>Frame at (s)</label><input type="number" step="0.1" name="thumbnail.at" value="${esc(s.thumbnail.at)}">
          <label>Stamp</label><input name="thumbnail.stamp" value="${esc(s.thumbnail.stamp)}" maxlength="6">
          <label>Text side</label><select name="thumbnail.side"><option ${s.thumbnail.side === 'left' ? 'selected' : ''}>left</option><option ${s.thumbnail.side === 'right' ? 'selected' : ''}>right</option></select>
          <label>Accent / ink</label><div class="row"><input name="thumbnail.accent" value="${esc(s.thumbnail.accent)}" size="8"><input name="thumbnail.ink" value="${esc(s.thumbnail.ink)}" size="8"></div></div>
      </div>
      <h2>YouTube upload defaults</h2>
      <div class="row">
        <label class="inline">category id <input name="youtube.category" value="${esc(s.youtube.category)}" size="4"></label>
        <label class="inline">privacy <select name="youtube.privacy">${['private', 'unlisted', 'public'].map((p) => `<option ${p === s.youtube.privacy ? 'selected' : ''}>${p}</option>`).join('')}</select></label>
        <label class="inline">playlist id <input name="youtube.playlist" value="${esc(s.youtube.playlist)}" size="24"></label>
        <label class="inline">language <input name="youtube.language" value="${esc(s.youtube.language)}" size="4"></label>
      </div>
      <p><button class="primary">Save settings</button></p>
    </form>`;
}

// --- router ---------------------------------------------------------------------------------------------------------

async function render() {
  const [route, arg] = (location.hash.replace(/^#\/?/, '') || 'board').split('/');
  $$('nav a').forEach((a) => a.classList.toggle('on', a.dataset.nav === route || (route === 'item' && a.dataset.nav === 'board')));
  const views = {board: viewBoard, item: () => viewItem(arg), research: viewResearch, analytics: viewAnalytics, mentor: viewMentor, settings: viewSettings};
  const main = $('#main');
  const scroll = window.scrollY;
  try {
    [S.state, S.settings] = await Promise.all([api('GET', '/api/state'), S.settings ? Promise.resolve(S.settings) : api('GET', '/api/settings')]);
    const html = await (views[route] || viewBoard)();
    main.innerHTML = html;
    window.scrollTo(0, scroll);
  } catch (e) {
    main.innerHTML = `<div class="panel"><p class="bad">${esc(e.message)}</p></div>`;
  }
  const yt = S.state ? S.state.youtube : null;
  $('#status').innerHTML = S.state ? `<span>YouTube: ${yt.connected ? 'connected' : 'not connected'}</span><span>${S.state.jobs_running} job(s) running</span><span>${S.state.tasks_open} task(s)</span>` : '';
}

// --- actions --------------------------------------------------------------------------------------------------------

const ACTIONS = {
  move: (el) => el.dataset.to && run(async () => { await api('POST', `/api/targets/${el.dataset.target}/move`, {status: el.dataset.to}); render(); }),
  import: () => run(async () => { const r = await api('POST', '/api/items/import'); toast(`${r.created.length} project(s) imported`); render(); }),
  'agent-package': (el) => run(async () => { const r = await api('POST', `/api/items/${location.hash.split('/')[2]}/agent`, {kind: 'package', target_id: Number(el.dataset.target)}); watch(r.job, 'Package draft'); render(); }),
  'agent-research': (el) => run(async () => { const r = await api('POST', `/api/items/${el.dataset.item}/agent`, {kind: 'research'}); watch(r.job, 'Research'); render(); }),
  approve: (el) => run(async () => { const t = $(`#draft-${el.dataset.job}`); await api('POST', `/api/jobs/${el.dataset.job}/approve`, {draft: t ? t.value : undefined}); toast('Applied'); render(); }),
  reject: (el) => run(async () => { await api('POST', `/api/jobs/${el.dataset.job}/reject`); render(); }),
  choose: (el) => run(async () => { await api('POST', `/api/thumbnails/${el.dataset.thumb}/choose`); render(); }),
  'use-time': () => { const p = $('#player'); if (p) $('[data-form="thumbnail"] [name="at"]').value = p.currentTime.toFixed(1); },
  'task-done': (el) => run(async () => { await api('POST', `/api/tasks/${el.dataset.task}/done`, {done: true}); render(); }),
  'del-item': (el) => confirm('Delete this item and everything tracked for it? (files stay on disk)') && run(async () => { await api('DELETE', `/api/items/${el.dataset.item}`); location.hash = '#/board'; }),
  'del-target': (el) => confirm('Remove this platform from the item?') && run(async () => { await api('DELETE', `/api/targets/${el.dataset.target}`); render(); }),
  idea: (el) => run(async () => { const it = await api('POST', '/api/items', {title: el.dataset.title, targets: ['youtube_long']}); location.hash = `#/item/${it.id}`; }),
  sync: () => run(async () => { const r = await api('POST', '/api/youtube/sync'); watch(r.job, 'YouTube sync'); }),
  'yt-connect': () => run(async () => { const r = await api('POST', '/api/youtube/connect'); location.href = r.url; }),
  'yt-disconnect': () => confirm('Disconnect YouTube (revokes the token)?') && run(async () => { await api('POST', '/api/youtube/disconnect'); render(); }),
  'mentor-run': () => run(async () => { const r = await api('POST', '/api/mentor/run'); watch(r.job, 'Weekly review'); render(); }),
  preset: (el) => { $('[name="agent_command"]').value = JSON.stringify(AGENT_PRESETS[el.dataset.preset]); },
  toggle: (el, e) => { if (e.target.closest('a')) return; const r = document.getElementById(el.dataset.row); if (r) r.hidden = !r.hidden; },
};

const FORMS = {
  'new-item': async (f, d) => {
    const targets = ['youtube_long', 'youtube_short', 'instagram_reel'].filter((p) => d.get(p)).map((p) => ({platform: p, account: p === 'instagram_reel' ? d.get('account') : ''}));
    const it = await api('POST', '/api/items', {title: d.get('title'), targets});
    location.hash = `#/item/${it.id}`;
  },
  item: async (f, d) => { await api('PATCH', `/api/items/${f.dataset.item}`, Object.fromEntries(['title', 'idea', 'pillar', 'project', 'source', 'blueprint'].map((k) => [k, d.get(k)]))); toast('Saved'); render(); },
  target: async (f, d) => { await api('PATCH', `/api/targets/${f.dataset.target}`, {file: d.get('file')}); render(); },
  'add-target': async (f, d) => { await api('POST', `/api/items/${f.dataset.item}/targets`, {platform: d.get('platform'), account: d.get('platform') === 'instagram_reel' ? d.get('account') : ''}); render(); },
  package: async (f, d) => {
    const body = {title: d.get('title'), description: d.get('description'), chapters: d.get('chapters'), tags: d.get('tags'), pinned_comment: d.get('pinned_comment')};
    await api('PUT', `/api/targets/${f.dataset.target}/package`, body); toast('Package saved'); render();
  },
  publish: async (f, d) => {
    const schedule = d.get('schedule');
    const what = schedule ? `scheduled for ${new Date(schedule).toLocaleString()}` : `as ${d.get('privacy')}`;
    if (!confirm(`Upload this video to YouTube ${what}?\n\nTitle, description, tags and the chosen thumbnail are sent as they are now. This uses ~1,650 quota units.`)) return;
    const r = await api('POST', `/api/targets/${f.dataset.target}/publish`, {confirm: true, privacy: d.get('privacy'), schedule: schedule || null});
    watch(r.job, 'Upload'); render();
  },
  'ig-published': async (f, d) => { await api('POST', `/api/targets/${f.dataset.target}/published`, {url: d.get('url'), date: d.get('date'), account: d.get('account')}); toast('Marked as published; post-publish tasks added'); render(); },
  metrics: async (f, d) => { await api('POST', `/api/targets/${f.dataset.target}/metrics`, Object.fromEntries([...d.entries()].filter(([, v]) => v !== ''))); toast('Numbers saved'); render(); },
  thumbnail: async (f, d) => { const r = await api('POST', `/api/items/${f.dataset.item}/thumbnails`, {at: Number(d.get('at')), text: d.get('text'), stamp: d.get('stamp'), side: d.get('side')}); watch(r.job, 'Thumbnail'); },
  'research-notes': async (f, d) => { await api('PATCH', `/api/items/${f.dataset.item}`, {research: d.get('research')}); toast('Notes saved'); },
  research: async (f, d) => { const r = await api('POST', '/api/research', {topic: d.get('topic'), item_id: d.get('item_id') ? Number(d.get('item_id')) : null, youtube: !!d.get('youtube')}); watch(r.job, 'Research'); render(); },
  'yt-client': async (f, d) => { await api('POST', '/api/youtube/client', {json: d.get('json')}); toast('Client saved - now press Connect'); render(); },
  settings: async (f, d) => {
    let cmd;
    try { cmd = JSON.parse(d.get('agent_command')); } catch { throw new Error('Agent command must be a JSON list like ["copilot", "-p", "{prompt}"]'); }
    const s = S.settings;
    const body = {agent_command: cmd, agent_timeout: Number(d.get('agent_timeout')),
      instagram_accounts: d.get('instagram_accounts').split('\n').map((x) => x.trim()).filter(Boolean),
      cadence: {}, thumbnail: {...s.thumbnail}, youtube: {...s.youtube}};
    for (const [k, v] of d.entries()) {
      const [group, key] = k.split('.');
      if (!key) continue;
      body[group][key] = group === 'cadence' ? Number(v) : group === 'thumbnail' && key === 'at' ? Number(v) : v;
    }
    S.settings = await api('PUT', '/api/settings', body); toast('Settings saved'); render();
  },
};

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (el && ACTIONS[el.dataset.act]) ACTIONS[el.dataset.act](el, e);
});
document.addEventListener('change', (e) => {
  const el = e.target.closest('[data-act-change]');
  if (!el) return;
  if (el.dataset.actChange === 'status') run(async () => { await api('POST', `/api/targets/${el.dataset.target}/move`, {status: el.value}); render(); }).then((r) => r === null && render());
  if (el.dataset.actChange === 'check') run(async () => { await api('POST', `/api/items/${el.dataset.item}/checklist`, {key: el.dataset.key, value: el.checked}); render(); });
});
document.addEventListener('submit', (e) => {
  const f = e.target.closest('[data-form]');
  if (!f || !FORMS[f.dataset.form]) return;
  e.preventDefault();
  run(() => FORMS[f.dataset.form](f, new FormData(f)));
});
document.addEventListener('input', (e) => {
  const el = e.target;
  if (el.dataset && el.dataset.count && el.nextElementSibling && el.nextElementSibling.classList.contains('counter') && el.name === 'title') {
    el.nextElementSibling.textContent = `${el.value.length}/60`;
    el.nextElementSibling.classList.toggle('over', el.value.length > 60);
  }
  if (el.name === 'description' && el.nextElementSibling) el.nextElementSibling.textContent = `hook: “${el.value.slice(0, 150)}”`;
});
document.addEventListener('change', (e) => {
  const r = e.target.closest('.titles input[type="radio"]');
  if (!r) return;
  const f = r.closest('form');
  const title = f.elements.namedItem('title');
  title.value = r.closest('li').querySelector('span').textContent;
  title.dispatchEvent(new Event('input', {bubbles: true}));
});
// drag a card to a column: every platform of the item at the card's stage moves there
let dragged = null;
document.addEventListener('dragstart', (e) => { const c = e.target.closest('.card'); if (c) dragged = c; });
document.addEventListener('dragover', (e) => { const col = e.target.closest('[data-drop]'); if (col && dragged) { e.preventDefault(); col.classList.add('over'); } });
document.addEventListener('dragleave', (e) => { const col = e.target.closest('[data-drop]'); if (col) col.classList.remove('over'); });
document.addEventListener('drop', async (e) => {
  const col = e.target.closest('[data-drop]');
  if (!col || !dragged) return;
  e.preventDefault();
  col.classList.remove('over');
  const card = dragged;
  dragged = null;
  const to = col.dataset.drop, from = card.dataset.col;
  if (to === from) return;
  await run(async () => {
    const it = await api('GET', `/api/items/${card.dataset.item}`);
    for (const t of it.targets.filter((t) => t.status === from)) await api('POST', `/api/targets/${t.id}/move`, {status: to});
  });
  render();
});
window.addEventListener('hashchange', render);
render();
