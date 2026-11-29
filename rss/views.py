from __future__ import annotations

from django.http import Http404
from django.shortcuts import render

from nexus_core.pin_utils import is_pin_verified

from . import data, mock_data


def _base(request, active: str, title: str) -> dict:
    return {
        "is_editor": is_pin_verified(request),
        "view": active,
        "page_title": title,
        "using_live": data.has_real_data(),
    }


def today(request):
    """今日日报：打开就是今天，不再先过一层列表。"""
    brief_data = data.brief_detail()
    ctx = _base(request, "today", brief_data["title"] if brief_data else "资讯")
    if brief_data is not None:
        ctx.update(
            brief=brief_data,
            neighbors=data.brief_neighbors(brief_data["date"]),
            nav_position="today",
        )
    return render(request, "rss/today.html", ctx)


def brief_index(request):
    """日报存档：按天倒序的紧凑索引。"""
    ctx = _base(request, "brief", "日报存档")
    ctx.update(briefs=data.brief_list(60))
    return render(request, "rss/brief_index.html", ctx)


def brief_day(request, day: str | None = None):
    brief_data = data.brief_detail(day)
    if brief_data is None:
        if day is not None or data.has_real_data():
            raise Http404("brief not found")
        brief_data = mock_data.daily_brief()
    ctx = _base(request, "brief", brief_data["title"])
    ctx.update(
        brief=brief_data,
        neighbors=data.brief_neighbors(brief_data["date"]),
        nav_position="day",
    )
    return render(request, "rss/brief.html", ctx)


def article(request, item_id: str):
    ctx_data = data.reader_context(item_id)
    if ctx_data is None:
        raise Http404("article not found")
    item = ctx_data["item"]
    ctx = _base(request, "", item["title"])
    ctx.update(ctx_data)
    return render(request, "rss/article.html", ctx)


_LAB_HUB_IDS = (
    "68987cf7bfa3a97d",
    "97cbf345f3b21d9c",
    "8af43df9c184e8d8",
)


def lab(request):
    items = []
    for hid in _LAB_HUB_IDS:
        row = data.get_item(hid)
        if row is not None:
            items.append(row)
    ctx = _base(request, "lab", "打开方式试验台")
    ctx.update(items=items)
    return render(request, "rss/lab.html", ctx)
