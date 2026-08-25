import json
import re
from pathlib import Path


CUSTOMER_SAFE_FIELDS = {
    "order_id",
    "membership_tier",
    "items",
    "placed_at",
    "status",
    "status_updated_at",
    "shipped_at",
    "delivered_at",
    "carrier",
    "tracking_number",
    "estimated_delivery",
    "customer_safe_message",
}


def normalize_order_id(order_id: str) -> str:
    """
    Normalize harmless input differences.

    Examples:
        " ord-1007 " -> "ORD-1007"
        "ORD-1007"   -> "ORD-1007"
    """

    if not isinstance(order_id, str):
        raise ValueError("Order ID must be a string.")

    normalized = order_id.strip().upper()

    if not re.fullmatch(r"ORD-\d{4}", normalized):
        raise ValueError("Malformed order ID.")

    return normalized


class OrderLookup:

    def __init__(
        self,
        orders_path: str = "data/orders.json",
    ):
        self.orders_path = Path(orders_path)

        with open(
            self.orders_path,
            "r",
            encoding="utf-8",
        ) as file:
            data = json.load(file)

        self.orders = data["orders"]

    def lookup(self, order_id: str) -> dict:
        """
        Perform an order lookup.

        The returned object explicitly distinguishes:

        lookup_performed = True
        found = True/False

        This prevents the agent from confusing
        "order not found" with "lookup failed".
        """

        normalized_id = normalize_order_id(order_id)

        order = next(
            (
                order
                for order in self.orders
                if order.get("order_id") == normalized_id
            ),
            None,
        )

        # The lookup itself succeeded, but the order
        # does not exist.
        if order is None:
            return {
                "lookup_performed": True,
                "found": False,
                "order_id": normalized_id,
                "message": (
                    "Order was not found. "
                    "Please check the order ID or contact support."
                ),
            }

        result = {
            "lookup_performed": True,
            "found": True,
            "order_id": order["order_id"],
        }

        # Only customer-safe fields can enter model context.
        for field in CUSTOMER_SAFE_FIELDS:

            if field not in order:
                continue

            if field == "items":

                result["items"] = [
                    {
                        "name": item.get("name"),
                        "quantity": item.get("quantity"),
                        "final_sale": item.get("final_sale"),
                    }
                    for item in order["items"]
                ]

            else:
                result[field] = order[field]

        # Cancelled/returned orders must not expose
        # stale delivery information.
        if result.get("status") in {
            "cancelled",
            "returned",
        }:

            result.pop("carrier", None)
            result.pop("tracking_number", None)
            result.pop("estimated_delivery", None)

        # Explicitly represent missing ETA.
        if (
            result.get("status") == "shipped"
            and result.get("estimated_delivery") is None
        ):
            result["delivery_estimate_available"] = False

        return result