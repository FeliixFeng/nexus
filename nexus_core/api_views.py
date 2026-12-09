from django.conf import settings

from nexus_core.pin_utils import is_pin_verified


def _check_auth(request):
    """写入鉴权：X-Nexus-Key 或已验证的 PIN session"""
    api_key = request.headers.get('X-Nexus-Key', '')
    if api_key and api_key == settings.NEXUS_API_KEY:
        return True
    return is_pin_verified(request)
