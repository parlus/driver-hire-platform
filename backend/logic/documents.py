"""Document expiry check and reminder scheduling logic.

ER Diagram v2 references (read-only contract):
- DRIVER_DOCUMENT (Phase 2): doc_id, driver_id, doc_type, expiry_date, verify_status
- DOCUMENT_REMINDER (Phase 7): reminder_id, doc_id, sent_at, channel
- VERIFICATION_CHECK (Phase 9): check_id, driver_id, doc_id, result, expires_at
- VEHICLE (Phase 1): vehicle_id, insurance_expiry, pollution_expiry
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Optional


@dataclass(frozen=True)
class DocumentInput:
    """Fields mirrored from DRIVER_DOCUMENT (Phase 2)."""

    doc_id: str
    doc_type: str
    expiry_date: Optional[date]
    verify_status: str = "verified"  # e.g. pending | verified | rejected


@dataclass(frozen=True)
class ExpiryCheckResult:
    """Expiry evaluation result for a single document or certificate."""

    doc_id: Optional[str]
    doc_type: str
    expiry_date: Optional[date]
    status: str  # no_expiry | valid | expiring_soon | expiring_critical | expired
    days_remaining: Optional[int]
    needs_reminder: bool


@dataclass(frozen=True)
class DocumentExpiryReport:
    """Batch expiry report for a driver's uploaded documents."""

    checked_on: date
    results: tuple[ExpiryCheckResult, ...]
    expired_doc_ids: tuple[str, ...]
    expiring_doc_ids: tuple[str, ...]
    unverified_doc_ids: tuple[str, ...]
    all_required_valid: bool


def _to_date(value: Optional[date | datetime]) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    return value


def check_expiry_status(
    expiry_date: Optional[date | datetime],
    *,
    as_of: Optional[date | datetime] = None,
    warning_days: int = 30,
    critical_days: int = 7,
    doc_id: Optional[str] = None,
    doc_type: str = "document",
) -> ExpiryCheckResult:
    """Check whether a document is valid, expiring soon, critical, or expired."""
    if warning_days < 0 or critical_days < 0:
        raise ValueError("warning_days and critical_days cannot be negative.")
    if critical_days > warning_days:
        raise ValueError("critical_days cannot be greater than warning_days.")

    today = _to_date(as_of) or date.today()
    exp = _to_date(expiry_date)

    if exp is None:
        return ExpiryCheckResult(
            doc_id=doc_id,
            doc_type=doc_type,
            expiry_date=None,
            status="no_expiry",
            days_remaining=None,
            needs_reminder=False,
        )

    days_remaining = (exp - today).days
    if days_remaining < 0:
        status = "expired"
        needs_reminder = True
    elif days_remaining <= critical_days:
        status = "expiring_critical"
        needs_reminder = True
    elif days_remaining <= warning_days:
        status = "expiring_soon"
        needs_reminder = True
    else:
        status = "valid"
        needs_reminder = False

    return ExpiryCheckResult(
        doc_id=doc_id,
        doc_type=doc_type,
        expiry_date=exp,
        status=status,
        days_remaining=days_remaining,
        needs_reminder=needs_reminder,
    )


def should_send_reminder(
    expiry_date: Optional[date | datetime],
    *,
    last_reminder_sent_at: Optional[date | datetime] = None,
    as_of: Optional[date | datetime] = None,
    warning_days: int = 30,
    critical_days: int = 7,
    reminder_cooldown_days: int = 7,
) -> bool:
    """Return True when a DOCUMENT_REMINDER should be sent without spamming."""
    if reminder_cooldown_days < 0:
        raise ValueError("reminder_cooldown_days cannot be negative.")

    today = _to_date(as_of) or date.today()
    check = check_expiry_status(
        expiry_date,
        as_of=today,
        warning_days=warning_days,
        critical_days=critical_days,
    )
    if not check.needs_reminder:
        return False

    last_sent = _to_date(last_reminder_sent_at)
    if last_sent is None:
        return True
    return (today - last_sent).days >= reminder_cooldown_days


def check_driver_documents(
    documents: Iterable[DocumentInput],
    *,
    required_doc_types: Iterable[str] = (),
    as_of: Optional[date | datetime] = None,
    warning_days: int = 30,
    critical_days: int = 7,
    verified_statuses: frozenset[str] = frozenset({"verified", "approved"}),
) -> DocumentExpiryReport:
    """Evaluate all DRIVER_DOCUMENT rows for a driver and check required coverage."""
    today = _to_date(as_of) or date.today()
    results: list[ExpiryCheckResult] = []
    expired_ids: list[str] = []
    expiring_ids: list[str] = []
    unverified_ids: list[str] = []
    valid_verified_types: set[str] = set()

    for doc in documents:
        res = check_expiry_status(
            doc.expiry_date,
            as_of=today,
            warning_days=warning_days,
            critical_days=critical_days,
            doc_id=doc.doc_id,
            doc_type=doc.doc_type,
        )
        results.append(res)

        if res.status == "expired":
            expired_ids.append(doc.doc_id)
        elif res.status in ("expiring_soon", "expiring_critical"):
            expiring_ids.append(doc.doc_id)

        is_verified = doc.verify_status.strip().lower() in verified_statuses
        if not is_verified:
            unverified_ids.append(doc.doc_id)
        elif res.status != "expired":
            valid_verified_types.add(doc.doc_type.strip().lower())

    required_set = {item.strip().lower() for item in required_doc_types}
    all_required_valid = (
        required_set.issubset(valid_verified_types)
        if required_set
        else (not expired_ids and not unverified_ids)
    )

    return DocumentExpiryReport(
        checked_on=today,
        results=tuple(results),
        expired_doc_ids=tuple(expired_ids),
        expiring_doc_ids=tuple(expiring_ids),
        unverified_doc_ids=tuple(unverified_ids),
        all_required_valid=all_required_valid,
    )


def check_vehicle_documents(
    vehicle_id: str,
    *,
    insurance_expiry: Optional[date | datetime],
    pollution_expiry: Optional[date | datetime],
    as_of: Optional[date | datetime] = None,
    warning_days: int = 30,
    critical_days: int = 7,
) -> tuple[ExpiryCheckResult, ExpiryCheckResult]:
    """Check VEHICLE.insurance_expiry and VEHICLE.pollution_expiry (Phase 1)."""
    today = _to_date(as_of) or date.today()
    insurance = check_expiry_status(
        insurance_expiry,
        as_of=today,
        warning_days=warning_days,
        critical_days=critical_days,
        doc_id=vehicle_id,
        doc_type="insurance",
    )
    pollution = check_expiry_status(
        pollution_expiry,
        as_of=today,
        warning_days=warning_days,
        critical_days=critical_days,
        doc_id=vehicle_id,
        doc_type="pollution",
    )
    return insurance, pollution
