import html
import mimetypes
import re
from pathlib import Path

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render

from nexus_core.api_views import _check_auth

from .models import Post, Tag
from .render import render_markdown

INLINE_CONTENT_TYPES = {'application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'image/gif'}


def _plain_text(post):
    text = post.body_md or post.body_html or ''
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'[#*`>_|\-]+', ' ', text)
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _snippet(post, query, width=64):
    """命中片段：先转义再高亮，避免 XSS"""
    text = _plain_text(post)
    if not query or not text:
        return html.escape(post.excerpt)
    pos = text.lower().find(query.lower())
    if pos < 0:
        return html.escape(post.excerpt)
    start = max(0, pos - width)
    end = min(len(text), pos + len(query) + width)
    safe = html.escape(text[start:end])
    safe_query = html.escape(query)
    safe = safe.replace(safe_query, '<mark>' + safe_query + '</mark>')
    return ('…' if start > 0 else '') + safe + ('…' if end < len(text) else '')


def briefing_list(request):
    """简讯归档：按日期倒序、按月筛选、分页"""
    queryset = Post.objects.public().filter(kind='briefing').order_by('-date')

    month = (request.GET.get('month') or '').strip()
    if re.fullmatch(r'\d{4}-\d{2}', month):
        queryset = queryset.filter(date__year=int(month[:4]), date__month=int(month[5:]))
    else:
        month = ''

    months = []
    for value in (
        Post.objects.public()
        .filter(kind='briefing')
        .exclude(date__isnull=True)
        .values_list('date', flat=True)
    ):
        key = value.strftime('%Y-%m')
        if not months or months[-1]['key'] != key:
            months.append({'key': key, 'label': str(value.year) + ' 年 ' + str(value.month) + ' 月', 'count': 0})
        months[-1]['count'] += 1

    page = Paginator(queryset, 10).get_page(request.GET.get('page'))
    return render(request, 'pages/briefing_list.html', {
        'briefings': page,
        'page_obj': page,
        'months': months,
        'active_month': month,
        'extra_qs': '&month=' + month if month else '',
    })


def page_list(request):
    """全部发布：时间倒序 + 标签筛选，分页"""
    active_tag = (request.GET.get('tag') or '').strip()
    queryset = Post.objects.public().all().prefetch_related('tags')
    if active_tag:
        queryset = queryset.filter(tags__name=active_tag).distinct()
    page = Paginator(queryset, 12).get_page(request.GET.get('page'))
    tags = Tag.objects.filter(posts__isnull=False).distinct()
    return render(request, 'pages/page_list.html', {
        'posts': page,
        'page_obj': page,
        'tags': tags,
        'active_tag': active_tag,
        'extra_qs': '&tag=' + active_tag if active_tag else '',
    })


def search(request):
    """站内搜索：标题 / 导读 / 正文关键词，命中位置高亮"""
    query = (request.GET.get('q') or '').strip()
    results = []
    if query:
        posts = (
            Post.objects.public()
            .filter(
                Q(title__icontains=query)
                | Q(summary__icontains=query)
                | Q(body_md__icontains=query)
                | Q(body_html__icontains=query)
            )
            .prefetch_related('tags')[:50]
        )
        results = [{'post': post, 'snippet': _snippet(post, query)} for post in posts]
    return render(request, 'pages/search.html', {'results': results, 'query': query})


def feed(request):
    """RSS 2.0：最近 20 条公开内容"""
    posts = Post.objects.public().order_by('-published_at')[:20]
    return render(
        request,
        'pages/feed.xml',
        {'posts': posts},
        content_type='application/rss+xml; charset=utf-8',
    )


def detail(request, slug):
    """阅读页；草稿仅授权可看，已删除一律 404"""
    post = get_object_or_404(Post, slug=slug)
    if post.deleted_at is not None:
        raise Http404('post deleted')
    if post.status != 'published' and not _check_auth(request):
        raise Http404('post not published')

    context = {'post': post, 'body_html': render_markdown(post.body_md)}
    if post.kind == 'artifact':
        return render(request, 'pages/artifact.html', context)
    return render(request, 'pages/detail.html', context)


def media_file(request, path):
    """媒体文件服务；非预览类型强制下载"""
    root = Path(settings.MEDIA_ROOT).resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise Http404('media not found')

    content_type, _ = mimetypes.guess_type(target.name)
    content_type = content_type or 'application/octet-stream'
    response = FileResponse(target.open('rb'), content_type=content_type)
    response['X-Content-Type-Options'] = 'nosniff'
    if content_type not in INLINE_CONTENT_TYPES:
        response['Content-Disposition'] = 'attachment; filename="' + target.name + '"'
    return response
