"""Atlas lookup (read-only search) and the public miss report, mounted inside the feedback service.

* The search index is loaded from the live static Atlas (ATLAS_ORIGIN/data/search/*), so every Atlas
  release updates search without redeploying this service (checked every 10 minutes).
* Misses are stored as sanitized topic counts only (concept tags such as "5G and millimeter waves + Children"),
  never the reader's words, IP address or anything personal. They persist in misses/topics.json on the
  repo's `feedback` branch (not the static site's `main`), so a redeploy or a free-tier spin-down does not wipe them.
"""
from __future__ import annotations

import base64
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta

import atlas_search as S

MISS_PATH = 'misses/topics.json'
MISS_KINDS = ('none', 'weak', 'partial', 'flagged')
RELOAD_EVERY = 600
FLUSH_EVERY = 15
MISS_RATE_MAX = 30        # recorded misses per client per window (memory only, never stored)
MISS_RATE_WINDOW = 600

SEARCH_HELP = """RF Safe Training Atlas: read-only lookup API
=============================================

GET /api/search?q=<plain-English question>[&k=8][&log=0]

Searches the public Atlas (active train, validation and preference-pair Q&As; never the held-out or blind evals)
by concept map, keyword (BM25) and meaning (LSA), then follows the strongest card links.

Response (JSON):
  passages[]        ranked Q&As: id, url (stable Copy-link URL /qa/?id=...), question, snippet, topic, concepts,
                    connection_codes, pmids, source_labels, score, matched_by (keyword | meaning | concept)
  cards[]           topic / concept / connection / study cards: id, type, label, url, summary, covers, why, and
                    links kept apart: builds_on, built_on_by, shared_study, concepts
  matched_concepts  concept tags the question mapped to (how: tag | alias | similar)
  coverage          status: full | partial | weak | none; answered[]; unanswered[] (part + reason); note
  miss_topic        the sanitized topic used on the public miss report (concept tags only)
  exact             record IDs and PMIDs / study titles matched exactly (these rank first)

Parameters: q (required, up to 500 characters), k (1-25, default 8), log=0 to skip the miss report
(use it for tests and reruns).

Weak, partial and zero-result searches add one count to a sanitized topic on the public miss report.
Only concept tags are kept, never the question text, IP address or personal details.

POST /api/miss      {"topic":"<miss_topic.key>"}   reader says "this missed" (adds a 'flagged' count)
GET  /api/misses    public miss report: topics with counts (none, weak, partial, flagged), first and last day seen
GET  /api/health    index status

Cite results with the passage url (https://rf-safe-training-atlas.onrender.com/qa/?id=qa-...) and its
source_labels. Say what coverage.unanswered lists; do not fill it in from elsewhere as if the Atlas said it.
"""


def _today():
    return datetime.now(timezone(timedelta(hours=-5))).strftime('%Y-%m-%d')


class SearchState:
    def __init__(self, origin, log):
        self.origin = origin.rstrip('/')
        self.log = log
        self.index = None
        self.build = None
        self.loading = False
        self.error = None
        self.loaded_at = 0.0
        self.checked_at = 0.0
        self.lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        if self.loading:
            return
        self.loading = True
        try:
            t = time.time()
            idx = S.AtlasIndex.from_url(self.origin)
            with self.lock:
                self.index = idx
                self.build = idx.meta.get('build')
                self.loaded_at = time.time()
                self.error = None
            self.log('search index loaded: build %s, %d passages, %.1fs' % (self.build, idx.N, time.time() - t))
        except Exception as e:
            self.error = type(e).__name__
            self.log('search index load failed: %s' % type(e).__name__)
        finally:
            self.loading = False
            self.checked_at = time.time()

    def maybe_reload(self):
        if self.loading or time.time() - self.checked_at < RELOAD_EVERY:
            return
        self.checked_at = time.time()
        def check():
            try:
                import urllib.request
                req = urllib.request.Request(self.origin + '/data/search/meta.json', headers={'User-Agent': 'rf-safe-atlas-search'})
                with urllib.request.urlopen(req, timeout=30) as r:
                    b = json.loads(r.read()).get('build')
                if b and b != self.build:
                    self._load()
            except Exception as e:
                self.log('search reload check failed: %s' % type(e).__name__)
        threading.Thread(target=check, daemon=True).start()


class MissStore:
    """Sanitized miss counts, persisted to the feedback branch through the GitHub contents API."""

    def __init__(self, gh_request, repo, branch, token_fn, log):
        self.gh = gh_request
        self.repo = repo
        self.branch = branch
        self.token_fn = token_fn
        self.log = log
        self.base = {}
        self.delta = {}
        self.loaded = False
        self.lock = threading.Lock()
        self.flush_lock = threading.Lock()
        self.updated_at = None
        self._rate = defaultdict(deque)

    def _url(self, ref=True):
        u = f'https://api.github.com/repos/{self.repo}/contents/{MISS_PATH}'
        return u + (f'?ref={urllib.parse.quote(self.branch)}' if ref else '')

    def _fetch(self):
        status, body = self.gh('GET', self._url(), auth=bool(self.token_fn()))
        if status == 404:
            return {'schema': 1, 'topics': {}}, None
        if status != 200:
            raise RuntimeError('read %s' % status)
        data = json.loads(base64.b64decode(body.get('content', '')).decode('utf-8') or '{}')
        data.setdefault('topics', {})
        return data, body.get('sha')

    def load(self):
        try:
            data, _sha = self._fetch()
            with self.lock:
                self.base = data.get('topics', {})
                self.updated_at = data.get('updated_at')
                self.loaded = True
        except Exception as e:
            self.log('miss store load failed: %s' % type(e).__name__)

    def start(self):
        threading.Thread(target=self.load, daemon=True).start()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            time.sleep(FLUSH_EVERY)
            try:
                self.flush()
            except Exception as e:
                self.log('miss flush failed: %s' % type(e).__name__)

    def rate_ok(self, client):
        now = time.time()
        with self.lock:
            q = self._rate[client]
            while q and now - q[0] > MISS_RATE_WINDOW:
                q.popleft()
            if len(q) >= MISS_RATE_MAX:
                return False
            q.append(now)
            if len(self._rate) > 5000:
                self._rate.clear()
            return True

    def record(self, topic, kind):
        if kind not in MISS_KINDS or not topic or not topic.get('key'):
            return
        day = _today()
        with self.lock:
            t = self.delta.setdefault(topic['key'], {'label': topic['label'], 'concepts': topic.get('concepts', []),
                                                     'counts': {}, 'first_seen': day, 'last_seen': day})
            t['counts'][kind] = t['counts'].get(kind, 0) + 1
            t['last_seen'] = day

    @staticmethod
    def _merge(base, delta):
        out = json.loads(json.dumps(base))
        for k, d in delta.items():
            t = out.setdefault(k, {'label': d['label'], 'concepts': d['concepts'], 'counts': {}, 'first_seen': d['first_seen'], 'last_seen': d['last_seen']})
            t['label'] = d['label']
            t['concepts'] = d['concepts']
            for kind, n in d['counts'].items():
                t['counts'][kind] = t['counts'].get(kind, 0) + n
            t['first_seen'] = min(t.get('first_seen') or d['first_seen'], d['first_seen'])
            t['last_seen'] = max(t.get('last_seen') or d['last_seen'], d['last_seen'])
        return out

    def snapshot(self):
        with self.lock:
            topics = self._merge(self.base, self.delta)
        rows = []
        for k, t in topics.items():
            c = {kind: int(t.get('counts', {}).get(kind, 0)) for kind in MISS_KINDS}
            rows.append({'key': k, 'label': t.get('label', ''), 'concepts': t.get('concepts', []), 'counts': c, 'total': sum(c.values()),
                         'first_seen': t.get('first_seen'), 'last_seen': t.get('last_seen')})
        rows.sort(key=lambda r: (-r['total'], r['label']))
        return rows

    def flush(self):
        if not self.token_fn():
            return False
        with self.flush_lock:
            with self.lock:
                if not self.delta:
                    return True
                pending = self.delta
                self.delta = {}
            try:
                for _attempt in range(3):
                    data, sha = self._fetch()
                    merged = self._merge(data.get('topics', {}), pending)
                    doc = {'schema': 1,
                           'note': 'Public miss report for the RF Safe Training Atlas search. Sanitized topics only: concept tags, '
                                   'counts and the day first/last seen. No question text, IP addresses or personal details are stored.',
                           'updated_at': datetime.now(timezone(timedelta(hours=-5))).isoformat(timespec='seconds'),
                           'topics': merged}
                    body = {'message': 'misses: %d topic update(s)' % len(pending),
                            'content': base64.b64encode((json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')).decode('ascii'),
                            'branch': self.branch}
                    if sha:
                        body['sha'] = sha
                    status, _resp = self.gh('PUT', self._url(ref=False), body, auth=True)
                    if status in (200, 201):
                        with self.lock:
                            self.base = merged
                            self.updated_at = doc['updated_at']
                            self.loaded = True
                        return True
                    if status not in (409, 422):
                        raise RuntimeError('write %s' % status)
                raise RuntimeError('write conflict')
            except Exception:
                with self.lock:
                    for k, d in pending.items():
                        cur = self.delta.get(k)
                        self.delta[k] = d if cur is None else self._merge({k: d}, {k: cur})[k]
                raise


def install_sigterm(store, log):
    def handler(signum, frame):
        try:
            store.flush()
        except Exception as e:
            log('final miss flush failed: %s' % type(e).__name__)
        sys.exit(0)
    try:
        signal.signal(signal.SIGTERM, handler)
    except Exception:
        pass


def topic_from_key(index, key):
    key = (key or '').strip()[:200]
    if key == 'unmapped':
        return index.miss_topic([], [])
    near = key.startswith('near:')
    ids = key[5:].split('+') if near else key.split('+')
    if not ids or any(i not in index.concepts for i in ids):
        return None
    ids = sorted(set(ids))[:4]
    if near:
        return {'key': 'near:' + '+'.join(ids), 'label': 'Near ' + ' + '.join(index.concepts[c]['label'] for c in ids), 'concepts': ids, 'basis': 'nearest concepts'}
    return index.topic_from_concepts(ids)
