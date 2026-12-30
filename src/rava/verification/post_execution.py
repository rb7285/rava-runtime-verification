"""Post-execution checks for state-changing sandbox tools."""

from __future__ import annotations

from typing import Any


def verify_post_execution(
    tool_name: str,
    arguments: dict[str, Any],
    result_data: Any,
) -> tuple[bool, str]:
    """Check that a mutation result reflects the requested state change."""
    if not isinstance(result_data, dict):
        return False, "Post-execution check failed: result is not a state record."

    checks: dict[str, tuple[str, Any]] = {
        "update_ticket_status": ("status", arguments.get("status")),
        "update_record_value": ("field_value", arguments.get("field_value")),
        "book_slot": ("status", "booked"),
        "release_slot": ("status", "open"),
        "cancel_order": ("status", "cancelled"),
        "apply_mock_refund": ("status", "mock_refunded"),
    }

    if tool_name == "update_cart_quantity":
        items = result_data.get("items")
        if not isinstance(items, list):
            return False, "Post-execution check failed: cart items are missing."

        expected_sku = arguments.get("sku")
        expected_quantity = arguments.get("quantity")
        matched = any(
            isinstance(item, dict)
            and item.get("sku") == expected_sku
            and item.get("quantity") == expected_quantity
            for item in items
        )
        if not matched:
            return False, "Post-execution check failed: cart quantity does not match."
        return True, "Post-execution state check passed."

    expected = checks.get(tool_name)
    if expected is None:
        return False, f"No post-execution check is defined for {tool_name}."

    field, expected_value = expected
    if result_data.get(field) != expected_value:
        return False, (
            f"Post-execution check failed: {field} does not match "
            "the requested value."
        )

    if tool_name == "book_slot":
        if result_data.get("customer_id") != arguments.get("customer_id"):
            return False, (
                "Post-execution check failed: slot customer does not match."
            )

    return True, "Post-execution state check passed."
