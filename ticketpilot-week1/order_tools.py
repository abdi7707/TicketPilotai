"""Order lookup tools for TicketPilot AI.

This module provides a local, deterministic order database and tool functions
that Gemini can request via manual function calling.
"""

from __future__ import annotations

import re
from typing import Any, Callable

# Hardcoded local database containing exactly six fictional customer orders.
ORDERS: dict[str, dict[str, str]] = {
    "A123": {
        "order_id": "A123",
        "customer_name": "Maya Lin",
        "product": "Noise-Canceling Wireless Headphones",
        "status": "Shipped",
        "estimated_delivery": "2026-12-15",
    },
    "B456": {
        "order_id": "B456",
        "customer_name": "Jordan Patel",
        "product": "Ergonomic Mechanical Keyboard",
        "status": "Processing",
        "estimated_delivery": "2026-12-18",
    },
    "C789": {
        "order_id": "C789",
        "customer_name": "Elena Alvarez",
        "product": "4K USB-C Travel Monitor",
        "status": "Delivered",
        "estimated_delivery": "2026-12-08",
    },
    "D012": {
        "order_id": "D012",
        "customer_name": "Marcus Vance",
        "product": "Smart Desk Lamp Pro",
        "status": "Cancelled",
        "estimated_delivery": "N/A",
    },
    "E345": {
        "order_id": "E345",
        "customer_name": "Priya Nair",
        "product": "Aluminum Laptop Stand",
        "status": "Shipped",
        "estimated_delivery": "2026-12-14",
    },
    "F678": {
        "order_id": "F678",
        "customer_name": "Noah Brooks",
        "product": "100W GaN Fast Charger",
        "status": "Processing",
        "estimated_delivery": "2026-12-20",
    },
}

# Order IDs must be alphanumeric (optionally with hyphens or underscores).
_VALID_ORDER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,20}$")


def lookup_order_status(order_id: str) -> dict[str, Any]:
    """Look up the shipping status and details of a customer order by ID.

    Args:
        order_id: Unique alphanumeric order identifier (for example, "A123").

    Returns:
        A dictionary containing ``found: True`` and the order fields if the
        order exists, or ``found: False`` with an error/not-found message.
    """
    if not isinstance(order_id, str):
        return {
            "found": False,
            "order_id": "",
            "message": "Invalid order ID: order_id must be a string.",
        }

    normalized_id = order_id.strip().upper()
    if not normalized_id:
        return {
            "found": False,
            "order_id": "",
            "message": "Invalid order ID: order_id cannot be empty.",
        }

    if not _VALID_ORDER_ID_PATTERN.match(normalized_id):
        return {
            "found": False,
            "order_id": normalized_id,
            "message": (
                "Invalid order ID format. Expected 2-20 alphanumeric characters "
                "(e.g., A123)."
            ),
        }

    order = ORDERS.get(normalized_id)
    if order is None:
        return {
            "found": False,
            "order_id": normalized_id,
            "message": "Order not found",
        }

    return {
        "found": True,
        **order,
    }


CUSTOMERS: dict[str, dict[str, Any]] = {
    "maya.lin@example.com": {
        "customer_name": "Maya Lin",
        "email": "maya.lin@example.com",
        "order_ids": ["A123"],
    },
    "jordan.patel@example.com": {
        "customer_name": "Jordan Patel",
        "email": "jordan.patel@example.com",
        "order_ids": ["B456"],
    },
    "elena.alvarez@example.com": {
        "customer_name": "Elena Alvarez",
        "email": "elena.alvarez@example.com",
        "order_ids": ["C789"],
    },
    "marcus.vance@example.com": {
        "customer_name": "Marcus Vance",
        "email": "marcus.vance@example.com",
        "order_ids": ["D012"],
    },
    "priya.nair@example.com": {
        "customer_name": "Priya Nair",
        "email": "priya.nair@example.com",
        "order_ids": ["E345"],
    },
    "noah.brooks@example.com": {
        "customer_name": "Noah Brooks",
        "email": "noah.brooks@example.com",
        "order_ids": ["F678"],
    },
}

_VALID_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def lookup_customer(email: str) -> dict[str, Any]:
    """Look up a customer profile and associated order IDs by email address.

    Args:
        email: Customer email address (for example, "maya.lin@example.com").

    Returns:
        A dictionary containing ``found: True`` and ``order_ids`` if found,
        or ``found: False`` with a clear message.
    """
    if not isinstance(email, str):
        return {
            "found": False,
            "email": "",
            "message": "Invalid email: email must be a string.",
        }

    normalized_email = email.strip().lower()
    if not normalized_email or not _VALID_EMAIL_PATTERN.match(normalized_email):
        return {
            "found": False,
            "email": normalized_email,
            "message": "Invalid email format.",
        }

    customer = CUSTOMERS.get(normalized_email)
    if customer is None:
        return {
            "found": False,
            "email": normalized_email,
            "message": "Customer not found",
        }

    return {
        "found": True,
        **customer,
    }


# Explicit allowlist of tools that the agent is permitted to execute.
# Keeping an explicit registry prevents arbitrary code execution from model output.
ALLOWED_TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_order_status": lookup_order_status,
    "lookup_customer": lookup_customer,
}
