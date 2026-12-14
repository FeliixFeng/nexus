from django.test import TestCase, override_settings
from django.views.defaults import server_error


class ErrorPageTests(TestCase):
    """生产模式下错误页不能泄露调试信息"""

    def test_404_uses_custom_page_without_debug_info(self):
        resp = self.client.get('/this-path-does-not-exist/')
        self.assertEqual(resp.status_code, 404)
        body = resp.content.decode('utf-8')
        for leaked in ('DEBUG', 'URLconf', 'admin/', '/api/', 'Traceback', 'DisallowedHost'):
            self.assertNotIn(leaked, body)
        self.assertIn('页面不存在', body)
        self.assertIn('返回首页', body)

    def test_404_post_also_safe(self):
        resp = self.client.post('/nope/', {})
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn('URLconf', resp.content.decode('utf-8'))

    def test_500_template_has_no_stacktrace(self):
        request = self.client.get('/').wsgi_request
        resp = server_error(request, template_name='500.html')
        self.assertEqual(resp.status_code, 500)
        body = resp.content.decode('utf-8')
        for leaked in ('Traceback', 'DEBUG', 'SECRET_KEY', 'site-packages'):
            self.assertNotIn(leaked, body)
        self.assertIn('服务暂时出错', body)

    def test_allowed_hosts_are_safe_in_production(self):
        import os

        from config import settings as project_settings

        original = os.environ.get('DJANGO_ALLOWED_HOSTS')
        try:
            os.environ['DJANGO_ALLOWED_HOSTS'] = '*'
            hosts = project_settings._allowed_hosts(False)
            self.assertNotIn('*', hosts)
            self.assertIn('felixfeng.online', hosts)

            os.environ.pop('DJANGO_ALLOWED_HOSTS', None)
            self.assertEqual(project_settings._allowed_hosts(False), project_settings.SAFE_HOSTS)
        finally:
            if original is None:
                os.environ.pop('DJANGO_ALLOWED_HOSTS', None)
            else:
                os.environ['DJANGO_ALLOWED_HOSTS'] = original

    def test_debug_flag_parsing(self):
        import importlib
        import os

        from config import settings as project_settings

        original = os.environ.get('DJANGO_DEBUG')
        try:
            for value, expected in (('True', True), ('1', True), ('yes', True),
                                    ('False', False), ('', False), ('0', False)):
                os.environ['DJANGO_DEBUG'] = value
                self.assertEqual(project_settings._env_bool('DJANGO_DEBUG'), expected, value)
        finally:
            if original is None:
                os.environ.pop('DJANGO_DEBUG', None)
            else:
                os.environ['DJANGO_DEBUG'] = original
