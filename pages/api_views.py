import hmac
import json
import logging
import os
import re
import uuid
from datetime import date

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .models import Post, Tag
from .render import render_markdown

logger = logging.getLogger(__name__)

CONTRACT_VERSION = '2026-12-14'
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 24 * 1024 * 1024
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'webp', 'gif', 'svg', 'html', 'md', 'txt', 'json'}
BODY_FIELDS = {'md': 'body_md', 'txt': 'body_md', 'html': 'body_html'}
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,199}$')
MAX_TAGS = 10

# 正文内嵌图片：只允许位图，最多 10 张
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
MAX_IMAGES = 10

# 阅读页 UI 依赖的词表：改这里等于改契约，必须同步 CONTRACT_VERSION
BADGE_WORDS = ['值得看', '可以了解', '不用管']
VERDICT_PREFIXES = ['本期判断：', '本期最终判断：']


def _fail(message: str, status: int = 400, request_id: str = '', **extra):
    payload = {
        'ok': False,
        'error': message,
        'request_id': request_id,
        'contract': 'GET /api/publish/',
    }
    payload.update(extra)
    return JsonResponse(payload, status=status)


def _key_ok(request) -> bool:
    """发布接口只认 X-Nexus-Key；PIN session 不再具备发布权限"""
    supplied = request.headers.get('X-Nexus-Key', '')
    expected = settings.NEXUS_API_KEY or ''
    if not supplied or not expected:
        return False
    return hmac.compare_digest(supplied, expected)


def _payload(request):
    if request.content_type == 'application/json':
        try:
            return json.loads(request.body or b'{}')
        except json.JSONDecodeError:
            return None
    return request.POST


def _extension(filename: str) -> str:
    return filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''


def _parse_tags(raw):
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        items = raw
    else:
        text = str(raw).strip()
        if text.startswith('['):
            try:
                items = json.loads(text)
            except json.JSONDecodeError:
                return None
        else:
            items = text.split(',')
    names = []
    for item in items:
        name = str(item).strip()
        if name and name not in names:
            names.append(name)
    return names[:MAX_TAGS]


def _clean_basename(filename: str) -> str:
    """只保留文件名并清洗成安全字符，避免路径穿越"""
    name = os.path.basename((filename or '').replace('\\', '/'))
    name = name.strip().lstrip('.')
    name = re.sub(r'[^A-Za-z0-9._\-\u4e00-\u9fff]', '_', name)
    return name or 'image'


def _image_files(request):
    """images 可重复；兼容旧字段名 image"""
    return list(request.FILES.getlist('images')) + list(request.FILES.getlist('image'))


def _media_url(storage_path: str) -> str:
    return settings.MEDIA_URL.rstrip('/') + '/' + storage_path


def _save_images(slug: str, files, day=None) -> list:
    """保存图片到 pages/YYYY/MM/<slug>/，同名覆盖；返回 [{name, url, path}]"""
    now = day or timezone.localdate()
    saved = []
    for upload in files:
        basename = _clean_basename(upload.name)
        key = f'pages/{now:%Y}/{now:%m}/{slug}/{basename}'
        if default_storage.exists(key):
            default_storage.delete(key)
        default_storage.save(key, upload)
        saved.append({'name': basename, 'url': _media_url(key), 'path': key})
    return saved


def _replace_image_refs(text: str, mapping: dict) -> str:
    """把正文里指向已上传图片的引用替换成站内 /media 地址"""
    if not text or not mapping:
        return text

    def placeholder(match):
        return mapping.get(match.group(1).strip(), match.group(0))

    text = re.sub(r'\{\{image:([^}]+)\}\}', placeholder, text)

    def md_image(match):
        alt, url, tail = match.group(1), match.group(2), match.group(3) or ''
        base = os.path.basename(url.split('?', 1)[0].split('#', 1)[0])
        target = mapping.get(base)
        if not target:
            return match.group(0)
        return f'![{alt}]({target}{tail})'

    text = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(\s+"[^"]*")?\)', md_image, text)

    names = sorted(mapping, key=len, reverse=True)
    if names:
        pattern = '|'.join(re.escape(name) for name in names)
        relative = re.compile(
            r'(?<![\w:/.\-])(?:(?:\./)|(?:[A-Za-z0-9_.\-]+/)+)(' + pattern + r')(?![\w.\-])'
        )
        text = relative.sub(lambda m: mapping.get(m.group(1), m.group(0)), text)

    return text


def _unmatched_image_refs(text: str, uploaded_names) -> list:
    """正文里仍然指向站外/未上传图片的引用（只用于 warnings，不阻断发布）"""
    if not text:
        return []
    refs = set()
    for match in re.finditer(r'!\[[^\]]*\]\(([^)\s]+)', text):
        refs.add(match.group(1))
    for match in re.finditer(r'\{\{image:([^}]+)\}\}', text):
        refs.add(match.group(1).strip())
    for match in re.finditer(
        r'(?<![\w:/.\-])((?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+\.(?:png|jpe?g|webp|gif))',
        text,
        re.IGNORECASE,
    ):
        refs.add(match.group(1))

    missing = []
    for ref in refs:
        if ref.startswith(('http://', 'https://', '//', '/media/')):
            continue
        base = os.path.basename(ref.split('?', 1)[0].split('#', 1)[0])
        if base not in uploaded_names:
            missing.append(base)
    return sorted(set(missing))


def _contract() -> dict:
    return {
        'version': CONTRACT_VERSION,
        'endpoint': 'POST /api/publish/',
        'contract': 'GET /api/publish/',
        'auth': {'header': 'X-Nexus-Key', 'note': 'key 只放在调用方 secret，不进仓库/文档'},
        'kinds': dict(Post.KIND_CHOICES),
        'required': {
            'briefing': ['kind', 'date', 'title', 'body_md 或 body_file'],
            'page': ['kind', 'slug', 'title', 'body_md 或 body_file'],
            'artifact': ['kind', 'slug', 'title', 'body_html'],
            'file': ['kind', 'slug', 'title', 'attachment'],
        },
        'optional': ['summary', 'tags', 'source', 'pinned', 'images（可重复）', 'image', 'structure',
                     'status（published|draft，默认 published）', 'deleted（1=软删除）'],
        'limits': {
            'single_file_mb': MAX_UPLOAD_BYTES // 1024 // 1024,
            'images_max': MAX_IMAGES,
            'request_total_mb': MAX_TOTAL_BYTES // 1024 // 1024,
        },
        'image_types': sorted(IMAGE_EXTENSIONS),
        'image_ref_styles': ['images/a.jpg', './a.jpg', '![..](a.jpg)', '{{image:a.jpg}}'],
        'markdown_contract': {
            'badges': BADGE_WORDS,
            'verdict_prefixes': VERDICT_PREFIXES,
            'digest_section': '## 今日导读（三条 **1. 标题。** 段落）',
            'sources_section': '## 附录 …（每行：- 事件：来源，日期，URL）',
            'note': '不满足只会降级渲染（少卡片/不上色），不会报错',
            'heading': '正文不必带 H1，标题由模板渲染；重复 H1 会被自动剥掉',
        },
        'response': {
            'ok': 'true 表示落库与落文件都成功',
            'render_ok': '服务端回读校验：正文能渲染、图片文件都在',
            'warnings': '不影响发布的问题列表（未匹配图片、缺 summary 等）',
            'created': 'true=新建，false=覆盖已有',
            'replaced': 'true=覆盖了同 date/slug 的旧版本',
            'request_id': '排障用，服务端日志同号',
        },
        'example_curl': 'curl -fsS -X POST https://felixfeng.online/api/publish/ '
                        '-H "X-Nexus-Key: $TOKEN" -F kind=briefing -F date=2026-12-14 '
                        '-F "title=全球趋势每日简讯 · 第 9 期" -F summary=一句话导读 '
                        '-F tags=全球趋势,每日简讯 -F source=xiaoyue -F body_file=@brief.md '
                        '-F images=@images/01.jpg',
    }


@csrf_exempt
def publish_endpoint(request):
    """GET 返回契约；POST 发布；其余方法 405"""
    request_id = uuid.uuid4().hex[:12]
    if request.method == 'GET':
        if not _key_ok(request):
            return _fail('unauthorized', 403, request_id)
        data = _contract()
        data['request_id'] = request_id
        return JsonResponse(data)
    if request.method != 'POST':
        return _fail('method not allowed', 405, request_id)
    return _publish(request, request_id)


def _publish(request, request_id: str):
    """AI 发布通道：briefing 按日期 upsert，其余按 slug upsert"""
    if not _key_ok(request):
        return _fail('unauthorized', 403, request_id)

    data = _payload(request)
    if data is None:
        return _fail('invalid json', 400, request_id)

    kind = (data.get('kind') or '').strip()
    if kind not in dict(Post.KIND_CHOICES):
        return _fail('kind must be briefing/page/artifact/file', 400, request_id, missing=['kind'])

    title = (data.get('title') or '').strip()
    if not title:
        return _fail('title required', 400, request_id, missing=['title'])

    brief_date = None
    if kind == 'briefing':
        try:
            brief_date = date.fromisoformat((data.get('date') or '').strip())
        except ValueError:
            return _fail('date must be YYYY-MM-DD', 400, request_id, missing=['date'])
        slug = f'briefing-{brief_date.isoformat()}'
    else:
        slug = (data.get('slug') or '').strip().lower()
        if not SLUG_RE.match(slug):
            return _fail(
                'slug required: lowercase letters, digits, hyphens', 400, request_id, missing=['slug']
            )

    body_md = data.get('body_md') or ''
    body_html = data.get('body_html') or ''
    body_file = request.FILES.get('body_file')
    attachment = request.FILES.get('attachment')

    for upload in (body_file, attachment):
        if upload is None:
            continue
        if _extension(upload.name) not in ALLOWED_EXTENSIONS:
            return _fail(f'file type .{_extension(upload.name)} not allowed', 400, request_id)
        if upload.size > MAX_UPLOAD_BYTES:
            return _fail('file exceeds 20MB', 413, request_id)

    image_files = _image_files(request)
    if len(image_files) > MAX_IMAGES:
        return _fail(f'too many images (max {MAX_IMAGES})', 400, request_id)
    for upload in image_files:
        ext = _extension(upload.name)
        if ext not in IMAGE_EXTENSIONS:
            return _fail(f'image type .{ext} not allowed', 400, request_id)
        if upload.size > MAX_UPLOAD_BYTES:
            return _fail('image exceeds 20MB', 413, request_id)

    total_bytes = sum(upload.size for upload in image_files)
    total_bytes += sum(upload.size for upload in (body_file, attachment) if upload is not None)
    if total_bytes > MAX_TOTAL_BYTES:
        return _fail(
            f'request exceeds {MAX_TOTAL_BYTES // 1024 // 1024}MB in total', 400, request_id
        )

    if body_file is not None:
        field = BODY_FIELDS.get(_extension(body_file.name))
        if field is None:
            return _fail('body_file must be .md, .txt or .html', 400, request_id)
        content = body_file.read().decode('utf-8', errors='replace')
        if field == 'body_md':
            body_md = content
        else:
            body_html = content

    if kind in ('briefing', 'page') and not body_md.strip():
        return _fail('body_md required for briefing/page', 400, request_id, missing=['body_md'])
    if kind == 'artifact' and not body_html.strip():
        return _fail('body_html required for artifact', 400, request_id, missing=['body_html'])
    if kind == 'file' and attachment is None:
        return _fail('attachment required for file', 400, request_id, missing=['attachment'])

    source = (data.get('source') or 'manual').strip()
    if source not in dict(Post.SOURCE_CHOICES):
        return _fail('source must be xiaoyue/xiaoyu/manual', 400, request_id)

    tags = _parse_tags(data.get('tags'))
    if tags is None:
        return _fail('tags must be comma separated or a JSON array', 400, request_id)

    if kind == 'briefing':
        tags = [name for name in tags if name != '简讯']
        for required in ('全球趋势', '每日简讯'):
            if required not in tags:
                tags.append(required)

    pinned = str(data.get('pinned') or '').strip().lower() in ('1', 'true', 'yes', 'on')

    status = (data.get('status') or 'published').strip()
    if status not in dict(Post.STATUS_CHOICES):
        return _fail('status must be published/draft', 400, request_id, missing=['status'])

    deleted = str(data.get('deleted') or '').strip().lower() in ('1', 'true', 'yes', 'on')

    # 先落图片（同名覆盖），再把正文引用换成站内地址
    saved_images = _save_images(slug, image_files, brief_date or timezone.localdate()) if image_files else []
    if saved_images:
        mapping = {}
        for item, upload in zip(saved_images, image_files):
            mapping[item['name']] = item['url']
            original = os.path.basename((upload.name or '').replace('\\', '/')).strip()
            if original and original not in mapping:
                mapping[original] = item['url']
        body_md = _replace_image_refs(body_md, mapping)
        body_html = _replace_image_refs(body_html, mapping)

    post, created = Post.objects.update_or_create(
        slug=slug,
        defaults={
            'kind': kind,
            'title': title,
            'summary': (data.get('summary') or '').strip(),
            'body_md': body_md,
            'body_html': body_html,
            'source': source,
            'pinned': pinned,
            'date': brief_date,
            'status': status,
            'deleted_at': None,
        },
    )

    if attachment is not None:
        if post.attachment:
            post.attachment.delete(save=False)
        post.attachment = attachment
        post.save(update_fields=['attachment', 'updated_at'])

    if deleted:
        post.deleted_at = timezone.now()
        post.save(update_fields=['deleted_at', 'updated_at'])

    post.tags.set([Tag.objects.get_or_create(name=name)[0] for name in tags])

    # 发布后自检：能渲染、图片都在；问题只记 warnings，不阻断
    rendered = post.body_html if post.kind == 'artifact' else render_markdown(post.body_md)
    images_ok = all(default_storage.exists(item['path']) for item in saved_images)
    render_ok = bool(rendered.strip()) and images_ok

    warnings = []
    uploaded_names = [item['name'] for item in saved_images]
    unmatched = _unmatched_image_refs(post.body_md or post.body_html, uploaded_names)
    if unmatched:
        warnings.append('正文引用了未上传的图片：' + '、'.join(unmatched))
    if not post.summary:
        warnings.append('未提供 summary，首页与列表的导读会是空的')
    if post.kind == 'briefing' and not re.search(r'(?m)^##\s*(?:今日导读|本周导读)', post.body_md):
        warnings.append('正文缺少「## 今日导读」，阅读页不会生成导读卡片')

    replaced = not created
    logger.info(
        'publish rid=%s slug=%s kind=%s source=%s bytes=%s created=%s images=%s warnings=%s',
        request_id, post.slug, kind, source, total_bytes, created, len(saved_images), len(warnings),
    )

    return JsonResponse({
        'ok': True,
        'slug': post.slug,
        'url': reverse('pages:detail', args=[post.slug]),
        'created': created,
        'replaced': replaced,
        'status': post.status,
        'deleted': deleted,
        'images': [{'name': item['name'], 'url': item['url']} for item in saved_images],
        'warnings': warnings,
        'render_ok': render_ok,
        'request_id': request_id,
    })
