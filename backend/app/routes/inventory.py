
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.database_models import Inventory, BookingItem, Booking
from app.core.security import get_current_owner


router = APIRouter(
    prefix="/inventory",
    tags=["Inventory"],
)


class InventoryUpdateRequest(BaseModel):
    total_stock: Optional[int] = Field(default=None, ge=0)
    rental_price: Optional[Decimal] = Field(default=None, ge=0)


@router.get("/")
def get_inventory(
    owner: dict = Depends(get_current_owner),
    db: Session = Depends(get_db),
):
    """Return active inventory records to the authenticated owner."""
    return (
        db.query(Inventory)
        .filter(Inventory.is_active.is_(True))
        .order_by(Inventory.item_id)
        .all()
    )


@router.get("/availability")
def check_inventory_availability(
    event_date: date = Query(
        ...,
        description="Event date in YYYY-MM-DD format",
    ),
    item_id: int = Query(
        ...,
        gt=0,
        description="Inventory item ID",
    ),
    quantity: int = Query(
        ...,
        gt=0,
        description="Quantity requested",
    ),
    owner: dict = Depends(get_current_owner),
    db: Session = Depends(get_db),
):
    inventory_item = (
        db.query(Inventory)
        .filter(
            Inventory.item_id == item_id,
            Inventory.is_active.is_(True),
        )
        .first()
    )

    if not inventory_item:
        raise HTTPException(
            status_code=404,
            detail="Active inventory item not found",
        )

    if inventory_item.is_service:
        return {
            "item_id": inventory_item.item_id,
            "item_name": inventory_item.item_name,
            "event_date": event_date.isoformat(),
            "is_service": True,
            "unit": inventory_item.unit,
            "rental_price": (
                float(inventory_item.rental_price)
                if inventory_item.rental_price is not None
                else None
            ),
            "requested_quantity": quantity,
            "is_available": inventory_item.rental_price is not None,
            "message": (
                "Service item: no physical stock check required."
            ),
        }

    if inventory_item.available_quantity is None:
        return {
            "item_id": inventory_item.item_id,
            "item_name": inventory_item.item_name,
            "event_date": event_date.isoformat(),
            "is_service": False,
            "total_inventory": None,
            "already_booked": None,
            "available_quantity": None,
            "requested_quantity": quantity,
            "is_available": False,
            "message": "Total stock is not configured.",
        }

    existing_items = (
        db.query(BookingItem)
        .join(
            Booking,
            Booking.booking_id == BookingItem.booking_id,
        )
        .filter(
            BookingItem.item_id == item_id,
            Booking.event_date == event_date,
            Booking.status.notin_(["cancelled", "canceled"]),
        )
        .all()
    )

    booked_quantity = sum(
        item.quantity for item in existing_items
    )

    available_quantity = max(
        0,
        inventory_item.available_quantity - booked_quantity,
    )

    return {
        "item_id": inventory_item.item_id,
        "item_name": inventory_item.item_name,
        "event_date": event_date.isoformat(),
        "is_service": False,
        "total_inventory": inventory_item.available_quantity,
        "already_booked": booked_quantity,
        "available_quantity": available_quantity,
        "requested_quantity": quantity,
        "is_available": quantity <= available_quantity,
    }


@router.put("/{item_id}")
def update_inventory(
    item_id: int,
    update: InventoryUpdateRequest,
    owner: dict = Depends(get_current_owner),
    db: Session = Depends(get_db),
):
    if update.total_stock is None and update.rental_price is None:
        raise HTTPException(
            status_code=400,
            detail="Provide total_stock, rental_price, or both.",
        )

    inventory_item = (
        db.query(Inventory)
        .filter(
            Inventory.item_id == item_id,
            Inventory.is_active.is_(True),
        )
        .first()
    )

    if not inventory_item:
        raise HTTPException(
            status_code=404,
            detail="Active inventory item not found.",
        )

    if update.total_stock is not None:
        if inventory_item.is_service:
            raise HTTPException(
                status_code=400,
                detail="Service items do not have physical stock.",
            )

        inventory_item.available_quantity = update.total_stock

    if update.rental_price is not None:
        inventory_item.rental_price = update.rental_price

    try:
        db.commit()
        db.refresh(inventory_item)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Inventory update failed.",
        )

    return {
        "message": "Inventory updated successfully.",
        "updated_by": owner["username"],
        "item_id": inventory_item.item_id,
        "item_name": inventory_item.item_name,
        "total_stock": inventory_item.available_quantity,
        "rental_price": (
            float(inventory_item.rental_price)
            if inventory_item.rental_price is not None
            else None
        ),
        "unit": inventory_item.unit,
        "is_service": inventory_item.is_service,
    }
