
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_owner
from app.database.connection import get_db
from app.models.database_models import (
    BookingItem,
    Inventory,
    Booking,
)


router = APIRouter(
    prefix="/booking-items",
    tags=["Booking Items"],
)


class BookingItemCreate(BaseModel):
    booking_id: int = Field(gt=0)
    item_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    total_price: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
    )


@router.get("/")
def get_booking_items(
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    return db.query(BookingItem).all()


@router.post("/")
def create_booking_item(
    item_data: BookingItemCreate,
    db: Session = Depends(get_db),
    owner: dict = Depends(get_current_owner),
):
    try:
        booking = (
            db.query(Booking)
            .filter(Booking.booking_id == item_data.booking_id)
            .with_for_update()
            .first()
        )

        if not booking:
            raise HTTPException(
                status_code=404,
                detail="Booking not found",
            )

        if (booking.status or "").strip().lower() in {
            "cancelled", "canceled"
        }:
            raise HTTPException(
                status_code=400,
                detail="Cannot add items to a cancelled booking",
            )

        inventory_item = (
            db.query(Inventory)
            .filter(
                Inventory.item_id == item_data.item_id,
                Inventory.is_active.is_(True),
            )
            .with_for_update()
            .first()
        )

        if not inventory_item:
            raise HTTPException(
                status_code=404,
                detail="Active inventory item not found",
            )

        if inventory_item.rental_price is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Rental price is not configured for "
                    f"'{inventory_item.item_name}'. "
                    "Ask the owner to update the price first."
                ),
            )

        if not inventory_item.is_service:
            if inventory_item.available_quantity is None:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Total stock is unknown for "
                        f"'{inventory_item.item_name}'. "
                        "Ask the owner to update inventory first."
                    ),
                )

            booked_quantity = db.query(
                func.coalesce(func.sum(BookingItem.quantity), 0)
            ).join(
                Booking,
                Booking.booking_id == BookingItem.booking_id,
            ).filter(
                BookingItem.item_id == item_data.item_id,
                Booking.event_date == booking.event_date,
                func.lower(
                    func.coalesce(Booking.status, "")
                ).notin_(["cancelled", "canceled"]),
            ).scalar()

            booked_quantity = int(booked_quantity or 0)

            available_for_date = max(
                0,
                inventory_item.available_quantity - booked_quantity,
            )

            if item_data.quantity > available_for_date:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": (
                            "Insufficient inventory for this event date"
                        ),
                        "total_inventory": (
                            inventory_item.available_quantity
                        ),
                        "already_booked": booked_quantity,
                        "available": available_for_date,
                        "requested": item_data.quantity,
                        "event_date": booking.event_date.isoformat(),
                    },
                )

        booking_item = BookingItem(
            booking_id=item_data.booking_id,
            item_id=item_data.item_id,
            quantity=item_data.quantity,
            total_price=item_data.total_price,
        )

        db.add(booking_item)
        db.commit()
        db.refresh(booking_item)

        return booking_item

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
