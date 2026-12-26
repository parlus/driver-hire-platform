"""Unit tests for backend.logic.documents."""

from datetime import date, datetime
import pytest

from backend.logic.documents import (
    DocumentInput,
    check_driver_documents,
    check_expiry_status,
    check_vehicle_documents,
    should_send_reminder,
)


def test_check_expiry_status_all_states() -> None:
    today = date(2026, 12, 26)
    assert check_expiry_status(None, as_of=today).status == "no_expiry"
    assert check_expiry_status(date(2027, 3, 1), as_of=today).status == "valid"
    assert check_expiry_status(date(2027, 1, 15), as_of=today).status == "expiring_soon"
    assert check_expiry_status(date(2026, 12, 31), as_of=today).status == "expiring_critical"
    assert check_expiry_status(date(2026, 12, 25), as_of=today).status == "expired"
    assert check_expiry_status(datetime(2026, 12, 25, 18, 0), as_of=today).days_remaining == -1


def test_should_send_reminder_respects_cooldown() -> None:
    today = date(2026, 12, 26)
    assert should_send_reminder(date(2027, 3, 1), as_of=today) is False
    assert should_send_reminder(date(2027, 1, 5), last_reminder_sent_at=None, as_of=today) is True
    assert should_send_reminder(date(2027, 1, 5), last_reminder_sent_at=date(2026, 12, 22), as_of=today) is False
    assert should_send_reminder(date(2027, 1, 5), last_reminder_sent_at=date(2026, 12, 19), as_of=today) is True


def test_check_driver_documents_batch() -> None:
    today = date(2026, 12, 26)
    docs = [
        DocumentInput("d1", "license", date(2027, 6, 1), "verified"),
        DocumentInput("d2", "police_clearance", date(2027, 1, 10), "verified"),
        DocumentInput("d3", "id_proof", date(2026, 12, 1), "verified"),
        DocumentInput("d4", "address_proof", None, "pending"),
    ]
    report = check_driver_documents(
        docs,
        required_doc_types=["license", "police_clearance"],
        as_of=today,
    )
    assert report.expired_doc_ids == ("d3",)
    assert report.expiring_doc_ids == ("d2",)
    assert report.unverified_doc_ids == ("d4",)
    assert report.all_required_valid is True

    strict = check_driver_documents(docs, required_doc_types=["license", "id_proof"], as_of=today)
    assert strict.all_required_valid is False


def test_check_vehicle_documents() -> None:
    today = date(2026, 12, 26)
    ins, puc = check_vehicle_documents(
        "veh-1",
        insurance_expiry=date(2027, 6, 1),
        pollution_expiry=date(2026, 12, 28),
        as_of=today,
    )
    assert ins.doc_type == "insurance"
    assert ins.status == "valid"
    assert puc.doc_type == "pollution"
    assert puc.status == "expiring_critical"


def test_expiry_validation_errors() -> None:
    with pytest.raises(ValueError, match="critical_days"):
        check_expiry_status(date(2027, 1, 1), warning_days=5, critical_days=10)
