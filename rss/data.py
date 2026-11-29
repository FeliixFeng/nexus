from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import mock_data
from .hub_client import fetch_items, parse_hub_time
from .llm import DOMAIN_LABELS
from .models import DailyBrief, FeedItem, PullCursor

SOURCE_ICONS = {
    "量子位": "🤖",
    "Hacker News": "🟧",
    "InfoQ": "📐",
    "少数派": "✨",
    "阮一峰的网络日志": "📖",
    "阮一峰的网络日志": "📖",
    "GitHub Blog": "🐙",
    "GitHub": "🐙",
}

SOURCE_DOMAINS = {
    "量子位": "ai",
    "Hacker News": "community",
    "InfoQ": "dev",
    "少数派": "product",
    "阮一峰的网络日志": "dev",
    "GitHub Blog": "dev",
    "GitHub": "dev",
}

# 每源每日入库上限（中文源无热度参数，入口限额兜底；未列出的源不限）
SOURCE_DAILY_LIMITS = {
    "InfoQ": 3,
    "量子位": 3,
    "少数派": 2,
}

ITEM_RETENTION_DAYS = 7


def _icon_for(source: str) -> str:
    if source in SOURCE_ICONS:
        return SOURCE_ICONS[source]
    return "📰"


def _domain_for(source: str) -> str:
    return SOURCE_DOMAINS.get(source, "dev")


def upsert_item(raw: dict[str, Any]) -> tuple[FeedItem, str]:
    hub_id = str(raw.get("id") or "").strip()
    if not hub_id:
        raise ValueError("hub item missing id")

    title = str(raw.get("title") or "").strip()
    url = str(raw.get("url") or "").strip()
    source = str(raw.get("source") or "unknown").strip()
    body = str(raw.get("summary") or raw.get("body") or "")
    published = parse_hub_time(raw.get("published_at"))
    fetched = parse_hub_time(raw.get("fetched_at"))

    defaults = {
        "source": source,
        "title": title,
        "url": url,
        "body": body,
        "domain": _domain_for(source),
        "icon": _icon_for(source),
        "published_at": published,
        "fetched_at": fetched,
    }

    obj, created = FeedItem.objects.update_or_create(
        hub_id=hub_id,
        defaults=defaults,
    )
    return obj, "created" if created else "updated"


def pull_items(limit: int = 50, reset_cursor: bool = False) -> dict[str, Any]:
    cursor = PullCursor.get_since("hub_items")
    if reset_cursor:
        cursor.since = None
        cursor.save(update_fields=["since", "updated_at"])

    since = cursor.since
    result = fetch_items(since=since, limit=limit)
    items = result["items"]

    created = updated = 0
    newest = since
    with transaction.atomic():
        for raw in items:
            _, action = upsert_item(raw)
            if action == "created":
                created += 1
            else:
                updated += 1
            pub = parse_hub_time(raw.get("published_at")) or parse_hub_time(raw.get("fetched_at"))
            if pub and (newest is None or pub > newest):
                newest = pub

        # advance cursor only after successful upserts
        advance_to = result.get("server_time") or newest
        if advance_to and (cursor.since is None or advance_to > cursor.since):
            cursor.since = advance_to
            cursor.save(update_fields=["since", "updated_at"])

    return {
        "fetched": result["count"],
        "created": created,
        "updated": updated,
        "since": cursor.since.isoformat() if cursor.since else "",
    }


def apply_source_limits(today: Any = None) -> dict[str, int]:
    if today is None:
        today = timezone.localdate()
    trimmed: dict[str, int] = {}
    for source, cap in SOURCE_DAILY_LIMITS.items():
        qs = FeedItem.objects.filter(source=source, pulled_at__date=today)
        keep = list(qs.order_by("-published_at", "-fetched_at").values_list("id", flat=True)[:cap])
        drop = qs.exclude(id__in=keep)
        n, _ = drop.delete()
        if n:
            trimmed[source] = n
    return trimmed


def purge_old_items(days: int = ITEM_RETENTION_DAYS) -> int:
    cutoff = timezone.now() - timedelta(days=days)
    n, _ = FeedItem.objects.filter(pulled_at__lt=cutoff).delete()
    return n


def items_for_brief(hours: int = 24, cap: int = 40) -> list[FeedItem]:
    since = timezone.now() - timedelta(hours=hours)
    fresh = FeedItem.objects.filter(
        Q(published_at__gte=since) | Q(published_at__isnull=True, pulled_at__gte=since)
    )
    return list(fresh.order_by("-published_at")[:cap])


def items_for_brief_day(day: date, cap: int = 40) -> list[FeedItem]:
    """回填用：选指定自然日（本地时区 00:00~次日 00:00）的条目，口径对齐 items_for_brief。"""
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = start + timedelta(days=1)
    fresh = FeedItem.objects.filter(
        Q(published_at__gte=start, published_at__lt=end)
        | Q(published_at__isnull=True, pulled_at__gte=start, pulled_at__lt=end)
    )
    return list(fresh.order_by("-published_at")[:cap])


def has_real_data() -> bool:
    return FeedItem.objects.exists()


def get_item(item_id: str) -> dict | None:
    obj = FeedItem.objects.filter(hub_id=item_id).first()
    if obj is not None:
        return obj.as_view_dict()
    return mock_data.get_item(item_id)


_MD_ENTRY_RE = re.compile(
    r"^(?:-\s+)?\*\*\[(?P<title>[^\]]+)\]\((?P<url>[^)\s]+)\)\*\*(?:\s*[—\-–]\s*(?P<note>.+))?$"
)


def parse_brief_body(body: str) -> list[dict[str, Any]]:
    """日报正文按 ## 分组拆成结构化条目，供 brief 页渲染（兼容 LLM 段落式与回填列表式）。"""
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in (body or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            current = {"label": line[3:].strip(), "items": []}
            sections.append(current)
            continue
        m = _MD_ENTRY_RE.match(line)
        if m:
            if current is None:
                current = {"label": "", "items": []}
                sections.append(current)
            current["items"].append(
                {
                    "title": m.group("title").strip(),
                    "url": m.group("url").strip(),
                    "note": (m.group("note") or "").strip(),
                }
            )
    return [s for s in sections if s["items"]]


_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_WORD_RE = re.compile(r"[A-Za-z]+")


def read_minutes(text: str) -> int:
    """粗估阅读时长：中文 400 字/分、英文 220 词/分；上限 60 分钟（正文常带页面噪音）。"""
    if not text:
        return 0
    cjk = len(_CJK_RE.findall(text))
    words = len(_WORD_RE.findall(text))
    if not cjk and not words:
        return 0
    minutes = cjk / 400 + words / 220
    return max(1, min(60, round(minutes)))


def _brief_sections(body: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parsed = parse_brief_body(body)
    if not parsed:
        return []
    by_url = {i["url"]: i for i in items if i.get("url")}
    grouped: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for sec in parsed:
        for entry in sec["items"]:
            db = by_url.get(entry["url"])
            if db is not None:
                note = entry["note"]
                if note == db.get("source"):
                    note = ""
                label = DOMAIN_LABELS.get(db.get("domain") or "other", sec["label"] or "其他")
                row = {
                    "id": db.get("id") or "",
                    "title": db.get("title") or entry["title"],
                    "url": entry["url"],
                    "note": note,
                    "source": db.get("source") or "",
                    "icon": db.get("icon") or "📰",
                    "read_min": db.get("read_min") or 0,
                }
            else:
                label = sec["label"] or "其他"
                row = {**entry, "id": "", "source": "", "icon": "📰", "read_min": 0}
            if label not in grouped:
                grouped[label] = []
                order.append(label)
            grouped[label].append(row)
    return [{"label": lab, "items": grouped[lab]} for lab in order]


_WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _light_item(o: FeedItem) -> dict[str, Any]:
    """列表用轻量条目：不带正文，避免每次渲染搬运几十 KB。"""
    return {
        "id": o.hub_id,
        "source": o.source,
        "title": o.title,
        "url": o.url,
        "domain": o.domain or "dev",
        "icon": o.icon or "📰",
        "body_len": len(o.body or ""),
        "read_min": read_minutes(o.body or ""),
        "published_at": o.iso_published(),
    }


def _brief_row(obj: DailyBrief, resolve_items: bool) -> dict:
    items: list[dict] = []
    if resolve_items and obj.item_ids:
        rows = FeedItem.objects.filter(hub_id__in=obj.item_ids).only(
            "hub_id", "source", "title", "url", "domain", "icon", "body"
        )
        by_id = {r.hub_id: r for r in rows}
        items = [_light_item(by_id[hid]) for hid in obj.item_ids if hid in by_id]
    data = obj.as_view_dict(items)
    data["weekday"] = _WEEKDAYS[obj.brief_date.weekday()]
    data["date_human"] = f"{obj.brief_date.month}月{obj.brief_date.day}日"
    data["date_short"] = f"{obj.brief_date.month:02d}-{obj.brief_date.day:02d}"
    if resolve_items:
        data["sections"] = _brief_sections(obj.body, items)
        data["read_min"] = sum(i["read_min"] for i in items)
    return data


def brief_list(limit: int = 30) -> list[dict]:
    if not has_real_data():
        return [mock_data.daily_brief()]
    qs = DailyBrief.objects.order_by("-brief_date")[:limit]
    return [_brief_row(o, resolve_items=False) for o in qs]


def brief_detail(day: str | None = None) -> dict | None:
    if not has_real_data():
        return mock_data.daily_brief()
    qs = DailyBrief.objects.all()
    if day:
        qs = qs.filter(brief_date=day)
    obj = qs.order_by("-brief_date").first()
    if obj is None:
        return None
    return _brief_row(obj, resolve_items=True)


def brief_neighbors(day: str) -> dict[str, str]:
    """上一天 / 下一天，供日报底部翻页。"""
    qs = DailyBrief.objects.all()
    prev_obj = qs.filter(brief_date__lt=day).order_by("-brief_date").first()
    next_obj = qs.filter(brief_date__gt=day).order_by("brief_date").first()
    return {
        "prev": prev_obj.brief_date.isoformat() if prev_obj else "",
        "next": next_obj.brief_date.isoformat() if next_obj else "",
    }


def brief_day_of_item(hub_id: str) -> str:
    """反查条目所属日报的日期（取最近的一篇）。"""
    for obj in DailyBrief.objects.order_by("-brief_date").only("brief_date", "item_ids")[:20]:
        if hub_id in (obj.item_ids or []):
            return obj.brief_date.isoformat()
    return ""


def reader_context(hub_id: str) -> dict | None:
    """阅读页：正文 + 上下条 + 所属日报。"""
    obj = FeedItem.objects.filter(hub_id=hub_id).first()
    if obj is None:
        item = mock_data.get_item(hub_id)
        return {"item": item, "prev": None, "next": None, "brief_date": ""} if item else None

    brief_date = brief_day_of_item(hub_id)
    prev_item = next_item = None
    if brief_date:
        brief = DailyBrief.objects.filter(brief_date=brief_date).first()
        ids = list(brief.item_ids or []) if brief else []
        if hub_id in ids:
            i = ids.index(hub_id)
            if i > 0:
                prev_item = _light_item(FeedItem.objects.get(hub_id=ids[i - 1]))
            if i + 1 < len(ids):
                next_item = _light_item(FeedItem.objects.get(hub_id=ids[i + 1]))

    data = obj.as_view_dict()
    data["read_min"] = read_minutes(obj.body or "")
    data["published_label"] = (
        f"{obj.published_at.month}月{obj.published_at.day}日" if obj.published_at else ""
    )
    return {"item": data, "prev": prev_item, "next": next_item, "brief_date": brief_date}
