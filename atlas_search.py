"""RF Safe Training Atlas search core: one implementation shared by the build (tools/build_search.py)
and the public read-only lookup service (/api/search on rf-safe-atlas-feedback.onrender.com).

Search the map and the text together:
  * the full plain-English question is mapped to existing concept tags (taxonomy regexes, plain-English
    aliases, and "similar wording" via LSA nearness to each concept's centroid);
  * passages (public Q&As only) are searched by keyword (BM25) and by meaning (LSA, a local 96-dim
    latent semantic space fitted on the Atlas itself; no paid API, no GPU);
  * exact record IDs, PMIDs and study titles come first;
  * the lists are merged (reciprocal-rank fusion) and re-ranked against the full question
    (concept coverage, question-term coverage, question similarity);
  * cards (topic, concept, connection, study) are chosen to cover the question's concepts together,
    then the strongest links fill any gaps. Shared-study links and builds-on links are kept separate.
The response names what the Atlas could not answer (coverage.unanswered).

Stdlib + numpy. Without numpy it falls back to keyword + concept search only.
"""
from __future__ import annotations

import collections
import json
import math
import os
import re
import urllib.parse
import urllib.request

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

ATLAS = 'https://rf-safe-training-atlas.onrender.com'

STOP = set("""a about above after again against all am an and any are aren as at be because been before being below between both
but by can cannot could did do does doing don down during each few for from further had has have having he her here hers herself
him himself his how i if in into is isn it its itself just let me more most my myself no nor not now of off on once only or other
ought our ours ourselves out over own same she should so some such than that the their theirs them themselves then there these they
this those through to too under until up very was we were what when where which while who whom why will with would you your yours
yourself yourselves also really much many get got tell explain say says said use using used way thing things like know want need
make whats s t ll ve re d m doesn didn isn wasn aren don won wouldn shouldn couldn""".split())
# Words that carry no topic of their own in this corpus (they are in almost every passage).
GENERIC = set("""safe safety danger dangerous harm harmful health healthy risk risks effect effects study studies research phone phones
cell cellphone cellphones radiation rf emf emfs wireless mobile true really bad good cause causes caused link linked proof evidence
question answer rf safe atlas exposure exposed people person body human humans thing anything something work works long term
connect connects connected connection relate related relationship fit together affect affects affected impact mean means meaning happen
happens difference versus vs role explain explained level levels kind kinds type types worry worried worrying concern concerned
concerns care okay ok fine real actually still hurt hurts risky""".split())
DEFINE = re.compile(r"^\s*(what\s+(exactly\s+)?(is|are|was)\b|what's\b|whats\b|define\b|definition of\b|meaning of\b|what does .{1,40} (mean|stand for))", re.I)
LOOKUP_CATS = ('sar_tool', 'sar_compare', 'sar_eu_tool', 'sar_route', 'sar_single')

_TOK = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")


def stem(w: str) -> str:
    if len(w) <= 3 or w[0].isdigit():
        return w
    if w.endswith('ies') and len(w) > 4:
        return w[:-3] + 'y'
    if w.endswith('sses'):
        return w[:-2]
    if w.endswith('ing') and len(w) > 5:
        return w[:-3]
    if w.endswith('ed') and len(w) > 4 and not w.endswith('eed'):
        return w[:-2]
    if w.endswith('es') and len(w) > 4 and w[-3] in 'sxz':
        return w[:-2]
    if w.endswith('s') and not w.endswith(('ss', 'us', 'is')):
        return w[:-1]
    return w


def tokens(text: str):
    out = []
    for w in _TOK.findall((text or '').lower()):
        if w in STOP:
            continue
        if len(w) == 1 and not w.isdigit():
            continue
        out.append(stem(w))
    return out


def norm_phrase(s: str) -> str:
    return ' ' + re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip() + ' '


def norm_q(s: str) -> str:
    return re.sub(r'[^a-z0-9 ]', '', re.sub(r'\s+', ' ', (s or '').lower())).strip()


# ---------------------------------------------------------------- postings (shared by build and serve)

def doc_text(p):
    # Question counted twice: a passage whose question matches the reader's question is the best match.
    return (p.get('q') or '') + ' \n ' + (p.get('q') or '') + ' \n ' + (p.get('a') or '')


def build_postings(passages):
    """Return (vocab dict term->tid, docs list-of-arrays, tfs list-of-arrays, dl array)."""
    vocab = {}
    docs = []
    tfs = []
    dl = []
    for d, p in enumerate(passages):
        c = collections.Counter(tokens(doc_text(p)))
        dl.append(sum(c.values()))
        for t, n in c.items():
            tid = vocab.get(t)
            if tid is None:
                tid = vocab[t] = len(docs)
                docs.append([])
                tfs.append([])
            docs[tid].append(d)
            tfs[tid].append(n)
    if np is not None:
        docs = [np.asarray(x, dtype=np.int32) for x in docs]
        tfs = [np.asarray(x, dtype=np.float32) for x in tfs]
        dl = np.asarray(dl, dtype=np.float32)
    return vocab, docs, tfs, dl


def _xm(docs, ws, M, N):
    out = np.zeros((N, M.shape[1]), dtype=np.float32)
    for j in range(len(docs)):
        out[docs[j]] += ws[j][:, None] * M[j]
    return out


def _xtm(docs, ws, Y):
    out = np.zeros((len(docs), Y.shape[1]), dtype=np.float32)
    for j in range(len(docs)):
        out[j] = ws[j] @ Y[docs[j]]
    return out


def fit_lsa(passages, k=96, max_terms=40000, seed=7):
    """Fit a latent semantic basis on the Atlas passages. Returns (terms, idf list, V float32 [T,k])."""
    vocab, docs, tfs, dl = build_postings(passages)
    N = len(passages)
    inv = {i: t for t, i in vocab.items()}
    cand = [(len(docs[i]), i) for i in range(len(docs)) if 3 <= len(docs[i]) <= 0.5 * N]
    cand.sort(key=lambda x: (-x[0], inv[x[1]]))
    keep = [i for _, i in cand[:max_terms]]
    terms = [inv[i] for i in keep]
    idf = [math.log((N + 1) / (len(docs[i]) + 1)) + 1.0 for i in keep]
    D = [docs[i] for i in keep]
    W = [(1.0 + np.log(tfs[i])) * idf[j] for j, i in enumerate(keep)]
    # row-normalise the doc-term matrix
    norm2 = np.zeros(N, dtype=np.float64)
    for j in range(len(D)):
        np.add.at(norm2, D[j], W[j].astype(np.float64) ** 2)
    rn = (1.0 / np.sqrt(np.maximum(norm2, 1e-12))).astype(np.float32)
    W = [W[j] * rn[D[j]] for j in range(len(D))]
    rng = np.random.default_rng(seed)
    l = k + 12
    Y = _xm(D, W, rng.standard_normal((len(D), l)).astype(np.float32), N)
    for _ in range(3):
        Q, _r = np.linalg.qr(Y)
        Z, _r = np.linalg.qr(_xtm(D, W, Q))
        Y = _xm(D, W, Z, N)
    Q, _r = np.linalg.qr(Y)
    Bt = _xtm(D, W, Q)                     # T x l  (= X^T Q)
    _u, s, vt = np.linalg.svd(Bt.T, full_matrices=False)
    V = vt[:k].T.astype(np.float32)        # T x k
    return terms, idf, V


# ---------------------------------------------------------------- index

class AtlasIndex:
    def __init__(self, meta, passages, lsa_terms=None, lsa_idf=None, lsa_V=None, base=ATLAS):
        self.meta = meta
        self.base = (base or ATLAS).rstrip('/')
        self.P = passages
        self.N = len(passages)
        self.id2d = {p['id']: d for d, p in enumerate(passages)}
        self.vocab, self.docs, self.tfs, self.dl = build_postings(passages)
        self.avgdl = float(sum(self.dl)) / max(1, self.N)
        self.df = [len(x) for x in self.docs]
        # concepts
        self.concepts = {}
        for c in meta['concepts']:
            flags = 0 if c.get('case') else re.I
            self.concepts[c['id']] = {
                'id': c['id'], 'label': c['label'], 'topic': c['topic'],
                'rx': re.compile(c.get('qrx') or c['rx'], flags) if (c.get('qrx') or c['rx']) not in ('$^',) else None,
                'aliases': [norm_phrase(a) for a in c.get('aliases', [])],
            }
        self.concept_docs = collections.defaultdict(set)
        for d, p in enumerate(passages):
            for c in p.get('c', []):
                self.concept_docs[c].add(d)
        self.pmid_docs = collections.defaultdict(list)
        for d, p in enumerate(passages):
            for pm in p.get('p', []):
                self.pmid_docs[pm].append(d)
        self.cards = {c['id']: c for c in meta['cards']}
        self.adj = collections.defaultdict(list)  # node -> [(other, kind, w)]
        for e in meta['edges']:
            self.adj[e['a']].append((e['b'], e['kind'], e['w']))
            self.adj[e['b']].append((e['a'], e['kind'], e['w']))
        self.sources = meta.get('sources', {})
        self._src_tok = {pm: set(tokens(s.get('title', ''))) for pm, s in self.sources.items()}
        # LSA
        self.lsa = None
        if np is not None and lsa_terms is not None and lsa_V is not None:
            self.lsa_vocab = {t: j for j, t in enumerate(lsa_terms)}
            self.lsa_idf = np.asarray(lsa_idf, dtype=np.float32)
            self.lsa_V = np.asarray(lsa_V, dtype=np.float32)
            k = self.lsa_V.shape[1]
            dv = np.zeros((self.N, k), dtype=np.float32)
            for t, tid in self.vocab.items():
                j = self.lsa_vocab.get(t)
                if j is None:
                    continue
                w = (1.0 + np.log(self.tfs[tid])) * self.lsa_idf[j]
                dv[self.docs[tid]] += w[:, None] * self.lsa_V[j]
            dv /= np.maximum(np.linalg.norm(dv, axis=1, keepdims=True), 1e-9)
            self.lsa = dv
            cents = {}
            for cid, ds in self.concept_docs.items():
                if len(ds) >= 3 and cid in self.concepts:
                    v = dv[sorted(ds)].mean(axis=0)
                    n = np.linalg.norm(v)
                    if n > 0:
                        cents[cid] = v / n
            self.cent_ids = sorted(cents)
            self.cent = np.stack([cents[c] for c in self.cent_ids]) if cents else None

    # ---------------- loading
    @classmethod
    def from_dir(cls, d, base=ATLAS):
        meta = json.load(open(os.path.join(d, 'meta.json')))
        P = [json.loads(l) for l in open(os.path.join(d, 'passages.jsonl'), encoding='utf-8') if l.strip()]
        terms = idf = V = None
        if np is not None and os.path.exists(os.path.join(d, 'lsa_vocab.json')):
            lv = json.load(open(os.path.join(d, 'lsa_vocab.json')))
            terms, idf = lv['terms'], lv['idf']
            V = np.frombuffer(open(os.path.join(d, 'lsa_terms.f16'), 'rb').read(), dtype=np.float16).reshape(len(terms), lv['k'])
        return cls(meta, P, terms, idf, V, base=base)

    @classmethod
    def from_url(cls, base=ATLAS, timeout=60):
        def get(path):
            req = urllib.request.Request(base.rstrip('/') + path, headers={'User-Agent': 'rf-safe-atlas-search', 'Accept-Encoding': 'identity'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        meta = json.loads(get('/data/search/meta.json'))
        bid = meta.get('build', '')
        P = [json.loads(l) for l in get('/data/search/passages.jsonl?v=' + bid).decode('utf-8').splitlines() if l.strip()]
        terms = idf = V = None
        if np is not None and meta.get('lsa'):
            lv = json.loads(get('/data/search/lsa_vocab.json?v=' + meta['lsa']['fit']))
            terms, idf = lv['terms'], lv['idf']
            V = np.frombuffer(get('/data/search/lsa_terms.f16?v=' + meta['lsa']['fit']), dtype=np.float16).reshape(len(terms), lv['k'])
        return cls(meta, P, terms, idf, V, base=base)

    # ---------------- helpers
    def url_for(self, card_id):
        if card_id.startswith('t:'):
            return f"{self.base}/?topic={card_id[2:]}#details"
        if card_id.startswith('qa-'):
            return f"{self.base}/qa/?id={card_id}"
        return f"{self.base}/?node={urllib.parse.quote(card_id, safe='')}#details"

    def _bm25(self, qterms, k1=1.2, b=0.75):
        if np is None:
            return None
        s = np.zeros(self.N, dtype=np.float32)
        for t in set(qterms):
            tid = self.vocab.get(t)
            if tid is None:
                continue
            df = self.df[tid]
            idf = math.log(1 + (self.N - df + 0.5) / (df + 0.5))
            tf = self.tfs[tid]
            dl = self.dl[self.docs[tid]]
            s[self.docs[tid]] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / self.avgdl))
        return s

    def _qvec(self, qterms):
        if self.lsa is None:
            return None
        c = collections.Counter(qterms)
        v = np.zeros(self.lsa_V.shape[1], dtype=np.float32)
        for t, n in c.items():
            j = self.lsa_vocab.get(t)
            if j is not None:
                v += (1.0 + math.log(n)) * self.lsa_idf[j] * self.lsa_V[j]
        n = np.linalg.norm(v)
        return v / n if n > 0 else None

    def map_concepts(self, q, qv=None):
        """Return {cid: {'how': tag|alias|similar, 'score': float}} for a plain-English question."""
        qn = norm_phrase(q)
        found = {}
        spans = []
        for cid, c in self.concepts.items():
            m = c['rx'].search(q) if c['rx'] else None
            if m and m.group(0).strip():
                found[cid] = {'how': 'tag', 'score': 1.0}
                spans.append(m.group(0).lower())
                continue
            for a in c['aliases']:
                if a in qn:
                    found[cid] = {'how': 'alias', 'score': 0.9}
                    spans.append(a.strip())
                    break
        # "similar wording": concepts whose centroid sits near the question in the latent space
        similar = []
        if qv is not None and self.cent is not None:
            sims = self.cent @ qv
            order = np.argsort(-sims)[:6]
            for i in order:
                cid = self.cent_ids[i]
                if cid in found or cid in ('phone-call', 'x-post'):
                    continue
                if sims[i] >= 0.5 or (not found and sims[i] >= 0.42):
                    similar.append((cid, float(sims[i])))
        return found, similar[:3], spans

    def _title_hits(self, qset):
        hits = []
        for pm, tt in self._src_tok.items():
            if len(tt) >= 4:
                ov = len(tt & qset) / len(tt)
                if ov >= 0.8:
                    hits.append((ov, pm))
        hits.sort(reverse=True)
        return [pm for _, pm in hits[:3]]

    # ---------------- search
    def search(self, q, k=10):
        q = (q or '').strip()[:500]
        qterms = tokens(re.sub(r'qa-[0-9a-f]{16}|(?<!\d)\d{7,8}(?!\d)', ' ', q.lower()))
        qset = set(qterms)
        qv = self._qvec(qterms)
        found, similar, spans = self.map_concepts(q, qv)
        explicit = sorted(found)
        span_toks = set(tokens(' '.join(spans)))
        # exact: record IDs, PMIDs, study titles
        exact_ids = [i for i in re.findall(r'qa-[0-9a-f]{16}', q.lower()) if i in self.id2d]
        q_pmids = [pm for pm in re.findall(r'(?<!\d)(\d{7,8})(?!\d)', q) if pm in self.pmid_docs or pm in self.sources]
        title_pm = self._title_hits(qset)
        exact_pm = list(dict.fromkeys(q_pmids + title_pm))
        bm = self._bm25(qterms)
        sem = (self.lsa @ qv) if qv is not None else None
        cand = set()
        rb = {}
        rs = {}
        if bm is not None and bm.max() > 0:
            top = np.argsort(-bm)[:300]
            top = [int(d) for d in top if bm[d] > 0]
            rb = {d: r for r, d in enumerate(top)}
            cand.update(top)
        if sem is not None:
            top = [int(d) for d in np.argsort(-sem)[:300]]
            rs = {d: r for r, d in enumerate(top)}
            cand.update(top)
        if len(explicit) >= 2:
            cnt = collections.Counter()
            for c in explicit:
                for d in self.concept_docs.get(c, ()):
                    cnt[d] += 1
            best = [d for d, n in cnt.items() if n >= max(2, len(explicit) - 1)]
            if bm is not None:
                best.sort(key=lambda d: -float(bm[d]))
            cand.update(best[:300])
        for i in exact_ids:
            cand.add(self.id2d[i])
        for pm in exact_pm:
            cand.update(self.pmid_docs.get(pm, [])[:50])
        # question-term coverage over all docs, via postings
        content = [t for t in qset if t not in GENERIC]
        tcov = np.zeros(self.N, dtype=np.float32) if np is not None else None
        for t in content:
            tid = self.vocab.get(t)
            if tid is not None and tcov is not None:
                tcov[self.docs[tid]] += 1
        ncontent = max(1, len(content))
        define_q = bool(DEFINE.search(q))
        lookup_q = 'sar-tool' in found
        wexp = {c: found[c]['score'] for c in explicit}
        wsum = sum(wexp.values()) or 1.0
        scored = []
        for d in cand:
            p = self.P[d]
            pc = set(p.get('c', []))
            s = 0.0
            if d in rb:
                s += 1.0 / (60 + rb[d])
            if d in rs:
                s += 1.0 / (60 + rs[d])
            ccov = sum(w for c, w in wexp.items() if c in pc) / wsum if explicit else 0.0
            s += 0.035 * ccov
            s += 0.02 * (float(tcov[d]) / ncontent if tcov is not None else 0.0)
            pq = set(tokens(p.get('q', '')))
            if pq and qset:
                jac = len(pq & qset) / len(pq | qset)
                s += 0.015 * jac
                if jac >= 0.6:
                    s += 0.02            # the record's own question is (nearly) the reader's question
                if jac >= 0.9:
                    s += 0.03            # the reader asked exactly this record's question
            s += float(p.get('b', 0.0))  # editorial boost/demotion carried in the index (build_search: search_boost, authoring prompts)
            is_lookup = p.get('cat', '').startswith(LOOKUP_CATS)
            if define_q and not is_lookup and DEFINE.search(p.get('q', '')) and len(p.get('q', '')) < 120:
                s += 0.012
            if not lookup_q and is_lookup:
                s -= 0.03
            if p['id'] in exact_ids:
                s += 1.0
            if exact_pm and set(p.get('p', [])) & set(exact_pm):
                s += 0.5
            scored.append((s, d, ccov))
        scored.sort(key=lambda x: (-x[0], self.P[x[1]]['id']))
        seen = set()
        results = []
        for s, d, ccov in scored:
            p = self.P[d]
            key = norm_q(p.get('q', ''))[:140]
            if key in seen:
                continue
            seen.add(key)
            results.append((s, d, ccov))
            if len(results) >= max(k, 10):
                break
        top_docs = [d for _, d, _ in results[:k]]
        passages = [self._passage(d, s, qset, explicit, rb, rs) for s, d, _ in results[:k]]
        cards = self._cards(explicit, similar, top_docs, exact_pm)
        coverage = self._coverage(q, qset, content, span_toks, explicit, found, top_docs, bm, sem, results, bool(exact_ids or exact_pm))
        topic = self.miss_topic(explicit, similar)
        return {
            'query_terms': sorted(qset),
            'matched_concepts': [{'id': c, 'label': self.concepts[c]['label'], 'how': found[c]['how'], 'url': self.url_for('c:' + c)} for c in explicit]
                                + [{'id': c, 'label': self.concepts[c]['label'], 'how': 'similar', 'similarity': round(s, 3), 'url': self.url_for('c:' + c)} for c, s in similar],
            'exact': {'record_ids': exact_ids, 'pmids': exact_pm},
            'passages': passages,
            'cards': cards,
            'coverage': coverage,
            'miss_topic': topic,
        }

    def _snippet(self, text, qset, n=320):
        sents = re.split(r'(?<=[.!?])\s+', text or '')
        if not sents:
            return ''
        best = max(range(len(sents)), key=lambda i: (len(set(tokens(sents[i])) & qset), -i))
        out = sents[best]
        j = best + 1
        while len(out) < n and j < len(sents):
            out += ' ' + sents[j]
            j += 1
        if best > 0 and len(out) < n:
            out = sents[best - 1] + ' ' + out
        return (out[:n - 1] + '…') if len(out) > n else out

    def _passage(self, d, s, qset, explicit, rb, rs):
        p = self.P[d]
        how = []
        if d in rb:
            how.append('keyword')
        if d in rs:
            how.append('meaning')
        if explicit and set(p.get('c', [])) & set(explicit):
            how.append('concept')
        return {
            'id': p['id'],
            'url': self.url_for(p['id']),
            'question': p.get('q', ''),
            'snippet': self._snippet(p.get('a', ''), qset),
            'topic': p.get('t'),
            'concepts': [self.concepts[c]['label'] for c in p.get('c', [])[:6] if c in self.concepts],
            'connection_codes': p.get('k', [])[:6],
            'pmids': p.get('p', [])[:8],
            'source_labels': p.get('s', []),
            'batch_date': p.get('d'),
            'score': round(float(s), 5),
            'matched_by': how,
        }

    def _card_out(self, cid, covers, why):
        c = self.cards[cid]
        out = {'id': cid, 'type': c['type'], 'label': c['label'], 'url': self.url_for(cid), 'summary': (c.get('desc') or '')[:500],
               'covers': [self.concepts[x]['label'] for x in covers if x in self.concepts], 'why': why}
        if c['type'] == 'source':
            out['pmid'] = c.get('pmid')
            out['title'] = c.get('title')
            out['source_url'] = c.get('url')
        links = {'builds_on': [], 'built_on_by': [], 'shared_study': [], 'concepts': []}
        for other, kind, w in sorted(self.adj.get(cid, []), key=lambda x: -x[2]):
            if other not in self.cards:
                continue
            item = {'id': other, 'label': self.cards[other]['label'], 'url': self.url_for(other), 'weight': w}
            if kind == 'builds-on':
                # edge a builds on b (a = newer code); direction kept in meta as 'from'
                if self._builds_from(cid, other):
                    links['builds_on'].append(item)
                else:
                    links['built_on_by'].append(item)
            elif kind == 'shared-source':
                links['shared_study'].append(item)
            elif kind in ('connection-concept', 'topic-concept', 'concept-link') and other.startswith('c:'):
                links['concepts'].append(item)
        links['shared_study'] = links['shared_study'][:6]
        links['concepts'] = links['concepts'][:6]
        out['links'] = {k: v for k, v in links.items() if v}
        return out

    def _builds_from(self, a, b):
        return b in set(self.meta.get('builds_on', {}).get(a, []))

    def _covers(self, cid, wanted):
        c = self.cards.get(cid)
        if not c:
            return set()
        if c['type'] == 'concept':
            return {cid[2:]} & wanted
        cov = set()
        if c['type'] == 'topic':
            for x in wanted:
                cc = self.concepts.get(x)
                if cc and cc['topic'] == c['topic']:
                    cov.add(x)
        for other, kind, w in self.adj.get(cid, []):
            if not other.startswith('c:') or other[2:] not in wanted:
                continue
            if kind == 'connection-concept':
                cov.add(other[2:])
            elif kind == 'topic-concept':
                n = max(1, (self.cards.get(other) or {}).get('n', 1))
                if w / n >= 0.15:
                    cov.add(other[2:])
        return cov

    def _cards(self, explicit, similar, top_docs, exact_pm):
        chosen = []
        def add(cid, covers, why):
            if cid in self.cards and cid not in [c for c, _, _ in chosen]:
                chosen.append((cid, covers, why))
        for pm in exact_pm:
            add('s:' + pm, set(), 'exact study match')
        wanted = set(explicit) or {c for c, _ in similar}
        how = 'matched concept' if explicit else 'similar wording'
        if wanted:
            pool = [cid for cid, c in self.cards.items() if c['type'] in ('topic', 'connection')]
            # prefer cards that cover the question's concepts together (greedy set cover)
            left = set(wanted)
            picks = 0
            while left and picks < 3:
                best = None
                for cid in pool:
                    cv = self._covers(cid, left)
                    if not cv:
                        continue
                    tot = self._covers(cid, wanted)
                    home = sum(1 for x in cv if self.cards[cid]['type'] == 'topic' and self.concepts[x]['topic'] == self.cards[cid].get('topic'))
                    key = (len(cv), home, len(tot), 1 if self.cards[cid]['type'] == 'topic' else 0, self.cards[cid].get('n', 0))
                    if best is None or key > best[0]:
                        best = (key, cid, tot)
                if best is None or (len(wanted) >= 2 and len(best[2]) < 2 and picks > 0):
                    break
                why = (f"covers {len(best[2])} of {len(wanted)} question concepts together" if len(wanted) > 1
                       else f"home topic of {self.concepts[next(iter(wanted))]['label']}" if self.cards[best[1]]['type'] == 'topic' else 'linked to the question concept')
                add(best[1], best[2], why)
                left -= best[2]
                picks += 1
            for c in sorted(wanted):
                add('c:' + c, {c}, how)
            # fill gaps by following the strongest link from each uncovered concept
            for c in sorted(left):
                home = 't:' + self.concepts[c]['topic']
                if home in self.cards and home not in [x for x, _, _ in chosen]:
                    add(home, {c}, f"home topic of {self.concepts[c]['label']}")
                    continue
                nb = [(w, o, kind) for o, kind, w in self.adj.get('c:' + c, []) if o in self.cards and self.cards[o]['type'] in ('topic', 'connection')]
                if nb:
                    w, o, kind = max(nb)
                    add(o, {c}, f"strongest link from {self.concepts[c]['label']} ({kind}, weight {w})")
            # connections that link two or more question concepts
            if len(wanted) >= 2:
                conn = []
                for cid, cc in self.cards.items():
                    if cc['type'] != 'connection':
                        continue
                    cv = self._covers(cid, wanted)
                    if len(cv) >= 2:
                        conn.append((len(cv), cc.get('n', 0), cid, cv))
                conn.sort(reverse=True)
                for _, _, cid, cv in conn[:3]:
                    add(cid, cv, f"connection linking {len(cv)} question concepts")
        # connections and topics the top passages lean on
        codes = collections.Counter(code for d in top_docs[:10] for code in self.P[d].get('k', []))
        for code, n in codes.most_common(2):
            if n >= 2:
                add('h:' + code, set(), f"cited by {n} of the top passages")
        if not chosen and top_docs:
            add('t:' + (self.P[top_docs[0]].get('t') or 'framework'), set(), 'topic of the best passage')
        return [self._card_out(cid, cv, why) for cid, cv, why in chosen[:10]]

    def _coverage(self, q, qset, content, span_toks, explicit, found, top_docs, bm, sem, results, exact=False):
        top = top_docs[:8]
        topset = set(top)
        answered, unanswered = [], []
        for c in explicit:
            hit = any(c in self.P[d].get('c', []) for d in top)
            if not hit and self.concepts[c]['rx']:
                hit = any(self.concepts[c]['rx'].search(self.P[d].get('a', '')) for d in top)
            lab = self.concepts[c]['label']
            if hit:
                answered.append(lab)
            elif self.concept_docs.get(c):
                unanswered.append({'part': lab, 'reason': 'The Atlas has this concept, but not together with the rest of the question in its best passages.'})
            else:
                unanswered.append({'part': lab, 'reason': 'No public Atlas passage is tagged with this concept yet.'})
        leftovers = [t for t in sorted(set(content)) if t not in span_toks and not t.isdigit() and len(t) > 2]
        for t in leftovers:
            tid = self.vocab.get(t)
            if tid is None:
                unanswered.append({'part': t, 'reason': 'This term does not appear in any public Atlas passage.'})
                continue
            if self.df[tid] > 0.08 * self.N:
                continue  # common corpus word; not a distinct part of the question
            if topset & set(int(x) for x in self.docs[tid][:20000]):
                answered.append(t)
            else:
                unanswered.append({'part': t, 'reason': 'The Atlas uses this term, but not in passages that also answer the rest of the question.'})
        bmax = float(bm.max()) if bm is not None and len(results) else 0.0
        smax = float(sem.max()) if sem is not None else 0.0
        oov = [u for u in unanswered if u['reason'].startswith('This term does not appear')]
        if not results:
            status = 'none'
        elif exact:
            status = 'full' if not unanswered else 'partial'
        elif not explicit:
            if not answered:
                status = 'none' if (bmax == 0 or smax < 0.3 or (oov and len(oov) == len(unanswered))) else 'weak'
            elif len(answered) < len(unanswered):
                status = 'weak'
            else:
                status = 'partial' if unanswered else 'full'
        elif not answered:
            status = 'weak'
        elif unanswered:
            status = 'partial'
        else:
            status = 'full'
        if status == 'none':
            note = 'The Atlas has nothing on this question yet.' + (' Not in the Atlas: ' + '; '.join(u['part'] for u in unanswered) + '.' if unanswered else '')
        elif status == 'weak':
            note = 'Only loosely related passages were found; treat them as background, not an answer.' + (' Not covered: ' + '; '.join(u['part'] for u in unanswered) + '.' if unanswered else '')
        elif status == 'partial':
            note = 'The Atlas answers part of this question. Not covered: ' + '; '.join(u['part'] for u in unanswered) + '.'
        else:
            note = 'Every part of the question is covered by the passages below.'
        return {'status': status, 'answered': answered, 'unanswered': unanswered, 'note': note,
                'best_keyword_score': round(bmax, 3), 'best_meaning_similarity': round(smax, 3)}

    def miss_topic(self, explicit, similar):
        """Sanitized topic for the public miss report: concept tags only, never the reader's words."""
        if explicit:
            ids = sorted(explicit)[:4]
            return {'key': '+'.join(ids), 'label': ' + '.join(self.concepts[c]['label'] for c in ids), 'concepts': ids, 'basis': 'matched concepts'}
        near = [c for c, s in similar if s >= 0.42][:2]
        if near:
            return {'key': 'near:' + '+'.join(sorted(near)), 'label': 'Near ' + ' + '.join(self.concepts[c]['label'] for c in sorted(near)),
                    'concepts': sorted(near), 'basis': 'nearest concepts'}
        return {'key': 'unmapped', 'label': 'Unmapped question (no Atlas concept matched)', 'concepts': [], 'basis': 'none'}

    def topic_from_concepts(self, ids):
        ids = sorted({i for i in ids if i in self.concepts})[:4]
        if not ids:
            return self.miss_topic([], [])
        return self.miss_topic(ids, [])
