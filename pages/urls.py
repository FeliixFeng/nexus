from django.urls import path

from . import api_views, views

app_name = 'pages'

urlpatterns = [
    path('briefings/', views.briefing_list, name='briefing_list'),
    path('pages/', views.page_list, name='page_list'),
    path('search/', views.search, name='search'),
    path('feed.xml', views.feed, name='feed'),
    path('p/<slug:slug>/', views.detail, name='detail'),
    path('api/publish/', api_views.publish_endpoint, name='publish'),
    path('media/<path:path>', views.media_file, name='media_file'),
]
