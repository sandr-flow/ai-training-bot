from prometheus_client import Counter, Histogram, start_http_server
import time
from functools import wraps
from typing import Any, Callable, Awaitable

try:
    # Optional import for type definition; if not available, use duck typing
    from aiogram.types import Message, CallbackQuery  # type: ignore
except Exception:  # pragma: no cover - safe fallback if aiogram is not imported
    Message = None  # type: ignore
    CallbackQuery = None  # type: ignore

# Public metric objects
METRIC_UPDATES_TOTAL = Counter(
    "bot_updates_total",
    "Total number of Telegram updates processed",
)

METRIC_HANDLER_LATENCY = Histogram(
    "bot_handler_latency_seconds",
    "Handler processing time",
    buckets=(0.01, 0.05, 0.1, 0.3, 1, 3, 10),
)

# Metrics with labels for observability by case/step/type
HANDLER_UPDATES = Counter(
    "bot_handler_updates_total",
    "Total number of updates processed by case/step",
    ["case", "step", "type"],
)

HANDLER_LATENCY_LABELED = Histogram(
    "bot_handler_latency_seconds_labeled",
    "Handler processing time by case/step",
    ["case", "step", "type"],
    buckets=(0.01, 0.05, 0.1, 0.3, 1, 3, 10),
)

# Input data validation metrics
VALIDATION_ERRORS_TOTAL = Counter(
    "bot_validation_errors_total",
    "Total number of input validation errors",
    ["error_type", "input_type"],
)

INPUT_SIZE_HISTOGRAM = Histogram(
    "bot_input_size_bytes",
    "Distribution of input data sizes",
    ["input_type"],
    buckets=(100, 500, 1000, 2000, 5000, 10000, 25000, 50000, 100000),
)

RATE_LIMIT_BLOCKS_TOTAL = Counter(
    "bot_rate_limit_blocks_total", 
    "Total number of requests blocked by rate limit",
    ["limit_type"],
)


def start_metrics(port: int) -> None:
    """Start Prometheus HTTP server on the specified port."""
    start_http_server(port)


def _detect_event_type(*args: Any, **kwargs: Any) -> str:
    """Attempt to detect event type for metric labels."""
    # First check kwargs
    for key in ("message", "callback_query", "event"):
        obj = kwargs.get(key)
        if obj is not None:
            return _map_obj_to_type(obj)

    # Fallback: scan positional arguments
    for obj in args:
        t = _map_obj_to_type(obj)
        if t != "other":
            return t
    return "other"


def _map_obj_to_type(obj: Any) -> str:
    try:
        if Message is not None and isinstance(obj, Message):
            return "message"
        if CallbackQuery is not None and isinstance(obj, CallbackQuery):
            return "callback_query"
    except Exception:
        pass
    # Duck typing as fallback
    if hasattr(obj, "text"):
        return "message"
    if hasattr(obj, "data") and hasattr(obj, "message"):
        return "callback_query"
    return "other"


def measure(case: str, step: str) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    """Decorator to collect metrics for handlers.

    - Increments global counter METRIC_UPDATES_TOTAL
    - Increments HANDLER_UPDATES metric with labels case/step/type
    - Observes latency in HANDLER_LATENCY_LABELED
    """

    def decorator(func: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            ev_type = _detect_event_type(*args, **kwargs)
            METRIC_UPDATES_TOTAL.inc()
            labels = {"case": case, "step": step, "type": ev_type}
            HANDLER_UPDATES.labels(**labels).inc()
            start = time.perf_counter()
            try:
                return await func(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - start
                HANDLER_LATENCY_LABELED.labels(**labels).observe(elapsed)

    return decorator
