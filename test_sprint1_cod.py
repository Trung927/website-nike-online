"""Sprint 1: regression test for checkout COD, stock and input validation.

Starts its own isolated server with a temporary SQLite database.
Does not modify your normal shop data.
Install: python -m pip install requests
Run: python test_sprint1_cod.py
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent

def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]

def action(session, base, operation, **kwargs):
    return session.post(base + '/api/action', json={'action': operation, **kwargs}, timeout=6)

def assert_ok(response, label):
    if not response.ok:
        raise AssertionError(f'{label} failed: {response.status_code}: {response.text[:300]}')
    return response.json()

def run():
    port = free_port()
    temp = tempfile.NamedTemporaryFile(suffix='.sqlite3', delete=False)
    db_path = temp.name
    temp.close()
    os.unlink(db_path)
    env = os.environ.copy()
    env.update({'NIKE_DB_PATH': db_path, 'NIKE_PORT': str(port), 'NIKE_HOST': '127.0.0.1'})
    server = subprocess.Popen([sys.executable, str(ROOT / 'server.py')], cwd=str(ROOT), env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f'http://127.0.0.1:{port}'
    try:
        for attempt in range(70):
            if server.poll() is not None:
                raise RuntimeError('Server exited; check server.py and Python dependencies')
            try:
                if requests.get(base + '/api/bootstrap', timeout=1).ok:
                    break
            except requests.RequestException:
                time.sleep(.15)
        else:
            raise RuntimeError('Server did not start')

        user = requests.Session()
        data = assert_ok(action(user, base, 'register', name='Khách Sprint 1',
                                email='sprint1@example.com', phone='0912345678',
                                password='Test@1234'), 'register')
        assert data['ok'] is True
        who = assert_ok(action(user, base, 'login', email='sprint1@example.com',
                               password='Test@1234'), 'login')
        assert who['user']['role'] == 'customer'

        boot = user.get(base + '/api/bootstrap', timeout=5).json()
        v = next(v for product in boot['products'] for v in product['variants'] if v['stock'] >= 2)
        stock_before = v['stock']
        vid = v['id']
        assert_ok(action(user, base, 'cart_add', variant_id=vid, qty=1), 'cart_add')

        bad = action(user, base, 'order_place', name='Khách Sprint 1',
                     phone='123', address='Số 100 Phố Huế, Hà Nội', method='COD')
        assert bad.status_code >= 400, 'Invalid phone unexpectedly accepted'
        assert any(x['variant_id'] == vid for x in user.get(base+'/api/bootstrap').json()['cart'])
        stock_after_bad = next(v['stock'] for p in user.get(base+'/api/bootstrap').json()['products']
                               for v in p['variants'] if v['id'] == vid)
        assert stock_after_bad == stock_before, 'Invalid checkout changed stock'
        print('PASS 1/3: Invalid phone rejected without modifying order/cart/stock')

        good = assert_ok(action(user, base, 'order_place', name='Khách Sprint 1',
                                phone='0912345678', address='Số 100 Phố Huế, Hà Nội',
                                method='COD'), 'order_place')
        assert good['order_id'].startswith('NK')
        now = user.get(base + '/api/bootstrap', timeout=5).json()
        updated_stock = next(v['stock'] for p in now['products'] for v in p['variants'] if v['id'] == vid)
        assert updated_stock == stock_before - 1, (stock_before, updated_stock)
        assert not now['cart'], 'Cart was not cleared after checkout'
        orders = user.get(base + '/api/my', timeout=5).json()['orders']
        assert any(o['id'] == good['order_id'] and o['method'] == 'COD' for o in orders)
        print('PASS 2/3: COD order created, cart cleared, stock reduced exactly once')

        too_many = action(user, base, 'cart_add', variant_id=vid, qty=stock_before)
        assert too_many.status_code >= 400, 'Stock-exceeding cart was not rejected'
        final = user.get(base+'/api/bootstrap', timeout=5).json()
        final_stock = next(v['stock'] for p in final['products'] for v in p['variants'] if v['id'] == vid)
        assert final_stock == updated_stock
        print('PASS 3/3: Cart quantity exceeding available stock rejected')
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
        for candidate in (db_path, db_path+'-shm', db_path+'-wal', db_path+'-journal'):
            try: os.remove(candidate)
            except FileNotFoundError: pass

if __name__ == '__main__':
    run()
