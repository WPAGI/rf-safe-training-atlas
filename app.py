#!/usr/bin/env python3
"""Public feedback intake, read-only Atlas lookup (/api/search) and public miss report (/api/misses)
for the RF Safe Training Atlas.

Free-tier Render web service. Comments are stored as JSON files on the
`feedback` branch of WPAGI/rf-safe-training-atlas (not on main, so they
never trigger or enter the static-site build). They are public: GET
/feedback lists them for the atlas pages to display.

Never logs or writes tokens. Never executes comment content.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import search_api

REPO = os.environ.get('GITHUB_REPO', 'WPAGI/rf-safe-training-atlas')
BRANCH = os.environ.get('GITHUB_BRANCH', 'feedback')
ATLAS_ORIGIN = os.environ.get('ATLAS_ORIGIN', 'https://rf-safe-training-atlas.onrender.com').rstrip('/')
# Optional extra origins, comma-separated. Atlas + localhost always allowed.
EXTRA_ORIGINS = [o.strip().rstrip('/') for o in os.environ.get('CORS_ORIGINS', '').split(',') if o.strip()]
MAX_BODY = 25 * 1024
MAX_TEXT = 20 * 1024
MAX_AUTHOR = 80
MAX_PROPOSED = 20 * 1024
RATE_WINDOW = 10 * 60
RATE_MAX = 10  # POSTs per IP per window
CACHE_TTL = 30
HONEYPOT_FIELDS = ('website', 'hp', 'company_url')
KIND_OK = frozenset(('feedback', 'fix', 'bug'))
VERSION_RE = re.compile(r'^(?:v)?\d+(?:\.\d+)*$|^(?:atlas)$', re.I)
RECORD_RE = re.compile(r'^qa-[a-f0-9]{16}$')
PATH_VER_RE = re.compile(r'^[0-9A-Za-z._-]+$')

HELP = """RF Safe Training Atlas — public feedback API
===============================================

No login. Comments are public and appear on the atlas kit and Q&A pages.

Base URL: this service (for example https://rf-safe-atlas-feedback.onrender.com)

POST /feedback
  Content-Type: application/json

  {
    "version": "3.11",          // required (kit version, with or without a leading v)
    "record_id": "qa-...",      // optional; 16 hex digits after qa-; ties a comment to one Q&A
    "author": "ChatGPT",        // optional (80 characters max)
    "kind": "feedback",         // required: feedback | fix | bug
    "text": "Your comments…",   // required
    "proposed_fix": "…"         // optional suggested wording or patch
  }

  Size cap: about 20 KB for text and for proposed_fix; 25 KB for the whole body.
  A honeypot field named "website" may be sent by the HTML form; leave it empty.

  Example:
    curl -sS -X POST https://rf-safe-atlas-feedback.onrender.com/feedback \\
      -H 'Content-Type: application/json' \\
      -d '{"version":"3.11","author":"ChatGPT","kind":"feedback","text":"…"}'

  Success: 201 {"ok":true,"id":"…","version":"3.11","path":"feedback/3.11/….json"}
  Errors:  400 invalid input, 413 too large, 429 too many posts, 503 storage not configured

GET /feedback
  Public list, newest first. Query parameters (all optional):
    version=3.11
    record_id=qa-0123456789abcdef
    kind=feedback|fix|bug
    limit=50          (1–200, default 50)

  Response: {"comments":[...]}  Each comment has id, version, record_id,
  author, kind, text, proposed_fix, created_at.

GET /feedback/help
  This document (text/plain).

GET /
  Short health check.

Comments are stored as JSON files on the GitHub branch "feedback" of
WPAGI/rf-safe-training-atlas, under feedback/<version>/<timestamp>-<id>.json.
That branch is not the static site and is not deployed with the atlas.
"""

_rate_lock = threading.Lock()
_rate = defaultdict(deque)  # ip -> timestamps
_cache_lock = threading.Lock()
_cache = {'at': 0.0, 'comments': []}
_log_lock = threading.Lock()


def _token():
    # Read only when needed. Never print this.
    return (os.environ.get('GITHUB_TOKEN') or os.environ.get('GITHUB_CONTENTS_TOKEN') or '').strip()


def _now():
    # America/New_York is UTC-5 on this date (no DST in late November).
    return datetime.now(timezone(timedelta(hours=-5)))


def _ts_slug(dt=None):
    dt = dt or _now()
    return dt.strftime('%Y%m%dT%H%M%S')


def _iso(dt=None):
    dt = dt or _now()
    return dt.isoformat(timespec='seconds')


def normalize_version(v):
    v = (v or '').strip()
    if v.lower().startswith('v') and VERSION_RE.match(v):
        if re.match(r'^v\d', v, re.I):
            v = v[1:]
    return v


def validate(payload):
    """Return (data, error_message). data is the public record minus id/path/created_at."""
    if not isinstance(payload, dict):
        return None, 'Body must be a JSON object.'
    # Honeypot: caller should treat as success without storing.
    for k in HONEYPOT_FIELDS:
        if str(payload.get(k) or '').strip():
            return {'_honeypot': True}, None
    version = normalize_version(payload.get('version'))
    if not version or not VERSION_RE.match(version) or not PATH_VER_RE.match(version):
        return None, 'version is required and must look like 3.11 (a leading v is ok).'
    kind = str(payload.get('kind') or '').strip().lower()
    if kind not in KIND_OK:
        return None, 'kind must be feedback, fix, or bug.'
    text = payload.get('text')
    if not isinstance(text, str):
        return None, 'text is required.'
    text = text.strip()
    if not text:
        return None, 'text is required.'
    if len(text.encode('utf-8')) > MAX_TEXT:
        return None, 'text is over the 20 KB limit.'
    author = payload.get('author')
    if author is None or author == '':
        author = ''
    elif not isinstance(author, str):
        return None, 'author must be a string.'
    else:
        author = ' '.join(author.strip().split())
        if len(author) > MAX_AUTHOR:
            return None, f'author is over {MAX_AUTHOR} characters.'
    record_id = payload.get('record_id')
    if record_id is None or record_id == '':
        record_id = ''
    elif not isinstance(record_id, str) or not RECORD_RE.match(record_id.strip()):
        return None, 'record_id must look like qa- followed by 16 hex digits.'
    else:
        record_id = record_id.strip()
    proposed = payload.get('proposed_fix')
    if proposed is None or proposed == '':
        proposed = ''
    elif not isinstance(proposed, str):
        return None, 'proposed_fix must be a string.'
    else:
        proposed = proposed.strip()
        if len(proposed.encode('utf-8')) > MAX_PROPOSED:
            return None, 'proposed_fix is over the 20 KB limit.'
    return {
        'version': version,
        'record_id': record_id or None,
        'author': author,
        'kind': kind,
        'text': text,
        'proposed_fix': proposed or None,
    }, None


def client_ip(headers):
    # Render sets X-Forwarded-For; the left-most address is the client.
    xff = headers.get('X-Forwarded-For') or headers.get('X-Real-IP') or ''
    if xff:
        return xff.split(',')[0].strip() or 'unknown'
    return 'unknown'


def rate_ok(ip):
    now = time.time()
    with _rate_lock:
        q = _rate[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_MAX:
            return False
        q.append(now)
        return True


def _gh_headers(auth=False):
    h = {
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'rf-safe-atlas-feedback',
    }
    tok = _token()
    if auth:
        if not tok:
            raise RuntimeError('GITHUB_TOKEN is not set')
        h['Authorization'] = 'Bearer ' + tok
    elif tok:
        h['Authorization'] = 'Bearer ' + tok
    return h


def _gh_request(method, url, body=None, auth=False, timeout=20):
    data = None if body is None else json.dumps(body).encode('utf-8')
    headers = _gh_headers(auth=auth)
    if data is not None:
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw.decode('utf-8')) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read() or b''
        try:
            parsed = json.loads(raw.decode('utf-8')) if raw else {}
        except Exception:
            parsed = {'message': 'GitHub error'}
        return e.code, parsed


def gh_put_comment(record):
    """Write one comment JSON file to the feedback branch. Returns path."""
    cid = record['id']
    version = record['version']
    ts = _ts_slug()
    path = f'feedback/{version}/{ts}-{cid}.json'
    payload = json.dumps(record, ensure_ascii=False, indent=2) + '\n'
    url = f'https://api.github.com/repos/{REPO}/contents/{urllib.parse.quote(path)}'
    status, body = _gh_request('PUT', url, {
        'message': f'feedback {version} {cid}',
        'content': base64.b64encode(payload.encode('utf-8')).decode('ascii'),
        'branch': BRANCH,
    }, auth=True)
    if status in (201, 200):
        return path
    msg = body.get('message') if isinstance(body, dict) else 'write failed'
    raise RuntimeError(f'GitHub write failed ({status}): {msg}')


def gh_list_comments(force=False):
    now = time.time()
    with _cache_lock:
        if not force and _cache['comments'] is not None and now - _cache['at'] < CACHE_TTL:
            return list(_cache['comments'])
    comments = _fetch_all_comments()
    with _cache_lock:
        _cache['at'] = time.time()
        _cache['comments'] = comments
    return list(comments)


def _invalidate_cache():
    with _cache_lock:
        _cache['at'] = 0.0


def _fetch_all_comments():
    url = f'https://api.github.com/repos/{REPO}/git/trees/{urllib.parse.quote(BRANCH)}?recursive=1'
    status, body = _gh_request('GET', url, auth=False)
    if status == 409 or (status == 404 and isinstance(body, dict) and 'Git Repository is empty' in str(body.get('message', ''))):
        return []
    if status == 404:
        return []
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(f'GitHub list failed ({status})')
    out = []
    for item in body.get('tree') or []:
        path = item.get('path') or ''
        if item.get('type') != 'blob':
            continue
        if not path.startswith('feedback/') or not path.endswith('.json'):
            continue
        if path.endswith('/index.json') or path == 'feedback/index.json':
            continue
        sha = item.get('sha')
        rec = _fetch_blob_comment(path, sha)
        if rec:
            out.append(rec)
    out.sort(key=lambda c: c.get('created_at') or '', reverse=True)
    return out


def _fetch_blob_comment(path, sha):
    # Prefer the contents API so this works with or without a token on a public branch.
    url = f'https://api.github.com/repos/{REPO}/contents/{urllib.parse.quote(path)}?ref={urllib.parse.quote(BRANCH)}'
    status, body = _gh_request('GET', url, auth=False)
    if status != 200 or not isinstance(body, dict):
        return None
    try:
        raw = base64.b64decode(body.get('content') or '')
        rec = json.loads(raw.decode('utf-8'))
    except Exception:
        return None
    if not isinstance(rec, dict) or not rec.get('text'):
        return None
    rec.setdefault('id', path.rsplit('-', 1)[-1].replace('.json', ''))
    rec.setdefault('path', path)
    rec.setdefault('version', path.split('/')[1] if path.count('/') >= 2 else '')
    rec.setdefault('kind', 'feedback')
    rec.setdefault('author', '')
    rec.setdefault('record_id', None)
    rec.setdefault('proposed_fix', None)
    rec.setdefault('created_at', '')
    # Only pass through known public fields.
    return {
        'id': str(rec['id'])[:40],
        'version': str(rec.get('version') or ''),
        'record_id': rec.get('record_id') or None,
        'author': str(rec.get('author') or '')[:MAX_AUTHOR],
        'kind': rec['kind'] if rec.get('kind') in KIND_OK else 'feedback',
        'text': str(rec.get('text') or ''),
        'proposed_fix': rec.get('proposed_fix') or None,
        'created_at': str(rec.get('created_at') or ''),
        'path': path,
    }


def filter_comments(comments, version=None, record_id=None, kind=None, limit=50):
    version = normalize_version(version) if version else None
    out = []
    for c in comments:
        if version and normalize_version(c.get('version')) != version:
            continue
        if record_id and (c.get('record_id') or '') != record_id:
            continue
        if kind and c.get('kind') != kind:
            continue
        out.append({k: c[k] for k in ('id', 'version', 'record_id', 'author', 'kind', 'text', 'proposed_fix', 'created_at') if k in c})
        if len(out) >= limit:
            break
    return out


def allowed_origin(origin):
    if not origin:
        return None
    origin = origin.rstrip('/')
    allowed = {ATLAS_ORIGIN, 'http://localhost', 'http://127.0.0.1'}
    for o in EXTRA_ORIGINS:
        allowed.add(o)
    # Also allow localhost with any port
    if origin in allowed or origin.startswith('http://localhost:') or origin.startswith('http://127.0.0.1:'):
        return origin
    # Comments are public; allow the atlas host even with www or trailing differences.
    if origin == ATLAS_ORIGIN:
        return origin
    return None


def cors_headers(origin, methods='GET, POST, OPTIONS'):
    # Browser form on the atlas needs a specific origin (credentials not used).
    # GET is public. If the origin is not the atlas, still allow GET via * for
    # reviewers calling the API from elsewhere; POST from unknown browser
    # origins is also allowed because comments are public and posting has no
    # login — rate limits and the honeypot still apply.
    allow = allowed_origin(origin) or '*'
    return {
        'Access-Control-Allow-Origin': allow,
        'Access-Control-Allow-Methods': methods,
        'Access-Control-Allow-Headers': 'Content-Type',
        'Access-Control-Max-Age': '86400',
        'Vary': 'Origin',
    }


def log(msg):
    # Never include tokens, authorization headers, or env values.
    with _log_lock:
        sys.stderr.write(msg.rstrip() + '\n')
        sys.stderr.flush()


class Handler(BaseHTTPRequestHandler):
    server_version = 'rf-safe-atlas-feedback/1.0'
    sys_version = ''

    def log_message(self, fmt, *args):
        # Request line only, with the query string removed (search questions are never logged),
        # and no client address on /api/ paths.
        line = re.sub(r'\?[^ "]*', '', fmt % args)
        who = '-' if (self.path or '').startswith('/api') else self.address_string()
        log('%s - %s' % (who, line))

    def address_string(self):
        return client_ip(self.headers)

    def _send(self, code, body, content_type='application/json; charset=utf-8', extra=None, cache=None):
        if isinstance(body, (dict, list)):
            raw = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str):
            raw = body.encode('utf-8')
        else:
            raw = body
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        origin = self.headers.get('Origin')
        hdrs = cors_headers(origin)
        if (self.path or '').startswith('/api/'):
            hdrs['Access-Control-Allow-Origin'] = '*'
        for k, v in hdrs.items():
            self.send_header(k, v)
        if cache:
            self.send_header('Cache-Control', cache)
        else:
            self.send_header('Cache-Control', 'no-store')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(raw)

    def _err(self, code, message):
        self._send(code, {'ok': False, 'error': message})

    def do_OPTIONS(self):
        self._send(204, b'')

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        qs = urllib.parse.parse_qs(parsed.query)
        if path in ('/', '/health'):
            self._send(200, {'ok': True, 'service': 'rf-safe-atlas-feedback'}, cache='no-store')
            return
        if path.startswith('/api'):
            self._api_get(path, qs)
            return
        if path == '/feedback/help':
            self._send(200, HELP, content_type='text/plain; charset=utf-8', cache='public, max-age=300')
            return
        if path == '/feedback':
            try:
                limit = int((qs.get('limit') or ['50'])[0])
            except ValueError:
                self._err(400, 'limit must be an integer.')
                return
            limit = max(1, min(limit, 200))
            version = (qs.get('version') or [None])[0]
            record_id = (qs.get('record_id') or [None])[0]
            kind = (qs.get('kind') or [None])[0]
            if version:
                version = normalize_version(version)
                if not VERSION_RE.match(version):
                    self._err(400, 'version must look like 3.11.')
                    return
            if record_id and not RECORD_RE.match(record_id):
                self._err(400, 'record_id must look like qa- followed by 16 hex digits.')
                return
            if kind and kind not in KIND_OK:
                self._err(400, 'kind must be feedback, fix, or bug.')
                return
            try:
                comments = gh_list_comments()
            except Exception as e:
                log('list failed: %s' % type(e).__name__)
                self._err(502, 'Could not read comments right now.')
                return
            self._send(200, {'comments': filter_comments(comments, version, record_id, kind, limit)}, cache='public, max-age=15')
            return
        self._err(404, 'Not found. See GET /feedback/help.')

    def _api_get(self, path, qs):
        if path in ('/api', '/api/help', '/api/search/help'):
            self._send(200, search_api.SEARCH_HELP, content_type='text/plain; charset=utf-8', cache='public, max-age=300')
            return
        if path == '/api/health':
            idx = SEARCH.index
            self._send(200, {'ok': True, 'search_ready': idx is not None, 'loading': SEARCH.loading, 'build': SEARCH.build,
                             'passages': idx.N if idx else 0, 'semantic': bool(idx is not None and idx.lsa is not None),
                             'misses_loaded': MISSES.loaded, 'misses_storage': bool(_token())})
            return
        if path == '/api/misses':
            rows = MISSES.snapshot()
            self._send(200, {'ok': True, 'updated_at': MISSES.updated_at, 'topics': rows,
                             'totals': {k: sum(r['counts'][k] for r in rows) for k in search_api.MISS_KINDS},
                             'privacy': 'Sanitized topics only (concept tags). No question text, IP addresses or personal details are stored.'},
                       cache='public, max-age=15')
            return
        if path == '/api/search':
            q = (qs.get('q') or [''])[0].strip()
            if not q:
                self._err(400, 'q is required, for example /api/search?q=is+5G+safe. See /api/help.')
                return
            if len(q) > 500:
                q = q[:500]
            try:
                k = max(1, min(int((qs.get('k') or ['8'])[0]), 25))
            except ValueError:
                self._err(400, 'k must be an integer from 1 to 25.')
                return
            dolog = (qs.get('log') or ['1'])[0] not in ('0', 'false', 'no')
            SEARCH.maybe_reload()
            idx = SEARCH.index
            if idx is None:
                if not SEARCH.loading:
                    SEARCH.start()
                self._send(503, {'ok': False, 'error': 'The search index is loading (free-tier wake-up). Retry in about 20 seconds.', 'retry_after': 20},
                           extra={'Retry-After': '20'})
                return
            try:
                res = idx.search(q, k=k)
            except Exception as e:
                log('search failed: %s' % type(e).__name__)
                self._err(500, 'Search failed.')
                return
            status = res['coverage']['status']
            res['miss_recorded'] = False
            if dolog and status in ('none', 'weak', 'partial') and MISSES.rate_ok(client_ip(self.headers)):
                MISSES.record(res['miss_topic'], status)
                res['miss_recorded'] = True
            res.update({'ok': True, 'atlas': ATLAS_ORIGIN, 'atlas_build': SEARCH.build, 'help': '/api/help'})
            self._send(200, res, cache='no-store')
            return
        self._err(404, 'Not found. See GET /api/help.')

    def _api_post(self, path):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            self._err(400, 'Missing or invalid Content-Length.')
            return
        if length > 2048:
            self._err(413, 'Body too large.')
            return
        raw = self.rfile.read(length) if length else b''
        try:
            payload = json.loads(raw.decode('utf-8')) if raw else {}
        except Exception:
            self._err(400, 'Body must be JSON.')
            return
        if path == '/api/search' and isinstance(payload, dict):
            # POST keeps the question out of URLs and request logs; same response as GET.
            qs = {'q': [str(payload.get('q') or '')], 'k': [str(payload.get('k') or '8')], 'log': [str(payload.get('log', '1'))]}
            self._api_get('/api/search', qs)
            return
        if path != '/api/miss' or not isinstance(payload, dict):
            self._err(404, 'Not found. POST /api/miss or see GET /api/help.')
            return
        idx = SEARCH.index
        if idx is None:
            self._err(503, 'The search index is loading. Retry in about 20 seconds.')
            return
        topic = search_api.topic_from_key(idx, str(payload.get('topic') or ''))
        if topic is None:
            self._err(400, 'topic must be a miss_topic.key returned by /api/search.')
            return
        if not MISSES.rate_ok(client_ip(self.headers)):
            self._err(429, 'Too many reports from this address. Please wait a few minutes.')
            return
        MISSES.record(topic, 'flagged')
        self._send(201, {'ok': True, 'topic': topic['label']})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        if path.startswith('/api/'):
            self._api_post(path)
            return
        if path != '/feedback':
            self._err(404, 'Not found. POST /feedback or see GET /feedback/help.')
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            self._err(400, 'Missing or invalid Content-Length.')
            return
        if length > MAX_BODY:
            self._err(413, 'Body is over the 25 KB limit.')
            return
        raw = self.rfile.read(length) if length else b''
        if len(raw) > MAX_BODY:
            self._err(413, 'Body is over the 25 KB limit.')
            return
        ip = client_ip(self.headers)
        if not rate_ok(ip):
            self._err(429, 'Too many comments from this address. Please wait a few minutes.')
            return
        try:
            payload = json.loads(raw.decode('utf-8')) if raw else None
        except Exception:
            self._err(400, 'Body must be JSON.')
            return
        data, err = validate(payload)
        if err:
            self._err(400, err)
            return
        if data.get('_honeypot'):
            # Pretend success; do not store.
            fake = secrets.token_hex(4)
            self._send(201, {'ok': True, 'id': fake})
            return
        if not _token():
            self._err(503, 'Storage is not configured yet (missing GITHUB_TOKEN).')
            return
        cid = secrets.token_hex(4)
        record = {
            'id': cid,
            'version': data['version'],
            'record_id': data['record_id'],
            'author': data['author'],
            'kind': data['kind'],
            'text': data['text'],
            'proposed_fix': data['proposed_fix'],
            'created_at': _iso(),
        }
        try:
            path_written = gh_put_comment(record)
        except RuntimeError as e:
            log('write failed: %s' % type(e).__name__)
            self._err(502, 'Could not save the comment right now.')
            return
        except Exception:
            log('write failed: unexpected')
            self._err(502, 'Could not save the comment right now.')
            return
        record['path'] = path_written
        _invalidate_cache()
        with _cache_lock:
            existing = _cache.get('comments') or []
            _cache['comments'] = [record] + existing
            _cache['at'] = time.time()
        self._send(201, {
            'ok': True,
            'id': cid,
            'version': record['version'],
            'path': path_written,
            'created_at': record['created_at'],
        })


SEARCH = search_api.SearchState(ATLAS_ORIGIN, log)
MISSES = search_api.MissStore(_gh_request, REPO, BRANCH, _token, log)


def main():
    port = int(os.environ.get('PORT', '10000'))
    SEARCH.start()
    MISSES.start()
    search_api.install_sigterm(MISSES, log)
    server = ThreadingHTTPServer(('0.0.0.0', port), Handler)
    log('listening on 0.0.0.0:%s' % port)
    server.serve_forever()


if __name__ == '__main__':
    main()
