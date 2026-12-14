import json

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

PIN_MAX_FAILURES = 5
PIN_LOCK_SECONDS = 600


def _client_ip(request):
    forwarded = request.META.get('HTTP_X_REAL_IP') or request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def _fail_key(request):
    return 'pin-fail:' + _client_ip(request)


@csrf_exempt
@require_http_methods(["POST"])
def verify_pin(request):
    """验证 PIN；失败计数超过阈值后锁定 10 分钟（服务端缓存计数）"""
    key = _fail_key(request)
    failures = cache.get(key, 0) or 0
    if failures >= PIN_MAX_FAILURES:
        return JsonResponse({'success': False, 'error': '尝试过于频繁，请 10 分钟后再试'}, status=429)

    try:
        data = json.loads(request.body or b'{}')
        pin = str(data.get('pin', ''))
    except (ValueError, AttributeError):
        return JsonResponse({'success': False, 'error': '请求格式错误'}, status=400)

    if pin and pin == settings.NEXUS_PIN:
        cache.delete(key)
        request.session['pin_verified'] = True
        request.session.set_expiry(86400 * 7)
        return JsonResponse({'success': True})

    try:
        failures = cache.incr(key)
    except ValueError:
        cache.set(key, 1, PIN_LOCK_SECONDS)
        failures = 1

    if failures >= PIN_MAX_FAILURES:
        return JsonResponse({'success': False, 'error': '尝试过于频繁，请 10 分钟后再试'}, status=429)
    return JsonResponse({'success': False, 'error': '密码错误'})


def is_pin_verified(request):
    """检查PIN是否已验证"""
    return request.session.get('pin_verified', False)


@csrf_exempt
@require_http_methods(["POST"])
def lock_pin(request):
    """锁定，清除PIN状态"""
    request.session.pop('pin_verified', None)
    return JsonResponse({'success': True})
