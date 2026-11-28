#!/usr/bin/env python3
"""Tests for the lookup/miss module. No network: uses a fake GitHub."""
import base64, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import search_api


class FakeGH:
    def __init__(self):
        self.doc = None; self.sha = None; self.puts = 0
    def __call__(self, method, url, body=None, auth=False, timeout=20):
        if method == 'GET':
            if self.doc is None:
                return 404, {}
            return 200, {'content': base64.b64encode(json.dumps(self.doc).encode()).decode(), 'sha': self.sha}
        self.puts += 1
        self.doc = json.loads(base64.b64decode(body['content']).decode()); self.sha = 's%d' % self.puts
        return 201, {}


class MissTests(unittest.TestCase):
    def test_record_flush_merge_and_no_raw_text(self):
        gh = FakeGH()
        st = search_api.MissStore(gh, 'x/y', 'feedback', lambda: 'tok', lambda m: None)
        topic = {'key': '5g+children', 'label': '5G and millimeter waves + Children', 'concepts': ['5g', 'children']}
        st.record(topic, 'partial'); st.record(topic, 'flagged'); st.record(topic, 'bogus')
        self.assertTrue(st.flush())
        st.record(topic, 'none'); self.assertTrue(st.flush())
        t = gh.doc['topics']['5g+children']
        self.assertEqual(t['counts'], {'partial': 1, 'flagged': 1, 'none': 1})
        self.assertEqual(set(t), {'label', 'concepts', 'counts', 'first_seen', 'last_seen'})
        rows = st.snapshot(); self.assertEqual(rows[0]['total'], 3)

    def test_no_token_keeps_memory(self):
        st = search_api.MissStore(FakeGH(), 'x/y', 'feedback', lambda: '', lambda m: None)
        st.record({'key': 'unmapped', 'label': 'Unmapped', 'concepts': []}, 'none')
        self.assertFalse(st.flush()); self.assertEqual(st.snapshot()[0]['total'], 1)


class TopicKeyTests(unittest.TestCase):
    class Idx:
        concepts = {'5g': {'label': '5G'}, 'children': {'label': 'Children'}}
        def miss_topic(self, e, s): return {'key': 'unmapped', 'label': 'Unmapped', 'concepts': []}
        def topic_from_concepts(self, ids): return {'key': '+'.join(ids), 'label': ' + '.join(ids), 'concepts': ids}
    def test_valid_and_invalid(self):
        i = self.Idx()
        self.assertEqual(search_api.topic_from_key(i, 'children+5g')['key'], '5g+children')
        self.assertEqual(search_api.topic_from_key(i, 'near:5g')['key'], 'near:5g')
        self.assertEqual(search_api.topic_from_key(i, 'unmapped')['key'], 'unmapped')
        self.assertIsNone(search_api.topic_from_key(i, 'my phone number is 555'))
        self.assertIsNone(search_api.topic_from_key(i, '5g+free text'))


if __name__ == '__main__':
    unittest.main()
