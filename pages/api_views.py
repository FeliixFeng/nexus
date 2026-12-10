import json
import os
import re
from datetime import date

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from nexus_core.api_views import _check_auth

from .models import Post, Tag

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'webp', 'gif', 'svg', 'html', 'md', 'txt', 'json'}
BODY_FIELDS = {'md': 'body_md', 'txt': 'body_md', 'html': 'body_html'}
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,199}$')
MAX_TAGS = 10

# 正文内嵌图片：只允许位图，最多 10 张
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
MAX_IMAGES = 10


def _fail(message: str, status: int = 400):
    return JsonResponse({'ok': False, 'error': message}, status=status)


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


def _save_images(slug: str, files) -> list:
    """保存图片到 pages/YYYY/MM/<slug>/，同名覆盖；返回 [{name, url}]"""
    now = timezone.localtime()
    saved = []
    for upload in files:
        basename = _clean_basename(upload.name)
        key = f'pages/{now:%Y}/{now:%m}/{slug}/{basename}'
        if default_storage.exists(key):
            default_storage.delete(key)
        default_storage.save(key, upload)
        saved.append({'name': basename, 'url': _media_url(key)})
    return saved


def _replace_image_refs(text: str, mapping: dict) -> str:
    """把正文里指向已上传图片的引用替换成站内 /media 地址"""
    if not text or not mapping:
        return text

    # 1) 占位符 {{image:name}}
    def placeholder(match):
        return mapping.get(match.group(1).strip(), match.group(0))

    text = re.sub(r'\{\{image:([^}]+)\}\}', placeholder, text)

    # 2) Markdown 图片语法：按 URL 的 basename 匹配，未匹配保持原样
    def md_image(match):
        alt, url, tail = match.group(1), match.group(2), match.group(3) or ''
        base = os.path.basename(url.split('?', 1)[0].split('#', 1)[0])
        target = mapping.get(base)
        if not target:
            return match.group(0)
        return f'![{alt}]({target}{tail})'

    text = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(\s+"[^"]*")?\)', md_image, text)

    # 3) 带目录的相对路径（images/chip.jpg、images-2026-12-10/chip.jpg、./chip.jpg）
    names = sorted(mapping, key=len, reverse=True)
    if names:
        pattern = '|'.join(re.escape(name) for name in names)
        relative = re.compile(
            r'(?<![\w:/.\-])(?:(?:\./)|(?:[A-Za-z0-9_.\-]+/)+)(' + pattern + r')(?![\w.\-])'
        )
        text = relative.sub(lambda m: mapping.get(m.group(1), m.group(0)), text)

    return text


@csrf_exempt
@require_POST
def publish(request):
    """AI 发布通道：briefing 按日期 upsert，其余按 slug upsert"""
    if not _check_auth(request):
        return _fail('unauthorized', 403)

    data = _payload(request)
    if data is None:
        return _fail('invalid json')

    kind = (data.get('kind') or '').strip()
    if kind not in dict(Post.KIND_CHOICES):
        return _fail('kind must be briefing/page/artifact/file')

    title = (data.get('title') or '').strip()
    if not title:
        return _fail('title required')

    brief_date = None
    if kind == 'briefing':
        try:
            brief_date = date.fromisoformat((data.get('date') or '').strip())
        except ValueError:
            return _fail('date must be YYYY-MM-DD')
        slug = f'briefing-{brief_date.isoformat()}'
    else:
        slug = (data.get('slug') or '').strip().lower()
        if not SLUG_RE.match(slug):
            return _fail('slug required: lowercase letters, digits, hyphens')

    body_md = data.get('body_md') or ''
    body_html = data.get('body_html') or ''
    body_file = request.FILES.get('body_file')
    attachment = request.FILES.get('attachment')

    for upload in (body_file, attachment):
        if upload is None:
            continue
        if _extension(upload.name) not in ALLOWED_EXTENSIONS:
            return _fail(f'file type .{_extension(upload.name)} not allowed')
        if upload.size > MAX_UPLOAD_BYTES:
            return _fail('file exceeds 20MB', 413)

    image_files = _image_files(request)
    if len(image_files) > MAX_IMAGES:
        return _fail(f'too many images (max {MAX_IMAGES})')
    for upload in image_files:
        ext = _extension(upload.name)
        if ext not in IMAGE_EXTENSIONS:
            return _fail(f'image type .{ext} not allowed')
        if upload.size > MAX_UPLOAD_BYTES:
            return _fail('image exceeds 20MB', 413)

    if body_file is not None:
        field = BODY_FIELDS.get(_extension(body_file.name))
        if field is None:
            return _fail('body_file must be .md, .txt or .html')
        content = body_file.read().decode('utf-8', errors='replace')
        if field == 'body_md':
            body_md = content
        else:
            body_html = content

    # 先落图片（同名覆盖），再把正文引用换成站内地址
    saved_images = _save_images(slug, image_files) if image_files else []
    if saved_images:
        mapping = {}
        for item, upload in zip(saved_images, image_files):
            mapping[item['name']] = item['url']
            # 原始文件名（如含空格/被清洗过）也允许命中
            original = os.path.basename((upload.name or '').replace('\\', '/')).strip()
            if original and original not in mapping:
                mapping[original] = item['url']
        body_md = _replace_image_refs(body_md, mapping)
        body_html = _replace_image_refs(body_html, mapping)

    if kind in ('briefing', 'page') and not body_md.strip():
        return _fail('body_md required for briefing/page')
    if kind == 'artifact' and not body_html.strip():
        return _fail('body_html required for artifact')
    if kind == 'file' and attachment is None:
        return _fail('attachment required for file')

    source = (data.get('source') or 'manual').strip()
    if source not in dict(Post.SOURCE_CHOICES):
        return _fail('source must be xiaoyue/xiaoyu/manual')

    tags = _parse_tags(data.get('tags'))
    if tags is None:
        return _fail('tags must be comma separated or a JSON array')

    pinned = str(data.get('pinned') or '').strip().lower() in ('1', 'true', 'yes', 'on')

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
        },
    )

    if attachment is not None:
        if post.attachment:
            post.attachment.delete(save=False)
        post.attachment = attachment
        post.save(update_fields=['attachment', 'updated_at'])

    post.tags.set([Tag.objects.get_or_create(name=name)[0] for name in tags])

    return JsonResponse({
        'ok': True,
        'slug': post.slug,
        'url': reverse('pages:detail', args=[post.slug]),
        'created': created,
        'images': saved_images,
    })
