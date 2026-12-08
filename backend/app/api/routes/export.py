"""Read-only export for the Crestwell server (Lina / Quinn / Elias).

Auth: header ``X-Export-Key`` equal to ``EXPORT_API_KEY`` (environment). Not set = the export is closed (503).
Returns orders WITHOUT any customer data: no name, phone, address, city or call note. Never writes anything.
"""
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import DeliveryShipment, Order, Product, Store

router = APIRouter(prefix="/export", tags=["export"])


def export_key(x_export_key: str | None = Header(default=None)) -> None:
    want = settings.export_api_key or ""
    if not want:
        raise HTTPException(status_code=503, detail="Export is not enabled (EXPORT_API_KEY not set)")
    if not x_export_key or not secrets.compare_digest(x_export_key.encode(), want.encode()):
        raise HTTPException(status_code=401, detail="Invalid export key")


def _iso(v):
    return v.isoformat() if v is not None else None


def _num(v):
    return float(v) if v is not None else None


@router.get("/orders", dependencies=[Depends(export_key)])
def export_orders(
    since: datetime | None = Query(default=None, description="only orders created at or after this time (ISO)"),
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    q = db.query(Order)
    if since is not None:
        q = q.filter(Order.created_at >= since)
    total = q.count()
    limit = min(max(limit, 1), 200)
    offset = max(offset, 0)
    rows = q.order_by(Order.created_at.desc()).offset(offset).limit(limit).all()
    pids = {o.product_id for o in rows}
    sids = {o.store_id for o in rows}
    oids = [o.id for o in rows]
    products = {p.id: p for p in db.query(Product).filter(Product.id.in_(pids)).all()} if pids else {}
    stores = {s.id: s for s in db.query(Store).filter(Store.id.in_(sids)).all()} if sids else {}
    ships = {}
    if oids:
        for sh in db.query(DeliveryShipment).filter(DeliveryShipment.order_id.in_(oids)).order_by(DeliveryShipment.created_at.asc()).all():
            ships[sh.order_id] = sh  # the latest one wins
    items = []
    for o in rows:
        p, st, sh = products.get(o.product_id), stores.get(o.store_id), ships.get(o.id)
        items.append({
            "order_number": o.order_number,
            "created_at": _iso(o.created_at),
            "updated_at": _iso(o.updated_at),
            "store_name": st.name if st else None,
            "product_sku": p.sku if p else None,
            "product_name": p.name if p else None,
            "quantity": o.quantity,
            "total_price": _num(o.total_price),
            "currency": o.currency,
            "source": o.source,
            "call_status": o.call_status,
            "delivery_status": o.delivery_status,
            "confirmed_at": _iso(o.confirmed_at),
            "dispatched_at": _iso(o.dispatched_at),
            "delivered_at": _iso(o.delivered_at),
            "delivery_provider": sh.provider if sh else None,
            "delivery_tracking": sh.tracking_number if sh else None,
            "delivery_state": sh.external_status_name if sh else None,
        })
    return {"items": items, "total": total, "limit": limit, "offset": offset, "has_next": offset + len(rows) < total}


@router.get("/products", dependencies=[Depends(export_key)])
def export_products(db: Session = Depends(get_db)):
    return {"items": [{
        "sku": p.sku, "name": p.name, "selling_price": _num(p.selling_price), "unit_cost": _num(p.unit_cost),
        "packaging_cost": _num(p.packaging_cost), "commission_per_confirmation": _num(p.commission_per_confirmation),
        "status": p.status, "currency": p.currency,
    } for p in db.query(Product).order_by(Product.created_at.desc()).all()]}
