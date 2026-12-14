import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render

from .models import Post, Tag
from .render import render_markdown

# 只有这些类型内联预览；其余（svg/html/md/txt/json…）强制下载，避免同源执行脚本
INLINE_CONTENT_TYPES = {'application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'image/gif'}


def briefing_list(request):
    """简讯归档：按日期倒序，分页"""
    queryset = Post.objects.filter(kind='briefing').order_by('-date')
    page = Paginator(queryset, 10).get_page(request.GET.get('page'))
    return render(request, 'pages/briefing_list.html', {'briefings': page, 'page_obj': page})


def page_list(request):
    """全部发布：时间倒序 + 标签筛选，分页"""
    active_tag = (request.GET.get('tag') or '').strip()
    queryset = Post.objects.all().prefetch_related('tags')
    if active_tag:
        queryset = queryset.filter(tags__name=active_tag).distinct()
    page = Paginator(queryset, 12).get_page(request.GET.get('page'))
    tags = Tag.objects.filter(posts__isnull=False).distinct()
    return render(request, 'pages/page_list.html', {
        'posts': page,
        'page_obj': page,
        'tags': tags,
        'active_tag': active_tag,
        'extra_qs': f'&tag={active_tag}' if active_tag else '',
    })


def search(request):
    """站内搜索：标题 / 导读 / 正文关键词，公开可读"""
    query = (request.GET.get('q') or '').strip()
    posts = Post.objects.none()
    if query:
        posts = Post.objects.filter(
            Q(title__icontains=query)
            | Q(summary__icontains=query)
            | Q(body_md__icontains=query)
            | Q(body_html__icontains=query)
        ).prefetch_related('tags')
    return render(request, 'pages/search.html', {'posts': posts, 'query': query})


def feed(request):
    """RSS 2.0：最近 20 条发布，公开订阅"""
    posts = Post.objects.all().order_by('-published_at')[:20]
    return render(
        request,
        'pages/feed.xml',
        {'posts': posts},
        content_type='application/rss+xml; charset=utf-8',
    )


def detail(request, slug):
    """阅读页：Markdown 渲染 / artifact 沙箱 / 附件预览"""
    post = get_object_or_404(Post, slug=slug)
    context = {'post': post, 'body_html': render_markdown(post.body_md)}
    if post.kind == 'artifact':
        return render(request, 'pages/artifact.html', context)
    return render(request, 'pages/detail.html', context)


def media_file(request, path):
    """媒体文件服务：生产 DEBUG=False 也能访问；非预览类型强制下载"""
    root = Path(settings.MEDIA_ROOT).resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise Http404('media not found')

    content_type, _ = mimetypes.guess_type(target.name)
    content_type = content_type or 'application/octet-stream'
    response = FileResponse(target.open('rb'), content_type=content_type)
    response['X-Content-Type-Options'] = 'nosniff'
    if content_type not in INLINE_CONTENT_TYPES:
        response['Content-Disposition'] = f'attachment; filename="{target.name}"'
    return response
