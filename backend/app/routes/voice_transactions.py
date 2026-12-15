
"""
Voice transaction intake endpoint.

Processes confirmed voice transactions and automatically allocates
customer payments across outstanding bookings using oldest-due-first FIFO.
"""

import sys
from pathlib import Path
from datetime import datetime
from decimal import Decimal

sys.path.append(str(Path(__file__).resolve().parents[3]))

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.core.security import get_current_owner
from app.models.database_models import (
    Booking,
    BookingItem,
    Inventory,
    Payment,
    Return,
    UtteranceLog,
)
from app.services.matching import find_or_create_customer, resolve_item_id
from shared.schemas.nlu_schema import NLUResult


router = APIRouter(
    prefix="/voice-transactions",
    tags=["Voice Transactions"],
)


CANCELLED_STATUSES = ["cancelled", "canceled"]


def get_booked_quantity(db, item_id, event_date):
    result = (
        db.query(func.coalesce(func.sum(BookingItem.quantity), 0))
        .join(Booking, Booking.booking_id == BookingItem.booking_id)
        .filter(
            BookingItem.item_id == item_id,
            Booking.event_date == event_date,
            func.lower(
                func.coalesce(Booking.status, "")
            ).notin_(CANCELLED_STATUSES),
        )
        .scalar()
    )

    return int(result or 0)


def get_returned_quantity(db, booking_id, item_id):
    result = (
        db.query(
            func.coalesce(func.sum(Return.quantity_returned), 0)
        )
        .filter(
            Return.booking_id == booking_id,
            Return.item_id == item_id,
        )
        .scalar()
    )

    return int(result or 0)


@router.post("/")
def process_voice_transaction(
    nlu_result: NLUResult,
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    entry_date = datetime.fromisoformat(
        nlu_result.entry_timestamp
    ).date()

    booking_txns = [
        t for t in nlu_result.transactions if t.intent == "BOOKING"
    ]
    payment_txns = [
        t for t in nlu_result.transactions if t.intent == "PAYMENT"
    ]
    return_txns = [
        t for t in nlu_result.transactions if t.intent == "RETURN"
    ]
    query_txns = [
        t for t in nlu_result.transactions if t.intent == "QUERY"
    ]
    complete_txns = [
        t for t in nlu_result.transactions if t.intent == "COMPLETE"
    ]
    cancel_txns = [
        t for t in nlu_result.transactions if t.intent == "CANCEL"
    ]
    inventory_update_txns = [
        t for t in nlu_result.transactions
        if t.intent == "INVENTORY_UPDATE"
    ]

    results = {
        "bookings": [],
        "payments": [],
        "returns": [],
        "queries": [],
        "completions": [],
        "cancellations": [],
        "inventory_updates": [],
        "errors": [],
    }

    new_booking_ids_by_customer = {}

    # Reject unresolved transactions before any database processing.
    unresolved_txns = [
        txn for txn in nlu_result.transactions
        if txn.needs_clarification
        and txn.needs_clarification.strip()
    ]

    for txn in unresolved_txns:
        results["errors"].append(
            f"{txn.intent} transaction requires clarification "
            f"('{txn.needs_clarification}'). Transaction skipped."
        )

    unresolved_ids = {id(txn) for txn in unresolved_txns}

    booking_txns = [
        txn for txn in booking_txns if id(txn) not in unresolved_ids
    ]
    payment_txns = [
        txn for txn in payment_txns if id(txn) not in unresolved_ids
    ]
    return_txns = [
        txn for txn in return_txns if id(txn) not in unresolved_ids
    ]
    query_txns = [
        txn for txn in query_txns if id(txn) not in unresolved_ids
    ]
    complete_txns = [
        txn for txn in complete_txns if id(txn) not in unresolved_ids
    ]
    cancel_txns = [
        txn for txn in cancel_txns if id(txn) not in unresolved_ids
    ]
    inventory_update_txns = [
        txn for txn in inventory_update_txns
        if id(txn) not in unresolved_ids
    ]

    try:
        # ---------------- BOOKINGS ----------------

        customer_groups = {}

        for txn in booking_txns:
            if not txn.customer_name:
                results["errors"].append(
                    f"Booking item '{txn.item}' has no customer_name."
                )
                continue

            customer_groups.setdefault(
                txn.customer_name, []
            ).append(txn)

        for customer_name, group_txns in customer_groups.items():
            customer = find_or_create_customer(db, customer_name)

            event_dates = {
                txn.date for txn in group_txns if txn.date
            }

            if len(event_dates) > 1:
                results["errors"].append(
                    f"Booking for '{customer_name}' contains multiple "
                    "event dates. Booking NOT created."
                )
                continue

            event_date_str = next(iter(event_dates), None)

            try:
                event_date = (
                    datetime.strptime(
                        event_date_str, "%Y-%m-%d"
                    ).date()
                    if event_date_str
                    else entry_date
                )
            except ValueError:
                results["errors"].append(
                    f"Invalid event date for '{customer_name}'. "
                    "Booking NOT created."
                )
                continue

            resolved_items = []
            validation_errors = []

            for txn in group_txns:
                if not txn.item:
                    validation_errors.append(
                        "A booking item name is missing."
                    )
                    continue

                if txn.quantity is None or txn.quantity <= 0:
                    validation_errors.append(
                        f"Quantity missing or invalid for '{txn.item}'."
                    )
                    continue

                inv, score = resolve_item_id(db, txn.item)

                if inv is None:
                    validation_errors.append(
                        f"Could not match item '{txn.item}'."
                    )
                    continue

                if inv.rental_price is None:
                    validation_errors.append(
                        f"Rental price is unknown for "
                        f"'{inv.item_name}'."
                    )
                    continue

                if not inv.is_service and inv.available_quantity is None:
                    validation_errors.append(
                        f"Total physical stock is unknown for "
                        f"'{inv.item_name}'."
                    )
                    continue

                resolved_items.append((txn, inv, score))

            if validation_errors:
                results["errors"].extend(
                    [
                        f"{message} Booking for '{customer_name}' NOT created."
                        for message in validation_errors
                    ]
                )
                continue

            # Aggregate repeated item lines before checking stock.
            requested_by_item = {}

            for txn, inv, score in resolved_items:
                requested_by_item[inv.item_id] = (
                    requested_by_item.get(inv.item_id, 0)
                    + txn.quantity
                )

            stock_errors = []

            for item_id, requested_quantity in requested_by_item.items():
                inv = next(
                    item for _, item, _ in resolved_items
                    if item.item_id == item_id
                )

                if inv.is_service:
                    continue

                booked_quantity = get_booked_quantity(
                    db, item_id, event_date
                )

                available_quantity = max(
                    0,
                    inv.available_quantity - booked_quantity,
                )

                if requested_quantity > available_quantity:
                    stock_errors.append(
                        f"'{inv.item_name}': requested "
                        f"{requested_quantity}, available "
                        f"{available_quantity} for {event_date}."
                    )

            if stock_errors:
                results["errors"].extend(
                    [
                        f"{message} Booking for '{customer_name}' NOT created."
                        for message in stock_errors
                    ]
                )
                continue

            total_amount = sum(
                (
                    Decimal(str(inv.rental_price)) * txn.quantity
                    for txn, inv, _ in resolved_items
                ),
                Decimal("0"),
            )

            booking = Booking(
                customer_id=customer.customer_id,
                booking_date=entry_date,
                event_date=event_date,
                total_amount=total_amount,
                status="confirmed",
            )

            db.add(booking)
            db.flush()

            new_booking_ids_by_customer[
                customer_name
            ] = booking.booking_id

            for txn, inv, score in resolved_items:
                item_total = (
                    Decimal(str(inv.rental_price)) * txn.quantity
                )

                db.add(
                    BookingItem(
                        booking_id=booking.booking_id,
                        item_id=inv.item_id,
                        quantity=txn.quantity,
                        total_price=item_total,
                    )
                )

                if score < 1.0:
                    results["errors"].append(
                        f"NOTE: '{txn.item}' matched "
                        f"'{inv.item_name}' with confidence "
                        f"{score:.2f}. Verify the item."
                    )

            results["bookings"].append({
                "booking_id": booking.booking_id,
                "customer": customer.name,
                "event_date": str(event_date),
                "total_amount": float(total_amount),
                "items": [
                    {
                        "item": inv.item_name,
                        "quantity": txn.quantity,
                    }
                    for txn, inv, _ in resolved_items
                ],
            })

        # ---------------- PAYMENTS: FIFO ALLOCATION ----------------

        for txn in payment_txns:
            if txn.amount is None:
                results["errors"].append(
                    "Payment transaction has no amount - skipped."
                )
                continue

            if not txn.customer_name:
                results["errors"].append(
                    "Payment has no customer_name - cannot proceed."
                )
                continue

            payment_amount = Decimal(str(txn.amount))

            if payment_amount <= 0:
                results["errors"].append(
                    "Payment amount must be greater than zero."
                )
                continue

            customer = find_or_create_customer(
                db, txn.customer_name
            )

            customer_bookings = (
                db.query(Booking)
                .filter(
                    Booking.customer_id == customer.customer_id,
                    func.lower(
                        func.coalesce(Booking.status, "")
                    ).notin_(CANCELLED_STATUSES),
                )
                .order_by(
                    Booking.booking_date.asc(),
                    Booking.booking_id.asc(),
                )
                .all()
            )

            # Calculate every outstanding booking balance first.
            # No Payment rows are created during this validation pass.
            booking_dues = []
            total_outstanding = Decimal("0")

            for booking in customer_bookings:
                existing_payments = (
                    db.query(Payment)
                    .filter(
                        Payment.booking_id == booking.booking_id,
                        Payment.payment_status == "paid",
                    )
                    .all()
                )

                paid_amount = sum(
                    (
                        Decimal(str(p.amount))
                        for p in existing_payments
                        if p.amount is not None
                    ),
                    Decimal("0"),
                )

                booking_total = Decimal(
                    str(booking.total_amount or 0)
                )

                booking_due = max(
                    Decimal("0"),
                    booking_total - paid_amount,
                )

                if booking_due > 0:
                    booking_dues.append((booking, booking_due))
                    total_outstanding += booking_due

            if total_outstanding <= 0:
                results["errors"].append(
                    f"No outstanding balance found for "
                    f"'{txn.customer_name}'. Payment NOT recorded."
                )
                continue

            # Reject the entire transaction if it exceeds the total due.
            if payment_amount > total_outstanding:
                excess = payment_amount - total_outstanding
                results["errors"].append(
                    f"Payment of Rs.{payment_amount:.2f} exceeds "
                    f"'{customer.name}' outstanding balance of "
                    f"Rs.{total_outstanding:.2f} by Rs.{excess:.2f}. "
                    "Entire payment NOT recorded."
                )
                continue

            # Valid payment: allocate FIFO across outstanding bookings.
            remaining_payment = payment_amount

            for booking, booking_due in booking_dues:
                if remaining_payment <= 0:
                    break

                allocation = min(
                    remaining_payment,
                    booking_due,
                )

                payment = Payment(
                    booking_id=booking.booking_id,
                    amount=allocation,
                    payment_date=entry_date,
                    payment_method="voice",
                    payment_status="paid",
                )

                db.add(payment)
                db.flush()

                remaining_payment -= allocation

                results["payments"].append({
                    "booking_id": booking.booking_id,
                    "customer": customer.name,
                    "amount": float(allocation),
                    "remaining_due": float(
                        booking_due - allocation
                    ),
                    "payment_type_from_voice": txn.payment_type,
                })

        # ---------------- RETURNS ----------------

        for txn in return_txns:
            if not txn.customer_name:
                results["errors"].append(
                    "Return has no customer_name."
                )
                continue

            if not txn.item:
                results["errors"].append(
                    "Return has no item name."
                )
                continue

            if txn.quantity is None or txn.quantity <= 0:
                results["errors"].append(
                    f"Return quantity missing or invalid for "
                    f"'{txn.item}'."
                )
                continue

            customer = find_or_create_customer(
                db, txn.customer_name
            )

            inv, score = resolve_item_id(db, txn.item)

            if inv is None:
                results["errors"].append(
                    f"Could not match returned item '{txn.item}'."
                )
                continue

            if inv.is_service:
                results["errors"].append(
                    f"'{inv.item_name}' is a service item and "
                    "cannot be physically returned."
                )
                continue

            candidates = (
                db.query(BookingItem)
                .join(
                    Booking,
                    Booking.booking_id == BookingItem.booking_id,
                )
                .filter(
                    Booking.customer_id == customer.customer_id,
                    BookingItem.item_id == inv.item_id,
                    func.lower(
                        func.coalesce(Booking.status, "")
                    ).notin_(CANCELLED_STATUSES),
                )
                .order_by(BookingItem.booking_id.desc())
                .all()
            )

            matching_booking_item = None
            previous_returns = 0

            for candidate in candidates:
                returned_so_far = get_returned_quantity(
                    db,
                    candidate.booking_id,
                    inv.item_id,
                )

                remaining_quantity = (
                    candidate.quantity - returned_so_far
                )

                if remaining_quantity >= txn.quantity:
                    matching_booking_item = candidate
                    previous_returns = returned_so_far
                    break

            if matching_booking_item is None:
                results["errors"].append(
                    f"No booking with sufficient unreturned quantity "
                    f"found for '{txn.customer_name}' returning "
                    f"'{inv.item_name}'."
                )
                continue

            cumulative_returned = (
                previous_returns + txn.quantity
            )

            shortfall = (
                matching_booking_item.quantity - cumulative_returned
            )

            db.add(
                Return(
                    booking_id=matching_booking_item.booking_id,
                    item_id=inv.item_id,
                    quantity_returned=txn.quantity,
                    shortfall_flag="YES" if shortfall > 0 else "NO",
                    return_date=entry_date,
                    notes=f"Via voice: {nlu_result.raw_transcript}",
                )
            )

            results["returns"].append({
                "booking_id": matching_booking_item.booking_id,
                "item": inv.item_name,
                "quantity_returned": txn.quantity,
                "previously_returned": previous_returns,
                "total_returned": cumulative_returned,
                "shortfall": shortfall,
            })

        # ---------------- QUERIES ----------------

        for txn in query_txns:
            results["queries"].append({
                "customer": txn.customer_name,
                "note": (
                    "QUERY intent received but requires "
                    "a separate read-only lookup."
                ),
            })

        # ---------------- COMPLETE / CANCEL ----------------

        def apply_status_change(
            txn,
            new_status,
            results_key,
            verb,
        ):
            if not txn.customer_name:
                results["errors"].append(
                    f"{verb} request has no customer_name."
                )
                return

            customer = find_or_create_customer(
                db, txn.customer_name
            )

            open_bookings = (
                db.query(Booking)
                .filter(
                    Booking.customer_id == customer.customer_id,
                    Booking.status == "confirmed",
                )
                .order_by(Booking.booking_id.desc())
                .all()
            )

            if not open_bookings:
                results["errors"].append(
                    f"No open booking found for "
                    f"'{txn.customer_name}'."
                )
                return

            if len(open_bookings) > 1:
                results["errors"].append(
                    f"'{txn.customer_name}' has "
                    f"{len(open_bookings)} open bookings. "
                    f"Booking IDs: "
                    f"{[b.booking_id for b in open_bookings]}. "
                    "Nothing changed."
                )
                return

            target_booking = open_bookings[0]
            target_booking.status = new_status

            results[results_key].append({
                "booking_id": target_booking.booking_id,
                "customer": customer.name,
            })

        for txn in complete_txns:
            apply_status_change(
                txn, "completed", "completions", "Complete"
            )

        for txn in cancel_txns:
            apply_status_change(
                txn, "cancelled", "cancellations", "Cancel"
            )

        # ---------------- INVENTORY UPDATES ----------------

        for txn in inventory_update_txns:
            if not txn.item or not txn.item.strip():
                results["errors"].append(
                    "Inventory update has no item name. Update skipped."
                )
                continue

            if txn.total_stock is None and txn.rental_price is None:
                results["errors"].append(
                    f"No stock or rental price supplied for "
                    f"'{txn.item}'. Update skipped."
                )
                continue

            inv, score = resolve_item_id(db, txn.item)

            if inv is None:
                results["errors"].append(
                    f"Could not confidently match inventory item "
                    f"'{txn.item}'. Update skipped."
                )
                continue

            if (
                txn.rental_price is not None
                and Decimal(str(txn.rental_price)) < 0
            ):
                results["errors"].append(
                    f"Rental price cannot be negative for "
                    f"'{inv.item_name}'. Update skipped."
                )
                continue

            if txn.total_stock is not None:
                if inv.is_service:
                    results["errors"].append(
                        f"'{inv.item_name}' is a service item. "
                        "Physical stock cannot be updated."
                    )
                    continue

                if txn.total_stock < 0:
                    results["errors"].append(
                        f"Total stock cannot be negative for "
                        f"'{inv.item_name}'. Update skipped."
                    )
                    continue

                # Count all non-cancelled booking quantities that
                # have not yet been recorded as returned.
                booked_items = (
                    db.query(BookingItem, Booking.event_date)
                    .join(
                        Booking,
                        Booking.booking_id == BookingItem.booking_id,
                    )
                    .filter(
                        BookingItem.item_id == inv.item_id,
                        Booking.status.notin_(CANCELLED_STATUSES),
                    )
                    .all()
                )

                outstanding_by_date = {}

                for booked_item, event_date in booked_items:
                    returned_quantity = get_returned_quantity(
                        db,
                        booked_item.booking_id,
                        inv.item_id,
                    )
                    remaining_quantity = max(
                        0,
                        booked_item.quantity - returned_quantity,
                    )
                    outstanding_by_date[event_date] = (
                        outstanding_by_date.get(event_date, 0)
                        + remaining_quantity
                    )

                max_outstanding = max(
                    outstanding_by_date.values(),
                    default=0,
                )

                if txn.total_stock < max_outstanding:
                    results["errors"].append(
                        f"Cannot set '{inv.item_name}' stock to "
                        f"{txn.total_stock}. There are "
                        f"{max_outstanding} units are required "
                        "on the busiest event date across "
                        "non-cancelled bookings. "
                        "Update skipped."
                    )
                    continue

            previous_stock = inv.available_quantity
            previous_price = inv.rental_price

            if txn.total_stock is not None:
                inv.available_quantity = txn.total_stock

            if txn.rental_price is not None:
                inv.rental_price = Decimal(str(txn.rental_price))

            results["inventory_updates"].append({
                "item_id": inv.item_id,
                "item": inv.item_name,
                "previous_total_stock": previous_stock,
                "total_stock": inv.available_quantity,
                "previous_rental_price": (
                    float(previous_price)
                    if previous_price is not None else None
                ),
                "rental_price": (
                    float(inv.rental_price)
                    if inv.rental_price is not None else None
                ),
                "updated_stock": txn.total_stock is not None,
                "updated_price": txn.rental_price is not None,
            })

            if score < 1.0:
                results["errors"].append(
                    f"NOTE: '{txn.item}' matched "
                    f"'{inv.item_name}' with confidence "
                    f"{score:.2f}. Verify the item."
                )

        # ---------------- UTTERANCE LOG ----------------

        any_booking_id = next(
            iter(new_booking_ids_by_customer.values()),
            nlu_result.booking_id,
        )

        db.add(
            UtteranceLog(
                booking_id=any_booking_id,
                raw_text_kn=nlu_result.raw_transcript,
                nlu_json=nlu_result.model_dump_json(),
                confidence=None,
                created_at=entry_date,
            )
        )

        db.commit()

        try:
            from app.services.minio_client import archive_gold

            archive_gold({
                "raw_transcript": nlu_result.raw_transcript,
                "entry_timestamp": nlu_result.entry_timestamp,
                "results": results,
            })

        except Exception as archive_err:
            print(
                "[voice-transactions] MinIO Gold archiving "
                f"failed (non-fatal): {archive_err}"
            )

    except Exception as e:
        db.rollback()

        return {
            "status": "error",
            "message": str(e),
            "partial_results": results,
        }

    return {
        "status": "success",
        "results": results,
    }
