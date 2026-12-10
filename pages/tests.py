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
