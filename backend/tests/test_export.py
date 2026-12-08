from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_export_is_closed_without_key_and_hides_customer_data(client, monkeypatch):
    store = client.get('/api/v1/stores').json()[0]
    product = client.post('/api/v1/products', json={'store_id': store['id'], 'name': 'Export Product', 'sku': 'EXPORT-SKU-1',
                                                    'selling_price': 199, 'currency': 'MAD', 'offers': []}).json()
    order = client.post('/api/v1/orders/manual', json={'store_id': store['id'], 'product_id': product['id'], 'customer_name': 'Secret Name',
                                                        'phone': '0612345678', 'city': 'Casablanca', 'call_status': 'NEW'}).json()
    assert client.patch(f"/api/v1/orders/{order['id']}", json={'call_status': 'CONFIRMED'}).status_code == 200

    with TestClient(app) as anon:  # no session cookie
        monkeypatch.setattr(settings, 'export_api_key', '')
        assert anon.get('/api/v1/export/orders').status_code == 503
        monkeypatch.setattr(settings, 'export_api_key', 'test-export-key')
        assert anon.get('/api/v1/export/orders').status_code == 401
        assert anon.get('/api/v1/export/orders', headers={'X-Export-Key': 'wrong'}).status_code == 401
        r = anon.get('/api/v1/export/orders', headers={'X-Export-Key': 'test-export-key'}, params={'limit': 500})
        assert r.status_code == 200
        body = r.json()
        assert body['limit'] == 200
        mine = [x for x in body['items'] if x['order_number'] == order['order_number']]
        assert mine and mine[0]['product_sku'] == 'EXPORT-SKU-1' and mine[0]['call_status'] == 'CONFIRMED' and mine[0]['confirmed_at']
        text = r.text
        for secret in ('Secret Name', '0612345678', '212612345678', 'Casablanca'):
            assert secret not in text
        assert all(k not in mine[0] for k in ('customer_name', 'customer_phone', 'address', 'city', 'call_note', 'customer_id'))
        p = anon.get('/api/v1/export/products', headers={'X-Export-Key': 'test-export-key'})
        assert p.status_code == 200 and any(x['sku'] == 'EXPORT-SKU-1' for x in p.json()['items'])
        # writes are not part of the export
        assert anon.post('/api/v1/export/orders', headers={'X-Export-Key': 'test-export-key'}).status_code == 405
