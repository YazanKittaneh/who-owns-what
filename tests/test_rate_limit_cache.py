import json

from django.http import JsonResponse
from django.test import RequestFactory, override_settings
from django_ratelimit.decorators import ratelimit

from wow.apiutil import api, client_ip

NOTHING_LISTENS_HERE = "redis://127.0.0.1:1/1?socket_connect_timeout=1"


@api
@ratelimit(key=client_ip, rate="1/m", block=True)
def limited(request):
    return JsonResponse({"ok": True})


@override_settings(
    RATELIMIT_ENABLE=True,
    CACHES={
        "default": {
            "BACKEND": "project.cache.RateLimitCache",
            "LOCATION": NOTHING_LISTENS_HERE,
        }
    },
)
def test_without_redis_requests_are_served_and_still_limited():
    first = limited(RequestFactory().get("/", REMOTE_ADDR="192.0.2.1"))
    assert first.status_code == 200
    assert json.loads(first.content) == {"ok": True}
    assert (
        limited(RequestFactory().get("/", REMOTE_ADDR="192.0.2.1")).status_code == 429
    )
    assert (
        limited(RequestFactory().get("/", REMOTE_ADDR="192.0.2.2")).status_code == 200
    )


@override_settings(RATELIMIT_ENABLE=True)
def test_requests_are_limited_when_the_cache_works():
    statuses = [limited(RequestFactory().get("/")).status_code for _ in range(3)]
    assert 429 in statuses
