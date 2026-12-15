
"""
Aggregate/cross-customer analytics endpoints.

Supports customer balance reporting and inventory status queries.
Owner authentication is required for both endpoints.
"""

import sys
import base64 as b64
from pathlib import Path
from datetime import date
from decimal import Decimal

sys.path.append(str(Path(__file__).resolve().parents[3]))

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_owner
from app.database.connection import get_db
from app.models.database_models import (
    Customer,
    Booking,
    Payment,
    BookingItem,
)
from app.services.matching import resolve_item_id
from nlp.tts.tts_client import synthesize_audio_bytes


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


@router.get("/customers-with-balance")
def customers_with_balance(
    min_amount: float = Query(0.0, ge=0),
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    threshold = Decimal(str(min_amount))
    customer_balances = []

    customers = db.query(Customer).all()

    for customer in customers:
        outstanding = Decimal("0.00")

        for booking in customer.bookings:
            if (booking.status or "").strip().lower() in {
                "cancelled", "canceled"
            }:
                continue

            paid_amount = sum(
                (
                    Decimal(str(payment.amount))
                    for payment in booking.payments
                    if (
                        payment.payment_status or ""
                    ).strip().lower() == "paid"
                    and payment.amount is not None
                ),
                Decimal("0.00"),
            )

            booking_total = Decimal(
                str(booking.total_amount or 0)
            )

            remaining = max(
                Decimal("0.00"),
                booking_total - paid_amount,
            )

            outstanding += remaining

        if outstanding > threshold:
            customer_balances.append({
                "customer_id": customer.customer_id,
                "customer_name": customer.name,
                "outstanding_balance": float(outstanding),
            })

    customer_balances.sort(
        key=lambda x: x["outstanding_balance"],
        reverse=True,
    )

    total_outstanding = sum(
        (
            Decimal(str(c["outstanding_balance"]))
            for c in customer_balances
        ),
        Decimal("0.00"),
    )

    if customer_balances:
        details = "; ".join(
            f'{c["customer_name"]} owes '
            f'{c["outstanding_balance"]:.2f}'
            for c in customer_balances
        )

        spoken_text = (
            f"Customers with outstanding balances: {details}. "
            f"Total outstanding amount: {total_outstanding:.2f}."
        )
    else:
        spoken_text = (
            f"No customers have an outstanding balance "
            f"above {float(threshold):.2f}."
        )

    audio_base64 = None

    try:
        audio_bytes = synthesize_audio_bytes(spoken_text)
        audio_base64 = b64.b64encode(audio_bytes).decode("utf-8")
    except Exception as e:
        print(f"[analytics] TTS generation failed: {e}")

    return {
        "customers": customer_balances,
        "customer_count": len(customer_balances),
        "total_outstanding": float(total_outstanding),
        "min_amount": float(threshold),
        "spoken_text": spoken_text,
        "audio_base64": audio_base64,
    }


@router.get("/item-status")
def item_status(
    item_name: str = Query(
        ...,
        description="Spoken item name, e.g. 'chair'",
    ),
    event_date: date | None = Query(
        None,
        description="Event date in YYYY-MM-DD format. "
                    "If omitted, bookings across all dates are counted.",
    ),
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    """
    Returns total stock, booked quantity and available quantity.

    With event_date:
        Counts bookings for that event date only.

    Without event_date:
        Counts bookings across all dates. This is an aggregate,
        not a date-specific availability guarantee.
    """

    inv, score = resolve_item_id(db, item_name)

    if inv is None:
        return {
            "error": (
                f"Could not match '{item_name}' "
                "to any active inventory item."
            )
        }

    query = (
        db.query(BookingItem)
        .join(
            Booking,
            Booking.booking_id == BookingItem.booking_id,
        )
        .filter(
            BookingItem.item_id == inv.item_id,
            func.lower(
                func.coalesce(Booking.status, "")
            ).notin_(["cancelled", "canceled"]),
        )
    )

    if event_date is not None:
        query = query.filter(
            Booking.event_date == event_date
        )

    booking_rows = query.all()

    booked_quantity = sum(
        item.quantity for item in booking_rows
    )

    booking_count = len({
        item.booking_id for item in booking_rows
    })

    total_inventory = inv.available_quantity

    if inv.is_service:
        available_quantity = None
        availability_message = (
            f"{inv.item_name} is a service charged per "
            f"{inv.unit}. Physical stock is not tracked."
        )

    elif total_inventory is None:
        available_quantity = None
        availability_message = (
            f"{inv.item_name} has no confirmed total stock "
            "quantity. Availability cannot be calculated."
        )

    else:
        available_quantity = max(
            0,
            total_inventory - booked_quantity,
        )

        availability_message = (
            f"Total stock {total_inventory}, "
            f"{booked_quantity} booked, "
            f"{available_quantity} available."
        )

    if event_date is not None:
        scope_text = f"for {event_date.isoformat()}"
        availability_scope = "event_date"
    else:
        scope_text = "across all event dates"
        availability_scope = "all_dates"

    if inv.is_service:
        spoken_text = (
            f"{inv.item_name}: {availability_message} "
            f"{booked_quantity} units booked {scope_text}. "
            f"Rental price: {inv.rental_price} per {inv.unit}."
        )
    else:
        spoken_text = (
            f"{inv.item_name}: {availability_message} "
            f"Bookings counted {scope_text}."
        )

    audio_base64 = None

    try:
        audio_bytes = synthesize_audio_bytes(spoken_text)
        audio_base64 = b64.b64encode(audio_bytes).decode("utf-8")
    except Exception as e:
        print(f"[analytics] TTS generation failed: {e}")

    return {
        "item_name": inv.item_name,
        "inventory_code": inv.inventory_code,
        "total_inventory": total_inventory,
        "booked_quantity": booked_quantity,
        "available_quantity": available_quantity,
        "remaining_quantity": available_quantity,
        "booking_count": booking_count,
        "event_date": (
            event_date.isoformat()
            if event_date is not None
            else None
        ),
        "availability_scope": availability_scope,
        "is_service": inv.is_service,
        "unit": inv.unit,
        "rental_price": (
            float(inv.rental_price)
            if inv.rental_price is not None
            else None
        ),
        "match_confidence": score,
        "spoken_text": spoken_text,
        "audio_base64": audio_base64,
    }
