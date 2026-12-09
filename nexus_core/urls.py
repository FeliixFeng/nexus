from django.urls import path

from links import api_views as link_api

from . import icon_views, views

app_name = 'nexus_core'

urlpatterns = [
    path('', views.home, name='home'),
    path('icon/', icon_views.site_icon, name='site_icon'),

    path('api/links/', link_api.link_list, name='link_list'),
    path('api/links/create/', link_api.link_create, name='link_create'),
    path('api/links/<int:pk>/update/', link_api.link_update, name='link_update'),
    path('api/links/<int:pk>/delete/', link_api.link_delete, name='link_delete'),
]
