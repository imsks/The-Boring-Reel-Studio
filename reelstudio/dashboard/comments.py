"""YouTube comments: reply drafts by the agent, Approve & post / Edit / Skip, and auto-posting of *simple* replies.

A comment is simple only when the rules say it is short praise or thanks: <= 20 words, no question mark, no link, no
@mention, no negative or abusive word, nothing spam-like. Rules first; when they cannot tell ("maybe": passes every
hard rule but has no praise word), the agent's own "simple" flag breaks the tie. Simple replies are posted by
themselves only with Autopilot ON and Settings "comment_replies" = auto_simple; each one is kept as "auto-replied"
with Undo (deletes the reply on YouTube). Everything else waits for the user's Approve.
"""
from __future__ import annotations

import html
import re
import time
from collections.abc import Callable

from ..studio import ReelError
from .agent import extract_json
from .db import DB

MAX_WORDS = 20
URL = re.compile(r'https?://|www\.|\b[\w-]+\.(com|in|net|org|io|co|ly|me|gg|xyz|link)\b', re.I)
NEGATIVE = re.compile(
    r"\b(bad|worst|hate|hated|fake|scam|fraud|boring|useless|wrong|disagree|stupid|idiot|dumb|trash|garbage|waste|"
    r"cringe|clickbait|misleading|liar|lie|lies|sucks?|terrible|awful|poor|annoying|unsubscribe|dislike|not|no|never|"
    r"don'?t|doesn'?t|didn'?t|isn'?t|wasn'?t|can'?t|won'?t|but|however|bakwas|bekar|faltu|chutiya|bc|mc|wtf|f+u+c+k\w*|"
    r"shit\w*|damn)\b", re.I)
SPAM = re.compile(r'(subscribe|sub4sub|my channel|check out|whats ?app|telegram|crypto|bitcoin|invest|earn|giveaway|'
                  r'dm me|promo|click|follow me|\d{7,})', re.I)
PRAISE = re.compile(
    r"(\b(thanks?|thank you|thx|ty|great|awesome|amazing|love[ds]?|loving|helpful|nice|best|superb|brilliant|excellent|"
    r"fantastic|wow|beautiful|inspiring|inspired|insightful|informative|useful|valuable|gem|legend|goat|respect|"
    r"well explained|keep it up|keep going|good (video|content|one|work|job|stuff)|mast|badhiya|zabardast|shukriya|"
    r"dhanyavad|kamaal|bahut (accha|achha|badhiya))\b|[\U0001F525\u2764\U0001F44F\U0001F64F\U0001F4AF\U0001F44D\U0001F60D"
    r"\U0001F929\U0001F64C\u2665])", re.I)


def clean(text: str) -> str:
    """YouTube's textDisplay is HTML: tags out, entities decoded."""
    return html.unescape(re.sub(r'<br\s*/?>', ' ', re.sub(r'<(?!br)[^>]+>', '', text or ''))).strip()


def classify(text: str) -> tuple[str, str]:
    """('simple' | 'maybe' | 'no', why)."""
    t = clean(text)
    if not t:
        return 'no', 'empty'
    if len(t.split()) > MAX_WORDS:
        return 'no', f'longer than {MAX_WORDS} words'
    if '?' in t or '？' in t:
        return 'no', 'a question'
    if URL.search(t):
        return 'no', 'has a link'
    if '@' in t:
        return 'no', 'mentions someone'
    if NEGATIVE.search(t):
        return 'no', 'negative or critical words'
    if SPAM.search(t):
        return 'no', 'looks like spam'
    letters = re.sub(r'\W', '', t)
    if len(letters) > 6 and letters.isupper():
        return 'no', 'shouting'
    if re.search(r'(.)\1{6,}', t):
        return 'no', 'repeated characters'
    if PRAISE.search(t):
        return 'simple', 'short praise/thanks'
    return 'maybe', 'short, no praise word: the agent decides'


def is_simple(text: str, agent_says: bool | None) -> bool:
    rule, _ = classify(text)
    return rule == 'simple' or (rule == 'maybe' and agent_says is True)


def store_threads(db: DB, threads: list[dict], channel_id: str) -> int:
    """commentThreads -> the comments table: new unanswered ones in, ones answered elsewhere marked."""
    new = 0
    for th in threads:
        s = th['snippet']
        top = s['topLevelComment']
        ts = top['snippet']
        if (ts.get('authorChannelId') or {}).get('value') == channel_id:
            continue
        cid = top['id']
        known = db.one('SELECT status FROM comments WHERE id = ?', [cid])
        if s.get('totalReplyCount', 0) and (not known or known['status'] in ('new', 'draft')):
            if known:
                db.update_comment(cid, status='answered')
            continue
        if not known:
            db.upsert_comment({'id': cid, 'video_id': s.get('videoId', ''), 'author': ts.get('authorDisplayName', ''),
                               'text': clean(ts.get('textOriginal') or ts.get('textDisplay', '')),
                               'published_at': ts.get('publishedAt', '')})
            v = db.video(s.get('videoId', '')) or {}
            if v.get('title'):
                db.update_comment(cid, video_title=v['title'])
            db.update_comment(cid, rule=classify(ts.get('textOriginal') or ts.get('textDisplay', ''))[0])
            new += 1
    return new


def auto_post_allowed(db: DB) -> bool:
    s = db.settings()
    return bool(s['autopilot']) and s['comment_replies'] == 'auto_simple'


def apply_drafts(db: DB, job: dict, post: Callable[[str, str], str] | None = None, log=print) -> dict:
    """An agent reply-draft job -> drafts on the comments; simple ones posted when allowed and `post` is given."""
    data = job.get('result') or extract_json(job.get('draft') or '') or {}
    drafted = posted = 0
    for r in data.get('replies') or []:
        cid, text = str(r.get('id') or ''), str(r.get('reply') or '').strip()
        c = db.one('SELECT * FROM comments WHERE id = ?', [cid])
        if not c or not text or c['status'] not in ('new', 'draft'):
            continue
        agent_simple = r.get('simple') is True
        db.update_comment(cid, draft=text, status='draft', agent_simple=int(agent_simple))
        drafted += 1
        if post and auto_post_allowed(db) and is_simple(c['text'], agent_simple):
            try:
                reply_id = post(cid, text)
            except ReelError as e:
                db.update_comment(cid, note=f'auto-reply failed: {e}')
                continue
            db.update_comment(cid, status='posted', auto=1, reply_id=reply_id, posted_at=time.time(), note='auto-replied')
            log(f'auto-replied to comment {cid} ("{c["text"][:60]}"): {text[:80]}')
            posted += 1
    return {'drafted': drafted, 'auto_posted': posted}


def post_reply(db: DB, yt, comment_id: str, text: str) -> dict:
    c = db.comment(comment_id)
    if c['status'] == 'posted':
        raise ReelError('already replied')
    text = (text or '').strip()
    if not text:
        raise ReelError('the reply is empty')
    reply_id = yt.reply(comment_id, text)
    return db.update_comment(comment_id, status='posted', draft=text, reply_id=reply_id, posted_at=time.time(), auto=0,
                             note='')


def undo(db: DB, yt, comment_id: str) -> dict:
    c = db.comment(comment_id)
    if c['status'] != 'posted' or not c['reply_id']:
        raise ReelError('nothing to undo')
    yt.delete_comment(c['reply_id'])
    return db.update_comment(comment_id, status='draft', reply_id='', auto=0, posted_at=None, note='reply deleted (undo)')
