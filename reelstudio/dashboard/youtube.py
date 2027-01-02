"""YouTube over plain urllib: OAuth for an installed app (loopback redirect + PKCE), the Data API (resumable upload with
publishAt scheduling, thumbnails.set, playlists, channel + video stats, comments, search), the Analytics API (per-video
stats, retention curves) and the Reporting API (channel_reach_basic_a1: thumbnail impressions + CTR).

Your own Google Cloud project, your own Desktop OAuth client (docs/TECHNICAL.md "The Boring Content Studio dashboard"); the
client JSON and the token live in ~/.config/reelstudio/ with 0600 permissions and are never logged or put in the repo.
Every request goes through a Transport, so tests use FakeTransport and never touch the network.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import re
import secrets
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ..studio import ROOT, ReelError
from .db import DB, home

SCOPES = ['https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube.force-ssl',  # thumbnails, playlists, comments, channel data
          'https://www.googleapis.com/auth/yt-analytics.readonly']  # Analytics + Reporting APIs
AUTH_URI = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URI = 'https://oauth2.googleapis.com/token'
REVOKE_URI = 'https://oauth2.googleapis.com/revoke'
API = 'https://www.googleapis.com/youtube/v3'
UPLOAD_API = 'https://www.googleapis.com/upload/youtube/v3'
ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
REPORTING = 'https://youtubereporting.googleapis.com/v1'
REACH_REPORT = 'channel_reach_basic_a1'
DAILY_QUOTA = 10_000
COST = {'videos.insert': 1600, 'videos.update': 50, 'thumbnails.set': 50, 'playlistItems.insert': 50, 'search.list': 100,
        'comments.insert': 50, 'comments.delete': 50, 'captions.list': 50, 'captions.download': 200, 'list': 1}
CHUNK = 16 * 1024 * 1024  # a multiple of 256 KiB, as resumable uploads require
STUDIO_LINKS = {
    'test_compare': 'https://studio.youtube.com/video/{id}/edit',  # Test & Compare thumbnails: not in the API
    'end_screen': 'https://studio.youtube.com/video/{id}/editor',  # end-screen elements: not in the API
}

# --- private files ----------------------------------------------------------------------------------------------------

def client_path() -> Path:
    return home() / 'youtube_client.json'


def token_path() -> Path:
    return home() / 'youtube_token.json'


def write_private(path: Path, data: dict) -> None:
    """Write JSON readable by the owner only (0600), without a window where it is world-readable."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(data, f)
    os.chmod(path, 0o600)


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def parse_client(text: str) -> dict:
    """The JSON Google lets you download for a Desktop OAuth client -> {client_id, client_secret, ...}."""
    try:
        raw = json.loads(text)
    except ValueError as e:
        raise ReelError('that is not the client JSON (download it from Google Cloud -> Credentials)') from e
    if 'web' in raw and 'installed' not in raw:
        raise ReelError('this is a "Web application" client - create a "Desktop app" OAuth client instead')
    c = raw.get('installed', raw)
    if not c.get('client_id') or not c.get('client_secret'):
        raise ReelError('the client JSON has no client_id/client_secret')
    return {'client_id': c['client_id'], 'client_secret': c['client_secret'],
            'auth_uri': c.get('auth_uri') or AUTH_URI, 'token_uri': c.get('token_uri') or TOKEN_URI}


def save_client(text: str) -> dict:
    c = parse_client(text)
    write_private(client_path(), c)
    return c


def load_client() -> dict | None:
    return _read(client_path())


def load_token() -> dict | None:
    return _read(token_path())


def connected() -> bool:
    t = load_token()
    return bool(load_client() and t and t.get('refresh_token'))


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return verifier, challenge


def auth_url(client: dict, redirect_uri: str, state: str, challenge: str) -> str:
    q = {'client_id': client['client_id'], 'redirect_uri': redirect_uri, 'response_type': 'code', 'scope': ' '.join(SCOPES),
         'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256', 'access_type': 'offline',
         'prompt': 'consent', 'include_granted_scopes': 'true'}
    return f'{client.get("auth_uri") or AUTH_URI}?{urllib.parse.urlencode(q)}'


# --- transport ----------------------------------------------------------------------------------------------------------

@dataclass
class Response:
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b''

    def json(self):
        return json.loads(self.body or b'{}')


class UrllibTransport:
    def request(self, method: str, url: str, headers: dict | None = None, body: bytes | None = None,
                timeout: float = 120) -> Response:
        req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read())
        except urllib.error.HTTPError as e:  # 308 Resume Incomplete lands here too
            return Response(e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read() or b'')


class FakeTransport:
    """Records every request; answers from (match, Response) rules: the first rule whose text is in "METHOD url"."""

    def __init__(self, rules: list[tuple[str, Response]] | None = None):
        self.rules = list(rules or [])
        self.calls: list[dict] = []

    def add(self, match: str, status: int = 200, body=None, headers: dict | None = None) -> FakeTransport:
        data = body if isinstance(body, bytes) else json.dumps(body if body is not None else {}).encode()
        self.rules.append((match, Response(status, headers or {}, data)))
        return self

    def request(self, method, url, headers=None, body=None, timeout=120) -> Response:
        self.calls.append({'method': method, 'url': url, 'headers': dict(headers or {}), 'body': body})
        for i, (match, resp) in enumerate(self.rules):
            if match in f'{method} {url}':
                if any(m == match for m, _ in self.rules[i + 1:]):  # repeated rules answer in order
                    self.rules.pop(i)
                return resp
        return Response(404, {}, b'{"error": {"message": "no fake rule"}}')


# --- OAuth ------------------------------------------------------------------------------------------------------------

class OAuth:
    def __init__(self, transport=None):
        self.t = transport or UrllibTransport()

    def _token_request(self, fields: dict) -> dict:
        client = load_client()
        if not client:
            raise ReelError('no OAuth client yet: paste the Desktop client JSON in Settings -> YouTube')
        body = urllib.parse.urlencode({'client_id': client['client_id'], 'client_secret': client['client_secret'],
                                       **fields}).encode()
        r = self.t.request('POST', client.get('token_uri') or TOKEN_URI,
                           {'Content-Type': 'application/x-www-form-urlencoded'}, body)
        data = r.json() if r.body else {}
        if r.status != 200:
            raise ReelError(f'Google refused the token request: {data.get("error_description") or data.get("error") or r.status}')
        data['expires_at'] = time.time() + float(data.get('expires_in') or 3600)
        return data

    def exchange(self, code: str, verifier: str, redirect_uri: str) -> None:
        tok = self._token_request({'code': code, 'code_verifier': verifier, 'redirect_uri': redirect_uri,
                                   'grant_type': 'authorization_code'})
        old = load_token() or {}
        tok.setdefault('refresh_token', old.get('refresh_token'))
        write_private(token_path(), tok)

    def access_token(self) -> str:
        tok = load_token()
        if not tok or not tok.get('refresh_token'):
            raise ReelError('YouTube is not connected (Settings -> YouTube -> Connect)')
        if tok.get('access_token') and tok.get('expires_at', 0) > time.time() + 60:
            return tok['access_token']
        new = self._token_request({'refresh_token': tok['refresh_token'], 'grant_type': 'refresh_token'})
        tok.update(new)
        write_private(token_path(), tok)
        return tok['access_token']

    def disconnect(self) -> None:
        tok = load_token()
        if tok and tok.get('refresh_token'):
            try:
                self.t.request('POST', REVOKE_URI, {'Content-Type': 'application/x-www-form-urlencoded'},
                               urllib.parse.urlencode({'token': tok['refresh_token']}).encode(), timeout=15)
            except OSError:
                pass
        token_path().unlink(missing_ok=True)


# --- the APIs ---------------------------------------------------------------------------------------------------------

def _qs(params: dict | None) -> str:
    return ('?' + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})) if params else ''


def iso_duration(s: str) -> float:
    """PT1H2M3S -> 3723."""
    m = re.match(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', s or '')
    if not m:
        return 0.0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return float(d * 86400 + h * 3600 + mi * 60 + se)


def schedule_time(when: str, now: float | None = None) -> str:
    """'2027-01-05T18:00' (local), '...Z' or '...+05:30' -> RFC 3339 UTC; must be at least 15 minutes ahead."""
    try:
        dt = datetime.fromisoformat(when.strip().replace('Z', '+00:00'))
    except ValueError as e:
        raise ReelError(f'bad schedule time {when!r}: use ISO like 2027-01-05T18:00 or 2027-01-05T18:00+05:30') from e
    if dt.tzinfo is None:
        dt = dt.astimezone()  # local time
    if dt.timestamp() < (now or time.time()) + 15 * 60:
        raise ReelError('the schedule time must be at least 15 minutes in the future')
    return dt.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def video_resource(*, title: str, description: str = '', tags=None, category: str = '27', privacy: str = 'private',
                   publish_at: str | None = None, language: str = '', made_for_kids: bool = False) -> dict:
    if privacy not in ('public', 'unlisted', 'private'):
        raise ReelError('privacy is public, unlisted or private')
    status = {'privacyStatus': 'private' if publish_at else privacy, 'selfDeclaredMadeForKids': made_for_kids}
    if publish_at:
        status['publishAt'] = publish_at  # YouTube flips it to public at that time
    snippet = {'title': title, 'description': description, 'tags': list(tags or []), 'categoryId': str(category)}
    if language:
        snippet['defaultLanguage'] = snippet['defaultAudioLanguage'] = language
    return {'snippet': snippet, 'status': status}


class YouTube:
    def __init__(self, transport=None, token: Callable[[], str] | None = None, on_quota: Callable[[int], None] | None = None):
        self.t = transport or UrllibTransport()
        self.token = token or OAuth(self.t).access_token
        self.on_quota = on_quota or (lambda units: None)

    def call(self, method: str, url: str, *, params=None, json_body=None, data: bytes | None = None,
             headers: dict | None = None, cost: int = 0, ok=(200, 201, 204)) -> Response:
        h = {'Authorization': f'Bearer {self.token()}', **(headers or {})}
        body = data
        if json_body is not None:
            body = json.dumps(json_body).encode()
            h.setdefault('Content-Type', 'application/json; charset=UTF-8')
        r = self.t.request(method, url + _qs(params), h, body)
        if cost:
            self.on_quota(cost)
        if r.status not in ok:
            try:
                err = r.json().get('error', {})
                msg = err.get('message') if isinstance(err, dict) else err
            except ValueError:
                msg = r.body[:200].decode(errors='ignore')
            raise ReelError(f'YouTube API {r.status}: {msg or "error"}')
        return r

    def get(self, url: str, cost: int = COST['list'], **params) -> dict:
        return self.call('GET', url, params=params, cost=cost).json()

    # --- upload ---
    def start_upload(self, path: Path, resource: dict) -> str:
        size = Path(path).stat().st_size
        r = self.call('POST', f'{UPLOAD_API}/videos', params={'uploadType': 'resumable', 'part': 'snippet,status'},
                      json_body=resource, headers={'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'video/*'},
                      cost=COST['videos.insert'])
        url = r.headers.get('location')
        if not url:
            raise ReelError('YouTube gave no upload URL')
        return url

    def send_file(self, upload_url: str, path: Path, chunk: int = CHUNK, progress=None, retries: int = 5) -> dict:
        size = Path(path).stat().st_size
        start, fails = 0, 0
        with open(path, 'rb') as f:
            while True:
                f.seek(start)
                data = f.read(chunk)
                end = start + len(data) - 1
                r = self.call('PUT', upload_url, data=data, headers={'Content-Range': f'bytes {start}-{end}/{size}',
                                                                      'Content-Type': 'video/*'},
                              ok=(200, 201, 308, 500, 502, 503, 504))
                if r.status in (200, 201):
                    return r.json()
                if r.status == 308:
                    rng = r.headers.get('range')
                    start = int(rng.rsplit('-', 1)[1]) + 1 if rng else 0
                    fails = 0
                    if progress:
                        progress(start, size)
                    continue
                fails += 1
                if fails > retries:
                    raise ReelError(f'upload failed after {retries} retries (HTTP {r.status}); run publish again to retry')
                time.sleep(min(2 ** fails, 30))
                q = self.call('PUT', upload_url, data=b'', headers={'Content-Range': f'bytes */{size}'}, ok=(200, 201, 308))
                if q.status in (200, 201):
                    return q.json()
                rng = q.headers.get('range')
                start = int(rng.rsplit('-', 1)[1]) + 1 if rng else 0

    def upload(self, path: Path, resource: dict, progress=None) -> dict:
        return self.send_file(self.start_upload(path, resource), path, progress=progress)

    def set_thumbnail(self, video_id: str, path: Path) -> dict:
        p = Path(path)
        mime = 'image/png' if p.suffix.lower() == '.png' else 'image/jpeg'
        return self.call('POST', f'{UPLOAD_API}/thumbnails/set', params={'videoId': video_id}, data=p.read_bytes(),
                         headers={'Content-Type': mime}, cost=COST['thumbnails.set']).json()

    def add_to_playlist(self, playlist_id: str, video_id: str) -> dict:
        body = {'snippet': {'playlistId': playlist_id, 'resourceId': {'kind': 'youtube#video', 'videoId': video_id}}}
        return self.call('POST', f'{API}/playlistItems', params={'part': 'snippet'}, json_body=body,
                         cost=COST['playlistItems.insert']).json()

    # --- channel, videos, comments, search ---
    def my_channel(self) -> dict:
        items = self.get(f'{API}/channels', part='snippet,statistics,contentDetails', mine='true').get('items') or []
        if not items:
            raise ReelError('this Google account has no YouTube channel')
        return items[0]

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(ids), 50):
            out += self.get(f'{API}/videos', part='snippet,statistics,contentDetails,status',
                            id=','.join(ids[i:i + 50])).get('items') or []
        return out

    def uploads(self, channel: dict, limit: int = 50) -> list[dict]:
        pl = channel['contentDetails']['relatedPlaylists']['uploads']
        items = self.get(f'{API}/playlistItems', part='contentDetails', playlistId=pl, maxResults=min(limit, 50)).get('items') or []
        return self.videos([i['contentDetails']['videoId'] for i in items])

    def comment_threads(self, channel_id: str, limit: int = 100) -> list[dict]:
        return self.get(f'{API}/commentThreads', part='snippet', allThreadsRelatedToChannelId=channel_id,
                        maxResults=min(limit, 100), order='time', textFormat='plainText').get('items') or []

    def reply(self, parent_id: str, text: str) -> str:
        """comments.insert as a reply to a top-level comment -> the new reply's id."""
        body = {'snippet': {'parentId': parent_id, 'textOriginal': text}}
        return self.call('POST', f'{API}/comments', params={'part': 'snippet'}, json_body=body,
                         cost=COST['comments.insert']).json()['id']

    def delete_comment(self, comment_id: str) -> None:
        self.call('DELETE', f'{API}/comments', params={'id': comment_id}, cost=COST['comments.delete'])

    def snippet(self, video_id: str) -> dict:
        """The video's current snippet (title, description, tags, categoryId, ...)."""
        items = self.get(f'{API}/videos', part='snippet', id=video_id).get('items') or []
        if not items:
            raise ReelError(f'video {video_id} not found on your channel')
        return items[0]['snippet']

    def caption_tracks(self, video_id: str) -> list[dict]:
        return self.get(f'{API}/captions', cost=COST['captions.list'], part='snippet', videoId=video_id).get('items') or []

    def download_caption(self, caption_id: str, fmt: str = 'vtt') -> str:
        """captions.download (own videos only, scope youtube.force-ssl) as WebVTT or SRT text."""
        r = self.call('GET', f'{API}/captions/{urllib.parse.quote(caption_id, safe="")}', params={'tfmt': fmt},
                      cost=COST['captions.download'])
        return r.body.decode('utf-8', errors='replace')

    def update_video(self, video_id: str, *, title: str | None = None, description: str | None = None,
                     tags: list[str] | None = None) -> dict:
        """videos.update (snippet): fetch the current snippet, change only what is given (categoryId is required)."""
        items = self.get(f'{API}/videos', part='snippet', id=video_id).get('items') or []
        if not items:
            raise ReelError(f'video {video_id} not found on your channel')
        cur = items[0]['snippet']
        snippet = {k: cur[k] for k in ('title', 'description', 'tags', 'categoryId', 'defaultLanguage',
                                        'defaultAudioLanguage') if k in cur}
        if title is not None:
            if not title.strip() or len(title) > 100:
                raise ReelError('a YouTube title is 1-100 characters')
            snippet['title'] = title.strip()
        if description is not None:
            snippet['description'] = description
        if tags is not None:
            snippet['tags'] = tags
        return self.call('PUT', f'{API}/videos', params={'part': 'snippet'}, json_body={'id': video_id, 'snippet': snippet},
                         cost=COST['videos.update']).json()

    def outliers(self, query: str, limit: int = 20, per_channel: int = 15) -> list[dict]:
        """Top videos for a topic with views / the channel's median views over its last uploads."""
        found = self.get(f'{API}/search', cost=COST['search.list'], part='snippet', q=query, type='video',
                         order='viewCount', maxResults=min(limit, 50)).get('items') or []
        vids = self.videos([f['id']['videoId'] for f in found if f.get('id', {}).get('videoId')])
        chan_ids = sorted({v['snippet']['channelId'] for v in vids})
        chans = []
        for i in range(0, len(chan_ids), 50):
            chans += self.get(f'{API}/channels', part='contentDetails,snippet', id=','.join(chan_ids[i:i + 50])).get('items') or []
        medians = {}
        for c in chans:
            try:
                views = [int(v['statistics'].get('viewCount', 0)) for v in self.uploads(c, per_channel)]
            except ReelError:
                views = []
            medians[c['id']] = statistics.median(views) if views else 0
        out = []
        for v in vids:
            views = int(v['statistics'].get('viewCount', 0))
            med = medians.get(v['snippet']['channelId']) or 0
            out.append({'id': v['id'], 'title': v['snippet']['title'], 'channel': v['snippet']['channelTitle'],
                        'published': v['snippet']['publishedAt'], 'views': views, 'median': med,
                        'outlier': round(views / med, 1) if med else None, 'url': f'https://youtu.be/{v["id"]}'})
        return sorted(out, key=lambda o: o['outlier'] or 0, reverse=True)

    # --- Analytics API ---
    def video_stats(self, start: str, end: str) -> dict[str, dict]:
        r = self.get(ANALYTICS, cost=0, ids='channel==MINE', startDate=start, endDate=end,
                     metrics='views,estimatedMinutesWatched,averageViewDuration,subscribersGained',
                     dimensions='video', sort='-views', maxResults=200)
        cols = [h['name'] for h in r.get('columnHeaders') or []]
        return {row[0]: dict(zip(cols[1:], row[1:])) for row in r.get('rows') or []}

    def channel_totals(self, start: str, end: str) -> dict:
        r = self.get(ANALYTICS, cost=0, ids='channel==MINE', startDate=start, endDate=end,
                     metrics='views,estimatedMinutesWatched,subscribersGained,subscribersLost')
        cols = [h['name'] for h in r.get('columnHeaders') or []]
        rows = r.get('rows') or []
        return dict(zip(cols, rows[0])) if rows else {c: 0 for c in cols}

    def retention(self, video_id: str, start: str, end: str) -> list[list[float]]:
        r = self.get(ANALYTICS, cost=0, ids='channel==MINE', startDate=start, endDate=end, metrics='audienceWatchRatio',
                     dimensions='elapsedVideoTimeRatio', filters=f'video=={video_id}')
        return [[float(a), float(b)] for a, b in r.get('rows') or []]

    # --- Reporting API (thumbnail impressions + CTR) ---
    def reach_job(self) -> str:
        jobs = self.get(f'{REPORTING}/jobs', cost=0).get('jobs') or []
        for j in jobs:
            if j.get('reportTypeId') == REACH_REPORT:
                return j['id']
        r = self.call('POST', f'{REPORTING}/jobs', json_body={'reportTypeId': REACH_REPORT, 'name': 'reelstudio reach'})
        return r.json()['id']

    def reach_reports(self, job_id: str) -> list[dict]:
        return self.get(f'{REPORTING}/jobs/{job_id}/reports', cost=0).get('reports') or []

    def download(self, url: str) -> str:
        return self.call('GET', url).body.decode('utf-8', errors='replace')


def parse_reach_csv(text: str) -> tuple[dict[str, dict], dict[str, dict]]:
    """channel_reach_basic_a1 rows -> ({video_id: {impressions, clicks}}, {YYYY-MM-DD: {impressions, clicks}})."""
    videos: dict[str, dict] = {}
    days: dict[str, dict] = {}
    for row in csv.DictReader(io.StringIO(text)):
        vid = row.get('video_id')
        if not vid:
            continue
        imp = float(row.get('video_thumbnail_impressions') or 0)
        ctr = float(row.get('video_thumbnail_impressions_ctr') or 0)
        d = row.get('date') or ''
        day = f'{d[:4]}-{d[4:6]}-{d[6:8]}' if len(d) == 8 else d
        for key, bucket in ((vid, videos), (day, days)):
            o = bucket.setdefault(key, {'impressions': 0.0, 'clicks': 0.0})
            o['impressions'] += imp
            o['clicks'] += imp * ctr
    return videos, days


def retention_drops(curve: list[list[float]], duration: float, words: list[dict] | None = None, n: int = 3) -> list[dict]:
    """The n steepest falls of a retention curve, with the transcript line spoken there."""
    steps = []
    for (r0, w0), (r1, w1) in zip(curve, curve[1:]):
        if r0 < 0.02:  # the first seconds always fall: skip them
            continue
        steps.append({'ratio': r1, 'drop': round(w0 - w1, 4), 't': round(r1 * duration, 1) if duration else None})
    steps = sorted((s for s in steps if s['drop'] > 0), key=lambda s: -s['drop'])[:n]
    for s in steps:
        if words and s['t'] is not None:
            near = [w['w'] for w in words if s['t'] - 4 <= float(w.get('s', 0)) <= s['t'] + 3]
            s['line'] = ' '.join(near)
    return sorted(steps, key=lambda s: s['ratio'])


def quota_left(db: DB) -> int:
    return DAILY_QUOTA - db.quota_used()


def client_for(db: DB, transport=None) -> YouTube:
    return YouTube(transport, on_quota=db.add_quota)


# --- sync: channel, videos, analytics, reach, comments -> the local cache -----------------------------------------------

def _day(t: float) -> str:
    return time.strftime('%Y-%m-%d', time.gmtime(t))


def _ts(iso: str) -> float:
    try:
        return datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp()
    except (ValueError, AttributeError):
        return 0.0


# --- transcripts: our words.json, else the video's YouTube captions ----------------------------------------------------

TIME = re.compile(r'(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})')


def _secs(m: re.Match) -> float:
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, '0')) / 1000


def parse_subtitles(text: str) -> list[tuple[float, str]]:
    """WebVTT or SRT -> [(start seconds, text)], tags stripped, repeated lines dropped."""
    cues: list[tuple[float, str]] = []
    for block in re.split(r'\r?\n\s*\r?\n', (text or '').replace('\ufeff', '')):
        lines = [ln.strip() for ln in block.strip().splitlines()]
        at = next((i for i, ln in enumerate(lines) if '-->' in ln), None)
        if at is None:
            continue
        m = TIME.search(lines[at])
        if not m:
            continue
        words = ' '.join(re.sub(r'<[^>]+>', '', ln) for ln in lines[at + 1:] if ln)
        words = ' '.join(html_unescape(words).split())
        if words and (not cues or cues[-1][1] != words):
            cues.append((_secs(m), words))
    return cues


def html_unescape(s: str) -> str:
    import html

    return html.unescape(s)


def stamp(t: float) -> str:
    t = int(t)
    return f'{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}' if t >= 3600 else f'{t // 60}:{t % 60:02d}'


def timed_text(cues: list[tuple[float, str]], every: float = 10.0) -> str:
    """Cues -> '[m:ss] text' lines, one about every `every` seconds."""
    out: list[str] = []
    start, buf = None, []
    for t, text in cues:
        if start is not None and t - start >= every:
            out.append(f'[{stamp(start)}] {" ".join(buf)}')
            start, buf = None, []
        if start is None:
            start = t
        buf.append(text)
    if buf:
        out.append(f'[{stamp(start or 0)}] {" ".join(buf)}')
    return '\n'.join(out)


def words_cues(words: list[dict]) -> list[tuple[float, str]]:
    return [(float(w.get('s', 0)), str(w.get('w', ''))) for w in words if w.get('w')]


def video_transcript(db: DB, yt: YouTube, video_id: str, title: str = '') -> tuple[str, str]:
    """(transcript with times, where it came from) - '' + the reason when there is none."""
    words = project_words(db, video_id, title)
    if words:
        return timed_text(words_cues(words)), f'{project_for(db, video_id, title)}/words.json'
    try:
        tracks = yt.caption_tracks(video_id)
    except ReelError as e:
        return '', f'no captions ({e})'
    if not tracks:
        return '', 'this video has no captions on YouTube yet'
    lang = (db.settings()['youtube'].get('language') or '').lower()

    def rank(t):
        sn = t.get('snippet', {})
        return (sn.get('trackKind') == 'asr', not (sn.get('language') or '').lower().startswith(lang[:2]) if lang else False)

    track = sorted(tracks, key=rank)[0]
    try:
        cues = parse_subtitles(yt.download_caption(track['id'], 'vtt'))
    except ReelError as e:
        return '', f'YouTube would not give the captions ({e})'
    kind = 'auto-captions' if track.get('snippet', {}).get('trackKind') == 'asr' else 'captions'
    return timed_text(cues), f'YouTube {kind} ({track.get("snippet", {}).get("language", "?")})'


def _norm(title: str) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', (title or '').lower()).strip()


def project_for(db: DB, video_id: str, title: str = '') -> str:
    """The work/<p> folder of a YouTube video: the item it was uploaded from, else a plan.json whose title matches."""
    t = db.one('SELECT * FROM targets WHERE external_id = ?', [video_id])
    if t:
        proj = db.item(t['item_id']).get('project') or ''
        if proj:
            return proj
    want = _norm(title)
    if not want:
        return ''
    for plan in sorted((ROOT / 'work').glob('*/plan.json')):
        try:
            meta = json.loads(plan.read_text()).get('meta') or {}
        except (ValueError, OSError):
            continue
        have = _norm(meta.get('title', ''))
        if have and (have == want or (len(have) > 20 and (have in want or want in have))):
            return f'work/{plan.parent.name}'
    return ''


def project_words(db: DB, video_id: str, title: str = '') -> list[dict] | None:
    proj = project_for(db, video_id, title)
    f = ROOT / proj / 'words.json' if proj else None
    if f and f.is_file():
        try:
            return json.loads(f.read_text())
        except ValueError:
            return None
    return None


def leave_point(video: dict) -> dict | None:
    """'Where people leave': the single biggest retention drop (with the line said there when known)."""
    drops = video.get('drops') or []
    return max(drops, key=lambda d: d['drop']) if drops else None


def week_numbers(yt: YouTube, now: float, reach_days: dict) -> dict:
    """Views, watch hours, subscribers and click rate: the last 7 days vs the 7 before."""
    day = 86400

    def window(a: int, b: int) -> dict:
        tot = yt.channel_totals(_day(now - a * day), _day(now - b * day))
        days = [_day(now - k * day) for k in range(b, a + 1)]
        imp = sum(reach_days.get(d, {}).get('impressions', 0) for d in days)
        clicks = sum(reach_days.get(d, {}).get('clicks', 0) for d in days)
        return {'views': tot.get('views', 0), 'watch_hours': round((tot.get('estimatedMinutesWatched') or 0) / 60, 1),
                'subscribers': (tot.get('subscribersGained') or 0) - (tot.get('subscribersLost') or 0),
                'click_rate': round(clicks / imp, 4) if imp else None}

    return {'this': window(7, 1), 'last': window(14, 8), 'at': now}


def sync(db: DB, yt: YouTube, now: float | None = None, retention_for: int = 10, log=lambda s: None) -> dict:
    now = now or time.time()
    ch = yt.my_channel()
    db.set_state('youtube_channel', {'id': ch['id'], 'title': ch['snippet']['title'], 'stats': ch.get('statistics', {})})
    vids = yt.uploads(ch, 50)
    log(f'{len(vids)} videos')
    for v in vids:
        db.upsert_video(v['id'], {'title': v['snippet']['title'], 'published': v['snippet'].get('publishedAt'),
                                  'duration': iso_duration(v['contentDetails'].get('duration', '')),
                                  'privacy': v.get('status', {}).get('privacyStatus'),
                                  'views': int(v['statistics'].get('viewCount', 0)),
                                  'likes': int(v['statistics'].get('likeCount', 0)),
                                  'comments': int(v['statistics'].get('commentCount', 0))})
    start, end = '2015-01-01', _day(now)
    try:
        for vid, stats in yt.video_stats(start, end).items():
            if db.video(vid) is not None:
                db.upsert_video(vid, {'analytics': stats})
        for v in vids[:retention_for]:
            curve = yt.retention(v['id'], start, end)
            words = project_words(db, v['id'], v['snippet']['title'])
            drops = retention_drops(curve, iso_duration(v['contentDetails'].get('duration', '')), words)
            db.upsert_video(v['id'], {'retention': curve, 'drops': drops})
    except ReelError as e:
        log(f'analytics: {e}')
    try:
        job = yt.reach_job()
        done = set(db.state('reach_done', []) or [])
        totals = {k: dict(v) for k, v in (db.state('reach_totals', {}) or {}).items()}
        days = {k: dict(v) for k, v in (db.state('reach_days', {}) or {}).items()}
        for rep in yt.reach_reports(job):
            if rep['id'] in done:
                continue
            per_video, per_day = parse_reach_csv(yt.download(rep['downloadUrl']))
            for src, dst in ((per_video, totals), (per_day, days)):
                for key, r in src.items():
                    o = dst.setdefault(key, {'impressions': 0.0, 'clicks': 0.0})
                    o['impressions'] += r['impressions']
                    o['clicks'] += r['clicks']
            done.add(rep['id'])
        db.set_state('reach_done', sorted(done))
        db.set_state('reach_totals', totals)
        db.set_state('reach_days', {k: v for k, v in sorted(days.items())[-120:]})
        for vid, o in totals.items():
            if db.video(vid) is not None:
                db.upsert_video(vid, {'impressions': int(o['impressions']),
                                      'ctr': round(o['clicks'] / o['impressions'], 4) if o['impressions'] else None})
    except ReelError as e:
        log(f'reach report: {e} (the first report arrives ~48 h after the job is created)')
    try:
        db.set_state('week', week_numbers(yt, now, db.state('reach_days', {}) or {}))
    except ReelError as e:
        log(f'this week: {e}')
    new_comments = 0
    try:
        from .comments import store_threads

        new_comments = store_threads(db, yt.comment_threads(ch['id']), ch['id'])
        log(f'{new_comments} new comment(s)')
    except ReelError as e:
        log(f'comments: {e}')
    linked = 0
    for t in db.q("SELECT * FROM targets WHERE external_id != '' AND platform LIKE 'youtube%'"):
        v = db.video(t['external_id'])
        if not v:
            continue
        linked += 1
        db.add_metrics(t['id'], {k: v.get(k) for k in ('views', 'likes', 'comments', 'impressions', 'ctr')} |
                       {k: (v.get('analytics') or {}).get(k) for k in ('estimatedMinutesWatched', 'averageViewDuration',
                                                                          'subscribersGained')}, source='youtube')
        if t['status'] not in ('Published', 'Reviewed') and v.get('privacy') == 'public':
            db.mark_published(t['id'], t['url'] or f'https://youtu.be/{t["external_id"]}', _ts(v.get('published', '')) or now,
                              external_id=t['external_id'])
    db.set_state('last_sync', now)
    return {'videos': len(vids), 'linked': linked, 'new_comments': new_comments}


# --- publish (UI button and `reel publish`) ---------------------------------------------------------------------------

def publish(db: DB, yt: YouTube, target_id: int, *, confirm: bool, schedule: str | None = None, privacy: str | None = None,
            log=print) -> dict:
    """Upload a target's video with its package; blocked unless every required check passes and the user confirmed."""
    from .checks import blocking, full_description, target_checks

    t = db.target(target_id)
    if not t['platform'].startswith('youtube'):
        raise ReelError('only YouTube targets upload; Instagram = "mark as published"')
    if not confirm:
        raise ReelError('publishing needs an explicit confirmation (--yes / the confirm dialog)')
    if t['external_id']:
        raise ReelError(f'already uploaded: https://youtu.be/{t["external_id"]}')
    failed = blocking(target_checks(db, target_id))
    if failed:
        raise ReelError('blocked by the pre-publish checks:\n' + '\n'.join(f'  {c.label}: {c.detail}' for c in failed))
    video = ROOT / (t['file'] or '_none_')
    if not t['file'] or not video.is_file():
        raise ReelError(f'no video file for this target ({t["file"] or "set it on the item page"})')
    cfg = db.settings()['youtube']
    need = COST['videos.insert'] + (COST['thumbnails.set'] if t['platform'] == 'youtube_long' else 0) + \
        (COST['playlistItems.insert'] if cfg.get('playlist') else 0)
    if quota_left(db) < need:
        raise ReelError(f'not enough YouTube quota left today ({quota_left(db)} < {need} units); try after midnight PT')
    pkg = db.package(target_id)
    publish_at = schedule_time(schedule) if schedule else None
    resource = video_resource(title=pkg['title'], description=full_description(pkg), tags=pkg.get('tags') or [],
                              category=cfg.get('category') or '27', privacy=privacy or cfg.get('privacy') or 'private',
                              publish_at=publish_at, language=cfg.get('language') or '')
    log(f'uploading {video.name} ({video.stat().st_size / 1e6:.0f} MB) as {resource["status"]["privacyStatus"]}'
        + (f', public at {publish_at}' if publish_at else ''))
    res = yt.upload(video, resource, progress=lambda done, total: log(f'  {done * 100 // total}%'))
    vid = res['id']
    db.update_target(target_id, external_id=vid, url=f'https://youtu.be/{vid}', scheduled_at=publish_at or '')
    log(f'uploaded: https://youtu.be/{vid}')
    thumb = db.chosen_thumbnail(t['item_id'])
    if t['platform'] == 'youtube_long' and thumb:
        yt.set_thumbnail(vid, Path(thumb['path']))
        log('thumbnail set')
    if cfg.get('playlist'):
        yt.add_to_playlist(cfg['playlist'], vid)
        log('added to the playlist')
    if publish_at:
        db.set_status(target_id, 'Scheduled')
    elif resource['status']['privacyStatus'] == 'public':
        db.mark_published(target_id, f'https://youtu.be/{vid}', external_id=vid)
    log('end screen + Test & Compare thumbnails: ' + STUDIO_LINKS['end_screen'].format(id=vid))
    return db.target(target_id)
