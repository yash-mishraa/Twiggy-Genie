import asyncio
import json
import uuid
from collections import defaultdict
from typing import Any

from app.models.order import Order

_STATUS_MESSAGES = {
    "PLACED": "Order placed.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Food preparation started.",
    "OUT_FOR_DELIVERY": "Order is out for delivery (simulated).",
    "DELIVERED": "Order delivered (simulated).",
    "CANCELLED": "Order cancelled.",
}


class OrderEventBus:
    """In-process per-user pub/sub bus for simulated order-status SSE updates."""

    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, user_id: uuid.UUID) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=50)
        self._subscribers[user_id].add(q)
        return q

    def unsubscribe(self, user_id: uuid.UUID, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(user_id)
        if subs is not None:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(user_id, None)

    def publish_order_status(self, order: Order) -> None:
        subs = self._subscribers.get(order.user_id)
        if not subs:
            return
        payload = {
            "id": str(order.id),
            "order_id": str(order.id),
            "restaurant_id": order.restaurant_id,
            "restaurant_name": order.restaurant_name,
            "status": order.status,
            "total_amount": order.total_amount,
            "eta_minutes": order.eta_minutes,
            "status_updated_at": order.status_updated_at.isoformat(),
            "message": _STATUS_MESSAGES.get(order.status, f"Order status: {order.status}"),
        }
        for q in list(subs):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass


order_event_bus = OrderEventBus()


def format_order_sse(event: str, data: dict[str, Any]) -> str:
    """Serialize an order SSE frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"
