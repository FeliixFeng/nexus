"""
Django settings for Nexus project.

Sensitive values are loaded from .env (see .env.example for template).
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(BASE_DIR / '.env')

# SECURITY — all from .env
SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
def _env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes', 'on')


# 默认必须安全：没配 DJANGO_DEBUG 就是 False，不会因为漏配在生产打开调试
DEBUG = _env_bool('DJANGO_DEBUG', False)

SAFE_HOSTS = ['felixfeng.online', '127.0.0.1', 'localhost']


def _allowed_hosts(debug: bool) -> list:
    # Strip '*' in production; keep it only for local DEBUG (LAN phone testing).
    raw = os.environ.get('DJANGO_ALLOWED_HOSTS', ','.join(SAFE_HOSTS))
    hosts = [host.strip() for host in raw.split(',') if host.strip()]
    if not debug:
        hosts = [host for host in hosts if host != '*'] or SAFE_HOSTS
    return hosts or SAFE_HOSTS


ALLOWED_HOSTS = _allowed_hosts(DEBUG)

# nginx 已传 X-Forwarded-Proto；让 request.scheme 识别 https
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# PIN 失败计数的共享缓存（多 worker 使用文件缓存）
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
        'LOCATION': '/tmp/nexus-cache',
        'TIMEOUT': 600,
    }
}

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django_htmx',
    'nexus_core',
    'blog',
    'links',
    'research',
    'pages',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'django_htmx.middleware.HtmxMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'nexus_core.context_processors.pin_context',
                'nexus_core.context_processors.asset_version',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Internationalization
LANGUAGE_CODE = 'zh-hans'
TIME_ZONE = 'Asia/Shanghai'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
WHITENOISE_MAX_AGE = 31536000 if not DEBUG else 0
WHITENOISE_USE_FINDERS = True

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'


def _asset_version() -> str:
    """静态资源版本号：取 static/css、static/js 的最新 mtime，改文件即自动失效缓存。"""
    newest = 0
    for folder in ('static/css', 'static/js'):
        target = BASE_DIR / folder
        if not target.is_dir():
            continue
        for path in target.iterdir():
            if path.is_file():
                newest = max(newest, int(path.stat().st_mtime))
    return str(newest or 1)


ASSET_VERSION = os.environ.get('ASSET_VERSION') or _asset_version()

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Nexus PIN (6位数字)
NEXUS_PIN = os.environ.get('NEXUS_PIN', '123456')

# Nexus API Key (用于程序化管理内容)
NEXUS_API_KEY = os.environ.get('NEXUS_API_KEY', '')


LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '%(asctime)s %(levelname)s %(name)s %(message)s'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'loggers': {
        'pages': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
    },
}
