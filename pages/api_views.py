import json
import re
from datetime import date

from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from nexus_core.api_views import _check_auth

from .models import Post, Tag

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'webp', 'gif', 'svg', 'html', 'md', 'txt', 'json'}
BODY_FIELDS = {'md': 'body_md', 'txt': 'body_md', 'html': 'body_html'}
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,199}$')
MAX_TAGS = 10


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

    if body_file is not None:
        field = BODY_FIELDS.get(_extension(body_file.name))
        if field is None:
            return _fail('body_file must be .md, .txt or .html')
        content = body_file.read().decode('utf-8', errors='replace')
        if field == 'body_md':
            body_md = content
        else:
            body_html = content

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
    })
