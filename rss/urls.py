from django.urls import path

from . import views

app_name = "rss"

urlpatterns = [
    # 今日日报（最新一天，打开即读）
    path("", views.today, name="today"),
    # 日报存档索引
    path("brief/", views.brief_index, name="brief"),
    # 某一天的日报
    path("brief/<str:day>/", views.brief_day, name="brief_day"),
    # 站内阅读（正文来自 hub 全文）
    path("article/<str:item_id>/", views.article, name="article"),
    path("lab/", views.lab, name="lab"),
]
