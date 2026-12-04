from __future__ import annotations

from prometheus_client import Counter, Histogram

GATEWAY_REQUEST_COUNT = Counter(
    "gateway_requests_total",
    "Total HTTP requests handled by the M1 API Gateway",
    ["method", "path", "status"],
)
GATEWAY_REQUEST_LATENCY = Histogram(
    "gateway_request_duration_seconds",
    "HTTP request latency in M1 API Gateway",
    ["method", "path"],
)
GATEWAY_CACHE_EVENTS = Counter(
    "gateway_cache_events_total",
    "Cache hit/miss counts for profiles and verdicts",
    ["kind", "outcome"],
)
GATEWAY_RATE_LIMIT_REJECTIONS = Counter(
    "gateway_rate_limit_rejections_total",
    "Total requests rejected due to rate limit",
)
