"""Agent board paging: an agent with more Follow-up orders than one page (200) must be able to reach every one of them.

Regression: the board returned only the first 200 orders (sorted by created_at), so leads just moved to Follow-up
past that point were invisible. Imported batches share created_at, so paging also needs a stable tie-breaker."""
from datetime import datetime, timezone
from decimal import Decimal

from app.core.db import SessionLocal
from app.models import AgentProduct, Customer, Order, Product, Store, User
from app.services.assignment import OPEN_CALL_STATUSES

TOTAL = 213
SAME_TIME = datetime(2026, 11, 27, 16, 21, tzinfo=timezone.utc)


def _setup():
    with SessionLocal() as db:
        store = db.query(Store).first()
        product = Product(store_id=store.id, name="Paging product", sku="PAGING-1", selling_price=Decimal("199"), currency="MAD")
        db.add(product); db.flush()
        agent = User(username="paging_agent", password_hash="x", display_name="Paging Agent", role="AGENT", is_active=True)
        db.add(agent); db.flush()
        db.add(AgentProduct(agent_id=agent.id, product_id=product.id))
        statuses = ["NO_ANSWER", "VOICEMAIL", "BUSY", "CALLBACK"]
        for i in range(TOTAL):
            phone = f"+2126900{i:05d}"
            c = Customer(name=f"Paging {i}", phone_raw=phone, phone_e164=phone)
            db.add(c); db.flush()
            db.add(Order(order_number=f"CC-PAGING-{i:04d}", store_id=store.id, product_id=product.id, customer_id=c.id,
                         assigned_agent_id=agent.id, quantity=1, unit_price=Decimal("199"), total_price=Decimal("199"),
                         call_status=statuses[i % 4], delivery_status="NOT_READY", created_at=SAME_TIME))
        db.commit()
        return agent.id


def test_follow_up_board_pages_reach_every_order_without_duplicates(client):
    from app.api.routes import orders as R
    agent_id = _setup()
    with SessionLocal() as db:
        agent = db.get(User, agent_id)
        first = R.agent_board(bucket="FOLLOW_UP", product_id=None, search=None, limit=200, offset=0, db=db, user=agent)
        second = R.agent_board(bucket="FOLLOW_UP", product_id=None, search=None, limit=200, offset=200, db=db, user=agent)
        ids_1 = [o["id"] for o in first["orders"]]
        ids_2 = [o["id"] for o in second["orders"]]
        assert first["counts"]["follow_up"] == TOTAL
        assert len(ids_1) == 200 and len(ids_2) == TOTAL - 200
        assert not set(ids_1) & set(ids_2)
        assert len(set(ids_1) | set(ids_2)) == TOTAL


def test_voicemail_counts_as_open_work_for_assignment():
    assert "VOICEMAIL" in OPEN_CALL_STATUSES
