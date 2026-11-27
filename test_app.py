#!/usr/bin/env python3
"""Local tests for validation, filtering, honeypot, and size caps. No network."""
import json
import os
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest import mock

# Import from this directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app


class ValidateTests(unittest.TestCase):
    def test_ok(self):
        d, err = app.validate({'version': 'v3.11', 'kind': 'feedback', 'text': 'Looks good', 'author': 'ChatGPT'})
        self.assertIsNone(err)
        self.assertEqual(d['version'], '3.11')
        self.assertEqual(d['author'], 'ChatGPT')
        self.assertEqual(d['kind'], 'feedback')
        self.assertEqual(d['text'], 'Looks good')
        self.assertIsNone(d['proposed_fix'])

    def test_fix_and_record(self):
        d, err = app.validate({
            'version': '3.3.1', 'kind': 'fix', 'text': 'Change this',
            'record_id': 'qa-0123456789abcdef', 'proposed_fix': 'Use this wording.',
        })
        self.assertIsNone(err)
        self.assertEqual(d['record_id'], 'qa-0123456789abcdef')
        self.assertEqual(d['proposed_fix'], 'Use this wording.')

    def test_missing_text(self):
        _, err = app.validate({'version': '3.11', 'kind': 'bug'})
        self.assertIn('text', err)

    def test_bad_kind(self):
        _, err = app.validate({'version': '3.11', 'kind': 'note', 'text': 'x'})
        self.assertIn('kind', err)

    def test_bad_version(self):
        _, err = app.validate({'version': '../etc', 'kind': 'feedback', 'text': 'x'})
        self.assertIn('version', err)
        _, err = app.validate({'version': '3.11/../../secret', 'kind': 'feedback', 'text': 'x'})
        self.assertIn('version', err)

    def test_bad_record(self):
        _, err = app.validate({'version': '3.11', 'kind': 'feedback', 'text': 'x', 'record_id': 'not-an-id'})
        self.assertIn('record_id', err)

    def test_honeypot(self):
        d, err = app.validate({'version': '3.11', 'kind': 'feedback', 'text': 'spam', 'website': 'http://x'})
        self.assertIsNone(err)
        self.assertTrue(d.get('_honeypot'))

    def test_text_cap(self):
        big = 'a' * (app.MAX_TEXT + 1)
        _, err = app.validate({'version': '3.11', 'kind': 'feedback', 'text': big})
        self.assertIn('20 KB', err)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {'id': '1', 'version': '3.11', 'record_id': 'qa-0123456789abcdef', 'author': 'ChatGPT', 'kind': 'feedback', 'text': 'A', 'proposed_fix': None, 'created_at': '2026-11-27T01:00:00-05:00'},
            {'id': '2', 'version': '3.10', 'record_id': None, 'author': 'John', 'kind': 'fix', 'text': 'B', 'proposed_fix': 'C', 'created_at': '2026-11-27T00:00:00-05:00'},
        ]

    def test_by_version(self):
        out = app.filter_comments(self.rows, version='v3.11')
        self.assertEqual([c['id'] for c in out], ['1'])

    def test_by_record(self):
        out = app.filter_comments(self.rows, record_id='qa-0123456789abcdef')
        self.assertEqual([c['id'] for c in out], ['1'])

    def test_strips_path(self):
        rows = [dict(self.rows[0], path='feedback/3.11/x.json')]
        out = app.filter_comments(rows)
        self.assertNotIn('path', out[0])


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.th = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.th.start()
        time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def conn(self):
        return HTTPConnection('127.0.0.1', self.port, timeout=5)

    def test_health_and_help(self):
        c = self.conn(); c.request('GET', '/'); r = c.getresponse(); body = json.loads(r.read())
        self.assertEqual(r.status, 200)
        self.assertTrue(body['ok'])
        c = self.conn(); c.request('GET', '/feedback/help'); r = c.getresponse(); text = r.read().decode()
        self.assertEqual(r.status, 200)
        self.assertIn('POST /feedback', text)
        self.assertIn('text/plain', r.getheader('Content-Type'))

    def test_cors_preflight(self):
        c = self.conn()
        c.request('OPTIONS', '/feedback', headers={'Origin': 'https://rf-safe-training-atlas.onrender.com'})
        r = c.getresponse(); r.read()
        self.assertEqual(r.status, 204)
        self.assertEqual(r.getheader('Access-Control-Allow-Origin'), 'https://rf-safe-training-atlas.onrender.com')

    def test_post_validation(self):
        c = self.conn()
        raw = json.dumps({'version': '3.11', 'kind': 'nope', 'text': 'x'}).encode()
        c.request('POST', '/feedback', body=raw, headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
        r = c.getresponse(); body = json.loads(r.read())
        self.assertEqual(r.status, 400)
        self.assertIn('kind', body['error'])

    def test_post_too_large(self):
        c = self.conn()
        raw = b'x' * (app.MAX_BODY + 10)
        c.request('POST', '/feedback', body=raw, headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
        r = c.getresponse(); body = json.loads(r.read())
        self.assertEqual(r.status, 413)

    def test_honeypot_does_not_write(self):
        with mock.patch.object(app, 'gh_put_comment', side_effect=AssertionError('should not write')):
            c = self.conn()
            raw = json.dumps({'version': '3.11', 'kind': 'feedback', 'text': 'spam', 'website': 'http://bots'}).encode()
            c.request('POST', '/feedback', body=raw, headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
            r = c.getresponse(); body = json.loads(r.read())
            self.assertEqual(r.status, 201)
            self.assertTrue(body['ok'])

    def test_post_without_token(self):
        with mock.patch.object(app, '_token', return_value=''):
            c = self.conn()
            raw = json.dumps({'version': '3.11', 'kind': 'feedback', 'text': 'Hello'}).encode()
            c.request('POST', '/feedback', body=raw, headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
            r = c.getresponse(); body = json.loads(r.read())
            self.assertEqual(r.status, 503)
            self.assertIn('GITHUB_TOKEN', body['error'])

    def test_get_list_filters(self):
        fake = [{
            'id': 'abcd', 'version': '3.11', 'record_id': None, 'author': 'ChatGPT',
            'kind': 'feedback', 'text': 'Nice kit', 'proposed_fix': None,
            'created_at': '2026-11-27T01:00:00-05:00', 'path': 'feedback/3.11/x-abcd.json',
        }]
        with mock.patch.object(app, 'gh_list_comments', return_value=fake):
            c = self.conn(); c.request('GET', '/feedback?version=3.11'); r = c.getresponse(); body = json.loads(r.read())
            self.assertEqual(r.status, 200)
            self.assertEqual(len(body['comments']), 1)
            self.assertEqual(body['comments'][0]['text'], 'Nice kit')
            self.assertNotIn('path', body['comments'][0])
            c = self.conn(); c.request('GET', '/feedback?version=3.9'); r = c.getresponse(); body = json.loads(r.read())
            self.assertEqual(body['comments'], [])

    def test_rate_limit(self):
        app._rate.clear()
        ip = '203.0.113.9'
        for _ in range(app.RATE_MAX):
            self.assertTrue(app.rate_ok(ip))
        self.assertFalse(app.rate_ok(ip))
        app._rate.clear()


if __name__ == '__main__':
    unittest.main()
