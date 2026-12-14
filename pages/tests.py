import os
import shutil
import tempfile
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import Post

TEST_KEY = 'test-key'
JPEG_BYTES = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01' + b'\x00' * 32


def image(name, content=JPEG_BYTES):
    return SimpleUploadedFile(name, content, content_type='image/jpeg')


class PublishImagesTests(TestCase):
    """POST /api/publish/ 多图上传与正文引用替换"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_root = tempfile.mkdtemp(prefix='nexus-media-')
        cls.settings_override = override_settings(
            MEDIA_ROOT=cls.media_root,
            MEDIA_URL='/media/',
            NEXUS_API_KEY=TEST_KEY,
        )
        cls.settings_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        shutil.rmtree(cls.media_root, ignore_errors=True)
        super().tearDownClass()

    def publish(self, data, files=None):
        from django.test import Client

        payload = {'kind': 'page', 'title': '测试页', 'source': 'manual'}
        payload.update(data)
        payload.update(files or {})
        return Client().post(
            '/api/publish/',
            payload,
            HTTP_X_NEXUS_KEY=TEST_KEY,
        )

    def media_path(self, url):
        return os.path.join(settings.MEDIA_ROOT, url.replace('/media/', '', 1))

    def media_snapshot(self):
        found = []
        for root, _dirs, files in os.walk(settings.MEDIA_ROOT):
            for name in files:
                found.append(os.path.join(root, name))
        return sorted(found)

    def test_multi_images_replaced_and_stored(self):
        body = (
            '第一张 ![chip](images-2026-12-10/chip.jpg)\n\n'
            '第二张 ![chart](chart.png)\n\n'
            '第三张 ![photo](./photo.webp)\n\n'
            '占位符 {{image:photo.webp}}\n\n'
            '这里只是提到 chip.jpg 这个文件名，不该被替换。\n'
        )
        resp = self.publish(
            {'slug': 'multi-images', 'body_md': body},
            {'images': [image('chip.jpg'), image('chart.png'), image('photo.webp')]},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(len(data['images']), 3)
        for item in data['images']:
            self.assertTrue(item['url'].startswith('/media/pages/'))
            self.assertTrue(os.path.exists(self.media_path(item['url'])), item['url'])

        post = Post.objects.get(slug='multi-images')
        for name in ('chip.jpg', 'chart.png', 'photo.webp'):
            self.assertIn(f'/media/pages/', post.body_md)
            self.assertNotIn(f'images-2026-12-10/{name}', post.body_md)
        self.assertIn('](/media/pages/', post.body_md)
        self.assertNotIn('{{image:', post.body_md)
        # 普通正文里裸文件名保持不变
        self.assertIn('这里只是提到 chip.jpg 这个文件名', post.body_md)
        self.assertEqual(post.body_md.count('/media/pages/'), 4)

    def test_cjk_and_spaced_filenames(self):
        body = '![图](images/图表 一.png)\n\n![s](images/a b.jpg)\n'
        resp = self.publish(
            {'slug': 'cjk-images', 'body_md': body},
            {'images': [image('图表 一.png'), image('a b.jpg')]},
        )
        self.assertEqual(resp.status_code, 200)
        post = Post.objects.get(slug='cjk-images')
        self.assertIn('/media/pages/', post.body_md)
        self.assertNotIn('images/图表 一.png', post.body_md)
        self.assertNotIn('images/a b.jpg', post.body_md)
        for item in resp.json()['images']:
            self.assertTrue(os.path.exists(self.media_path(item['url'])))

    def test_republish_same_name_overwrites_without_suffix(self):
        first = self.publish(
            {'slug': 'overwrite-test', 'body_md': '![x](images/a.jpg)'},
            {'images': [image('a.jpg', JPEG_BYTES)]},
        )
        self.assertEqual(first.status_code, 200)
        url_first = first.json()['images'][0]['url']
        path = self.media_path(url_first)
        self.assertTrue(os.path.exists(path))

        second_bytes = JPEG_BYTES + b'v2'
        second = self.publish(
            {'slug': 'overwrite-test', 'body_md': '![x](images/a.jpg)'},
            {'images': [image('a.jpg', second_bytes)]},
        )
        self.assertEqual(second.status_code, 200)
        url_second = second.json()['images'][0]['url']
        self.assertEqual(url_first, url_second, '同 slug 同文件名 URL 应稳定')

        folder = os.path.dirname(path)
        files = os.listdir(folder)
        self.assertEqual(files, ['a.jpg'], f'不应出现 _1 后缀：{files}')
        with open(path, 'rb') as fh:
            self.assertEqual(fh.read(), second_bytes, '内容应被覆盖')

    def test_legacy_attachment_still_works(self):
        attachment = SimpleUploadedFile('report.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        resp = self.publish(
            {'kind': 'file', 'slug': 'legacy-file'},
            {'attachment': attachment},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['images'], [])
        post = Post.objects.get(slug='legacy-file')
        self.assertTrue(post.attachment.name.endswith('.pdf'))

    def test_invalid_image_type_rejected(self):
        before = self.media_snapshot()
        resp = self.publish(
            {'slug': 'bad-image', 'body_md': 'x'},
            {'images': [SimpleUploadedFile('evil.txt', b'hi', content_type='text/plain')]},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Post.objects.filter(slug='bad-image').exists())
        self.assertEqual(self.media_snapshot(), before, '被拒时不应落任何文件')

    def test_too_many_images_rejected(self):
        files = [image(f'{i}.jpg') for i in range(11)]
        before = self.media_snapshot()
        resp = self.publish({'slug': 'too-many', 'body_md': 'x'}, {'images': files})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Post.objects.filter(slug='too-many').exists())
        self.assertEqual(self.media_snapshot(), before, '被拒时不应落任何文件')

    def test_oversized_image_rejected(self):
        before = self.media_snapshot()
        with mock.patch('pages.api_views.MAX_UPLOAD_BYTES', 10):
            resp = self.publish(
                {'slug': 'big-image', 'body_md': 'x'},
                {'images': [image('big.jpg', JPEG_BYTES)]},
            )
        self.assertEqual(resp.status_code, 413)
        self.assertFalse(Post.objects.filter(slug='big-image').exists())
        self.assertEqual(self.media_snapshot(), before, '超限时不应落任何文件')

    def test_contract_endpoint(self):
        resp = self.client.get('/api/publish/', HTTP_X_NEXUS_KEY=TEST_KEY)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['endpoint'], 'POST /api/publish/')
        self.assertTrue(data['version'])
        self.assertEqual(data['limits']['images_max'], 10)
        self.assertIn('值得看', data['markdown_contract']['badges'])
        self.assertTrue(data['request_id'])

    def test_missing_fields_point_to_contract(self):
        resp = self.publish({'kind': 'page', 'slug': 'only-slug', 'title': ''})
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertIn('title', data['missing'])
        self.assertEqual(data['contract'], 'GET /api/publish/')
        self.assertTrue(data['request_id'])

    def test_render_ok_and_replaced_flags(self):
        body = '## 今日导读\n\n**1. 一条。** 内容。\n'
        first = self.publish({
            'kind': 'briefing', 'date': '2026-12-14', 'title': '第 9 期',
            'summary': '导读', 'body_md': body,
        })
        self.assertEqual(first.status_code, 200)
        d1 = first.json()
        self.assertTrue(d1['created'])
        self.assertFalse(d1['replaced'])
        self.assertTrue(d1['render_ok'])
        self.assertEqual(d1['warnings'], [])

        second = self.publish({
            'kind': 'briefing', 'date': '2026-12-14', 'title': '第 9 期（改）',
            'summary': '导读', 'body_md': body,
        })
        d2 = second.json()
        self.assertFalse(d2['created'])
        self.assertTrue(d2['replaced'])
        self.assertEqual(Post.objects.filter(kind='briefing').count(), 1)

    def test_unmatched_image_ref_is_warning_not_error(self):
        resp = self.publish(
            {'slug': 'partial-images', 'body_md': '![a](images/missing.jpg)'},
            {'images': [image('chip.jpg')]},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertTrue(data['render_ok'])
        self.assertTrue(any('missing.jpg' in w for w in data['warnings']))

    def test_total_request_size_rejected(self):
        before = self.media_snapshot()
        with mock.patch('pages.api_views.MAX_TOTAL_BYTES', 10):
            resp = self.publish(
                {'slug': 'too-total', 'body_md': 'x'},
                {'images': [image('a.jpg')]},
            )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Post.objects.filter(slug='too-total').exists())
        self.assertEqual(self.media_snapshot(), before)

    def test_method_not_allowed(self):
        resp = self.client.put('/api/publish/')
        self.assertEqual(resp.status_code, 405)

    def test_json_publish_unchanged(self):
        from django.test import Client

        resp = Client().post(
            '/api/publish/',
            data={'kind': 'page', 'slug': 'json-page', 'title': 'JSON 页', 'body_md': '正文'},
            content_type='application/json',
            HTTP_X_NEXUS_KEY=TEST_KEY,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['images'], [])
        self.assertTrue(Post.objects.filter(slug='json-page').exists())


class PagingAndFeedTests(TestCase):
    """list pagination and RSS feed"""

    def setUp(self):
        from datetime import date, timedelta
        for i in range(12):
            Post.objects.create(
                kind='briefing',
                slug=f'page-test-{i}',
                title=f'page test {i}',
                summary='summary',
                body_md='body',
                date=date(2026, 12, 1) + timedelta(days=i),
            )

    def test_briefing_pagination(self):
        first = self.client.get('/briefings/')
        self.assertEqual(first.status_code, 200)
        self.assertContains(first, 'page=2')

    def test_feed_xml(self):
        resp = self.client.get('/feed.xml')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('application/rss+xml', resp['Content-Type'])
        body = resp.content.decode('utf-8')
        self.assertIn('<rss version="2.0">', body)
        self.assertIn('page test 11', body)
        self.assertIn('http://testserver/p/page-test-11/', body)



class VisibilityAndSearchTests(TestCase):
    """draft / soft delete / search highlight / month filter"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.settings_override = override_settings(NEXUS_API_KEY=TEST_KEY)
        cls.settings_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        super().tearDownClass()

    def test_draft_hidden_and_previewable(self):
        Post.objects.create(kind='page', slug='draft-one', title='draft one', body_md='x', status='draft')
        self.assertNotContains(self.client.get('/pages/'), 'draft one')
        self.assertEqual(self.client.get('/p/draft-one/').status_code, 404)
        self.assertEqual(
            self.client.get('/p/draft-one/', HTTP_X_NEXUS_KEY=TEST_KEY).status_code, 200
        )

    def test_soft_delete_hides_everywhere(self):
        from django.utils import timezone
        Post.objects.create(
            kind='page', slug='gone-one', title='gone one', body_md='x', deleted_at=timezone.now()
        )
        self.assertNotContains(self.client.get('/pages/'), 'gone one')
        self.assertEqual(self.client.get('/p/gone-one/').status_code, 404)
        self.assertNotIn('gone one', self.client.get('/feed.xml').content.decode())

    def test_search_highlight(self):
        Post.objects.create(kind='page', slug='hl-one', title='hello', body_md='rule target here')
        body = self.client.get('/search/?q=target').content.decode()
        self.assertIn('<mark>target</mark>', body)

    def test_month_filter(self):
        from datetime import date
        Post.objects.create(kind='briefing', slug='m-nov', title='nov one', body_md='x', date=date(2026, 11, 5))
        Post.objects.create(kind='briefing', slug='m-dec', title='dec one', body_md='x', date=date(2026, 12, 5))
        body = self.client.get('/briefings/?month=2026-11').content.decode()
        self.assertIn('nov one', body)
        self.assertNotIn('dec one', body)

    def test_publish_status_and_delete(self):
        draft = self.client.post(
            '/api/publish/',
            {'kind': 'page', 'slug': 'api-draft', 'title': 'api draft', 'body_md': 'x', 'status': 'draft'},
            HTTP_X_NEXUS_KEY=TEST_KEY,
        )
        self.assertEqual(draft.json()['status'], 'draft')
        self.assertEqual(self.client.get('/p/api-draft/').status_code, 404)

        removed = self.client.post(
            '/api/publish/',
            {'kind': 'page', 'slug': 'api-draft', 'title': 'api draft', 'body_md': 'x', 'deleted': '1'},
            HTTP_X_NEXUS_KEY=TEST_KEY,
        )
        self.assertTrue(removed.json()['deleted'])
        self.assertIsNotNone(Post.objects.get(slug='api-draft').deleted_at)
