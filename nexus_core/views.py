from django.shortcuts import render

from links.models import Link
from pages.models import Post


def home(request):
    """首页「今天」— 今日简讯 + 最新发布 + 常用链接"""
    links = Link.objects.filter(is_visible=True)
    today_briefing = Post.objects.filter(kind='briefing').order_by('-date').first()

    latest_posts = Post.objects.all().prefetch_related('tags')
    if today_briefing is not None:
        latest_posts = latest_posts.exclude(pk=today_briefing.pk)

    return render(request, 'nexus_core/home.html', {
        'today_briefing': today_briefing,
        'latest_posts': latest_posts[:6],
        'all_links': links[:8],
    })
