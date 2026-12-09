from django.contrib import admin
from django.urls import include, path

from nexus_core.pin_utils import lock_pin, verify_pin

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('pages.urls')),
    path('', include('nexus_core.urls')),
    path('links/', include('links.urls')),
    path('api/verify-pin/', verify_pin, name='verify_pin'),
    path('api/lock-pin/', lock_pin, name='lock_pin'),
]
