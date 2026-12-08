"""Tests V4.1 changes against disposable SQLite on a separate local port.
Run: python test_v41.py (requires requests for tests only).
"""
import os,sys,time,tempfile,subprocess,requests,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PORT=8108
fd,path=tempfile.mkstemp(prefix='nike-v41-test-',suffix='.sqlite3');os.close(fd);os.unlink(path)
proc=subprocess.Popen([sys.executable,str(ROOT/'server.py')],cwd=ROOT,env={**os.environ,'NIKE_DB_PATH':path,'NIKE_PORT':str(PORT)},stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
BASE=f'http://127.0.0.1:{PORT}'
def call(sess,act,okay=True,**kwargs):
 r=sess.post(BASE+'/api/action',json={'action':act,**kwargs},timeout=10)
 d=r.json()
 if okay: assert r.status_code==200,(act,r.status_code,d)
 else: assert r.status_code>=400,(act,r.status_code,d)
 return d
def bootstrap(sess):
 r=sess.get(BASE+'/api/bootstrap',timeout=10)
 assert r.ok,r.text
 return r.json()
try:
 for _ in range(60):
  try:
   if requests.get(BASE+'/api/bootstrap',timeout=1).ok:break
  except requests.RequestException:time.sleep(.15)
 else:raise RuntimeError('Server did not start')
 admin=requests.Session();customer=requests.Session();guest=requests.Session()
 bad=['','123456789','091234567','09123456789','0012345678','0212345678','09abc45678','0987654321 ', '+84912345678']
 # Whitespace around an otherwise valid phone is allowed after trimming on server.
 for i,p in enumerate(bad):
  if p=='0987654321 ':continue
  d=call(guest,'register',False,name='Thử lỗi',email=f'invalid{i}@example.com',phone=p,password='Test@1234')
  assert 'điện thoại' in d['error'].lower(),d
 for good in ['0912345678','0388765432','0588765432','0788765432','0888765432']:
  assert len(good)==10
 call(customer,'register',name='Khách Hạng',email='rank@test.example',phone='0912345678',password='Test@1234')
 call(customer,'login',email='rank@test.example',password='Test@1234')
 call(admin,'login',email='admin@nike.demo',password='Admin@123')
 assert bootstrap(customer)['membership']['tier']=='Member'
 assert call(customer,'profile',False,name='Khách Hạng',phone='091234567')['error']
 assert call(customer,'address_save',False,receiver='Khách Hạng',phone='9912345678',address='123 Đường Đại Học, Hà Nội')['error']
 assert call(admin,'user_save',name='Test Staff',email='staff@demo.test',phone='0912345678',role='staff',password='Test@1234')['ok']
 assert call(admin,'customer_tier',False,id=3,tier='VIP')['error']
 assert call(admin,'user_delete',False,id=1)['error']
 pp=bootstrap(customer)['products'];p=pp[0];v=p['variants'][0]
 # Make stock sufficient for 2,2,3 shoes. 2 shoes > 5m, 4 shoes > 10m, 7 shoes > 20m.
 call(admin,'stock_adjust',variant_id=v['id'],stock=20,reason='Kiểm thử thành viên')
 orders=[]
 for count,expected in [(2,'Silver'),(2,'Gold'),(3,'VIP')]:
  call(customer,'cart_add',variant_id=v['id'],qty=count)
  d=call(customer,'order_place',name='Khách Hạng',phone='0912345678',address='123 Đường Đại Học, Hà Nội',method='COD')
  orderid=d['order_id'];orders.append(orderid)
  if len(orders)==1:assert bootstrap(customer)['membership']['tier']=='Member','Không tính đơn chưa giao'
  call(admin,'order_status',id=orderid,status='Đã xác nhận')
  call(admin,'assign_driver',id=orderid,driver='Shipper Test')
  call(admin,'order_status',id=orderid,status='Đang đóng gói')
  call(admin,'order_status',id=orderid,status='Đang giao')
  call(admin,'order_status',id=orderid,status='Đã giao')
  state=bootstrap(customer)
  assert state['membership']['tier']==expected,(expected,state['membership'])
  print('Level passed:',expected,state['membership']['spent'])
 # A full accepted return removes its delivered order from eligible spend.
 call(customer,'return_request',id=orders[-1],kind='Trả hàng',reason='Hàng không đúng mong đợi')
 r=admin.get(BASE+'/api/admin').json()['returns'][0]
 call(admin,'return_status',id=r['id'],status='Chấp nhận',note='Chấp nhận trả hàng demo')
 assert bootstrap(customer)['membership']['tier']=='Gold',bootstrap(customer)['membership']
 # Deletion retains orders but removes item from all visible catalogues.
 call(admin,'product_delete',id=p['id'])
 assert p['id'] not in {z['id'] for z in bootstrap(customer)['products']}
 assert p['id'] not in {z['id'] for z in bootstrap(admin)['products']}
 assert customer.get(BASE+'/api/my').json()['orders'][0]['items']
 assert call(customer,'cart_add',False,variant_id=v['id'],qty=1)['error']
 # Delete user, session invalidated, same email can be registered again.
 user=[u for u in admin.get(BASE+'/api/admin').json()['users'] if u['email']=='rank@test.example'][0]
 call(admin,'user_delete',id=user['id'])
 assert customer.get(BASE+'/api/my').status_code==401
 assert all(x['id']!=user['id'] for x in admin.get(BASE+'/api/admin').json()['users'])
 assert admin.get(BASE+'/api/admin').json()['orders']
 call(guest,'register',name='Khách đăng ký lại',email='rank@test.example',phone='0912345678',password='Test@1234')
 # Restored STAFF option in Admin while public registration remains CUSTOMER only.
 auth=(ROOT/'js/auth.js').read_text();shop=(ROOT/'js/shop.js').read_text();admin_js=(ROOT/'js/admin.js').read_text();home=(ROOT/'index.html').read_text()
 assert 'data-phone' in auth and 'isValidPhone' in auth
 assert 'showAllCollections' in shop and "case 'collections':showAllCollections()" in shop
 assert 'id="bo-suu-tap"' in home and '<section class="hero" id="bo-suu-tap"' not in home
 assert "['customer','staff','admin']" in admin_js
 assert 'userDelete' in admin_js and 'productDelete' in admin_js
 print('PASS V4.1: phone rules, three roles including STAFF, product/account deletion, membership + returns, UI wiring')
finally:
 proc.terminate()
 try:proc.wait(timeout=8)
 except:proc.kill()
 try:os.unlink(path)
 except FileNotFoundError:pass
