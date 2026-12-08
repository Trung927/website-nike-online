"""V4.3 regression tests: FDD extensions, admin/staff RBAC, live Flash Sale, moderation."""
import os,sys,time,tempfile,subprocess,requests
from datetime import date,timedelta
from pathlib import Path
root=Path(__file__).resolve().parent
fd,path=tempfile.mkstemp(prefix='nike_v43_',suffix='.sqlite3');os.close(fd);os.unlink(path)
port='8143';env={**os.environ,'NIKE_DB_PATH':path,'NIKE_PORT':port}
proc=subprocess.Popen([sys.executable,str(root/'server.py')],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
base='http://127.0.0.1:'+port
try:
 for n in range(100):
  try:
   if requests.get(base+'/api/bootstrap',timeout=1).ok:break
  except requests.RequestException:time.sleep(.08)
 else:raise AssertionError('Server failed to start')
 admin,staff,customer=requests.Session(),requests.Session(),requests.Session()
 def action(who,what,**kw):return who.post(base+'/api/action',json={'action':what,**kw},timeout=6)
 def ok(who,what,**kw):
  r=action(who,what,**kw)
  assert r.ok,(what,r.status_code,r.text)
  return r.json()
 ok(admin,'login',email='admin@nike.demo',password='Admin@123')
 ok(customer,'login',email='khach@nike.demo',password='Khach@123')
 ok(admin,'user_save',name='Staff V43',email='staff.v43@example.com',role='staff',password='Staff@1234',phone='0912345678')
 ok(staff,'login',email='staff.v43@example.com',password='Staff@1234')
 def forbidden(who,what,**kw):
  r=action(who,what,**kw)
  assert r.status_code==403,(what,r.status_code,r.text)
 # categories / suppliers are Admin-only
 ok(admin,'category_save',name='Trail',description='Giày địa hình',active=True)
 assert any(x['name']=='Trail' for x in admin.get(base+'/api/admin').json()['categories'])
 forbidden(staff,'category_save',name='Staff category')
 ok(admin,'supplier_save',name='Nhà phân phối thử nghiệm',phone='0988555444',email='ncc@example.com',address='Hà Nội')
 forbidden(staff,'supplier_save',name='Không được phép')
 products=customer.get(base+'/api/bootstrap').json()['products']
 p=next(x for x in products if x['id']=='AF1-W')
 v=next(x for x in p['variants'] if x['stock']>0)
 # flash sale today 20% applied by server to product and cart, inherited order snapshot.
 start=date.today().isoformat();end=(date.today()+timedelta(days=2)).isoformat()
 ok(admin,'flash_save',title='Chạy Flash Sale 20%',product_id=p['id'],percent=20,start_date=start,end_date=end,active=True)
 forbidden(staff,'flash_save',title='Hack sale',product_id=p['id'],percent=60,start_date=start,end_date=end,active=True)
 updated=customer.get(base+'/api/bootstrap').json()['products']
 p_new=next(x for x in updated if x['id']==p['id'])
 assert p_new['flash_percent']==20
 assert p_new['selling_price']==round(p['price']*.8)
 ok(customer,'cart_add',variant_id=v['id'],qty=1)
 cart=customer.get(base+'/api/bootstrap').json()['cart']
 assert len(cart)==1 and cart[0]['price']==p_new['selling_price']
 oid=ok(customer,'order_place',name='Khách Demo',phone='0911111111',address='123 Phố Huế, Hà Nội',method='COD')['order_id']
 order=customer.get(base+'/api/my').json()['orders'][0]
 assert order['id']==oid and order['items'][0]['price']==p_new['selling_price']
 # stock count updates actual stock plus immutable log
 old=next(x for x in customer.get(base+'/api/bootstrap').json()['products'] if x['id']==p['id'])['variants'][0]['stock']
 ok(staff,'stock_count',variant_id=v['id'],actual_qty=v['stock']+3,reason='Kiểm kê hàng cuối ngày')
 records=staff.get(base+'/api/admin').json()['inventory_counts']
 assert records[0]['delta']>=2 and records[0]['actual_qty']==v['stock']+3
 forbidden(customer,'stock_count',variant_id=v['id'],actual_qty=99,reason='Hack kho')
 # customer review must be delivered and is shown only once admin approves
 for state in ['Đã xác nhận','Đang đóng gói']:
  ok(staff,'order_status',id=oid,status=state)
 ok(staff,'assign_driver',id=oid,driver='Người giao demo')
 for state in ['Đang giao','Đã giao']:
  ok(staff,'order_status',id=oid,status=state)
 ok(customer,'review',product_id=p['id'],rating=5,text='Rất đẹp và êm chân')
 assert not any(x['product_id']==p['id'] for x in customer.get(base+'/api/reviews').json())
 rid=next(r['id'] for r in admin.get(base+'/api/admin').json()['reviews'] if r['product_id']==p['id'])
 forbidden(staff,'review_status',id=rid,status='Đã duyệt')
 ok(admin,'review_status',id=rid,status='Đã duyệt')
 assert any(x['product_id']==p['id'] for x in customer.get(base+'/api/reviews').json())
 ok(admin,'review_status',id=rid,status='Đã ẩn')
 assert not any(x['product_id']==p['id'] for x in customer.get(base+'/api/reviews').json())
 # staff can create PO from supplier directory
 ok(staff,'po_create',supplier='Nhà phân phối thử nghiệm',variant_id=v['id'],qty=2,unit_cost=1000000)
 assert staff.get(base+'/api/admin').json()['suppliers']
 assert staff.get(base+'/api/admin').json()['finance']==[]
 assert customer.get(base+'/api/admin').status_code==403
 print('PASS V4.3: categories, suppliers, flash-sale pricing, cart/order snapshot, stocktake, review moderation, RBAC, PO, customer isolation')
finally:
 proc.terminate();proc.wait(timeout=8)
 try:os.unlink(path)
 except:pass
