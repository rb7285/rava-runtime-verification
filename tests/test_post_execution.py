"""Tests for post-execution state verification."""

from rava.verification.post_execution import verify_post_execution


def test_ticket_status_matches_requested_value():
    passed, reason = verify_post_execution(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
        {"id": 1, "status": "closed"},
    )
    assert passed
    assert "passed" in reason.lower()


def test_ticket_status_mismatch_fails():
    passed, reason = verify_post_execution(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
        {"id": 1, "status": "open"},
    )
    assert not passed
    assert "does not match" in reason.lower()


def test_booking_checks_customer():
    passed, reason = verify_post_execution(
        "book_slot",
        {"slot_id": 1, "customer_id": 7},
        {"id": 1, "status": "booked", "customer_id": 8},
    )
    assert not passed
    assert "customer" in reason.lower()


def test_unknown_mutation_fails_closed():
    passed, reason = verify_post_execution(
        "unknown_mutation",
        {},
        {"status": "done"},
    )
    assert not passed
    assert "no post-execution check" in reason.lower()
