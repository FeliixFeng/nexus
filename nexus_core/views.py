from django.shortcuts import render
from django.utils import timezone

from links.models import Link
from pages.models import Post


def home(request):
    """首页仪表盘：今天的内容 + 最近发布 + 链接入口"""
    links = Link.objects.filter(is_visible=True)
    briefings = Post.objects.public().filter(kind='briefing').order_by('-date')
    today_briefing = briefings.first()

    latest = Post.objects.public().ordered_by_display().prefetch_related('tags')
    if today_briefing is not None:
        latest = latest.exclude(pk=today_briefing.pk)

    last_updated = Post.objects.public().order_by('-updated_at').values_list('updated_at', flat=True).first()
    today = timezone.localdate()

    return render(request, 'nexus_core/home.html', {
        'today': today,
        'today_briefing': today_briefing,
        'briefing_is_today': bool(today_briefing and today_briefing.date == today),
        'latest_posts': latest[:5],
        'all_links': links[:6],
        'briefing_count': briefings.count(),
        'post_count': Post.objects.public().count(),
        'last_updated': last_updated,
    })
