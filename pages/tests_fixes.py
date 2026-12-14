import json

from django.core.cache import cache
from django.test import TestCase, override_settings

from .models import Post

KEY = 'test-key'
TAG_BRIEF = '\u7b80\u8baf'
TAG_TREND = '\u5168\u7403\u8d8b\u52bf'
TAG_DAILY = '\u6bcf\u65e5\u7b80\u8baf'


@override_settings(NEXUS_API_KEY=KEY, NEXUS_PIN='123456')
class PublishAuthTests(TestCase):
    """publish endpoint accepts X-Nexus-Key only"""

    def setUp(self):
        cache.clear()

    def payload(self):
        return {'kind': 'page', 'slug': 'auth-test', 'title': 'auth', 'body_md': 'x'}

    def test_no_key(self):
        resp = self.client.post('/api/publish/', self.payload())
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Post.objects.filter(slug='auth-test').exists())

    def test_wrong_key(self):
        resp = self.client.post('/api/publish/', self.payload(), HTTP_X_NEXUS_KEY='nope')
        self.assertEqual(resp.status_code, 403)

    def test_pin_session_cannot_publish(self):
        session = self.client.session
        session['pin_verified'] = True
        session.save()
        resp = self.client.post('/api/publish/', self.payload())
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Post.objects.filter(slug='auth-test').exists())

    def test_contract_requires_key(self):
        self.assertEqual(self.client.get('/api/publish/').status_code, 403)
        ok = self.client.get('/api/publish/', HTTP_X_NEXUS_KEY=KEY)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()['endpoint'], 'POST /api/publish/')


@override_settings(NEXUS_API_KEY=KEY, NEXUS_PIN='123456')
class PublishDisplayTests(TestCase):
    def setUp(self):
        cache.clear()

    def publish(self, **data):
        payload = {'kind': 'page', 'slug': 'd', 'title': 'd', 'body_md': 'x'}
        payload.update(data)
        return self.client.post('/api/publish/', payload, HTTP_X_NEXUS_KEY=KEY)

    def test_briefing_tags_are_normalized(self):
        resp = self.publish(kind='briefing', date='2026-11-05', title='b', body_md='x',
                            tags=TAG_BRIEF)
        self.assertEqual(resp.status_code, 200)
        post = Post.objects.get(slug='briefing-2026-11-05')
        names = set(post.tags.values_list('name', flat=True))
        self.assertNotIn(TAG_BRIEF, names)
        self.assertIn(TAG_TREND, names)
        self.assertIn(TAG_DAILY, names)

    def test_backfilled_briefing_shows_briefing_date(self):
        # published today, but the briefing date is older: lists must show 11-05
        self.publish(kind='briefing', date='2026-11-05', title='backfilled',
                     body_md='x', summary='s')
        self.publish(kind='briefing', date='2026-12-01', title='newer',
                     body_md='x', summary='s')
        post = Post.objects.get(slug='briefing-2026-11-05')
        self.assertEqual(str(post.display_date), '2026-11-05')

        self.publish(kind='page', slug='later-page', title='later', body_md='x')
        home = self.client.get('/').content.decode('utf-8')
        self.assertIn('11-5', home)
        listing = self.client.get('/pages/').content.decode('utf-8')
        self.assertIn('2026-11-05', listing)

    def test_body_h1_matching_title_is_stripped(self):
        self.publish(kind='page', slug='h1-test', title='Hello Title',
                     body_md='# Hello Title\n\nBody text.')
        body = self.client.get('/p/h1-test/').content.decode('utf-8')
        self.assertEqual(body.count('<h1'), 1)
        self.assertIn('Body text.', body)

    def test_feed_uses_forwarded_proto(self):
        self.publish(kind='page', slug='feed-https', title='feed',
                     body_md='x')
        https = self.client.get('/feed.xml', HTTP_X_FORWARDED_PROTO='https').content.decode('utf-8')
        self.assertIn('https://testserver', https)
        self.assertIn('/p/feed-https/', https)
        self.assertNotIn('http://testserver', https)

        plain = self.client.get('/feed.xml').content.decode('utf-8')
        self.assertIn('http://testserver', plain)


@override_settings(NEXUS_PIN='123456')
class PinRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def post_pin(self, pin):
        return self.client.post(
            '/api/verify-pin/',
            data=json.dumps({'pin': pin}),
            content_type='application/json',
        )

    def test_lockout_after_five_failures(self):
        cache.clear()
        for _ in range(4):
            resp = self.post_pin('000000')
            self.assertNotEqual(resp.status_code, 429)

        # the 5th failure hits the threshold and locks
        locked = self.post_pin('000000')
        self.assertEqual(locked.status_code, 429)

        # even the right PIN is refused while locked
        self.assertEqual(self.post_pin('123456').status_code, 429)

        # window resets (simulate by clearing the counter)
        cache.clear()
        ok = self.post_pin('123456')
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()['success'])
