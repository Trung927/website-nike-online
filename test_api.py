"""Simple regression checks using a separate ephemeral test database."""
import os,sys,time,tempfile,subprocess,requests
from pathlib import Path
PORT=8107
root=Path(__file__).resolve().parent
f=tempfile.NamedTemporaryFile(suffix='.sqlite3',delete=False);f.close();os.unlink(f.name)
env=dict(os.environ,NIKE_DB_PATH=f.name,NIKE_PORT=str(PORT));p=subprocess.Popen([sys.executable,str(root/'server.py')],env=env,cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
url=f'http://127.0.0.1:{PORT}'

def go(s,a,**fields):
 r=s.post(url+'/api/action',json=dict(action=a,**fields),timeout=5)
 try:d=r.json()
 except:raise AssertionError((a,r.status_code,r.text[:200]))
 if not r.ok:raise AssertionError((a,r.status_code,d))
 return d
try:
 for i in range(50):
  try:
   if requests.get(url+'/api/bootstrap',timeout=1).ok:break
  except:time.sleep(.15)
 admin=requests.Session();guest=requests.Session();cust=requests.Session()
 assert requests.get(url+'/admin.html',allow_redirects=False).status_code==302
 assert guest.get(url+'/api/admin').status_code==401
 go(cust,'register',name='Khách Test',email='test@example.com',phone='0988111222',password='Test@1234')
 d=go(cust,'login',email='test@example.com',password='Test@1234');assert d['user']['role']=='customer'
 assert cust.get(url+'/admin.html',allow_redirects=False).status_code==302
 assert cust.get(url+'/api/admin').status_code==403
 data=cust.get(url+'/api/bootstrap').json();v=data['products'][0]['variants'][0];begin=v['stock']
 go(cust,'cart_add',variant_id=v['id'],qty=1)
 assert len(cust.get(url+'/api/bootstrap').json()['cart'])==1
 go(cust,'address_save',receiver='Khách Test',phone='0988111222',address='123 Đường Nguyễn Trãi, Hà Nội',default=True)
 go(cust,'wishlist',product_id=data['products'][0]['id'])
 oid=go(cust,'order_place',name='Khách Test',phone='0988111222',address='123 Đường Nguyễn Trãi, Hà Nội',method='COD')['order_id']
 assert len(cust.get(url+'/api/my').json()['orders'])==1
 assert cust.get(url+'/api/bootstrap').json()['products'][0]['variants'][0]['stock']==begin-1
 go(admin,'login',email='admin@nike.demo',password='Admin@123')
 assert admin.get(url+'/admin.html',allow_redirects=False).status_code==200
 assert len(admin.get(url+'/api/admin').json()['orders'])==1
 go(admin,'order_status',id=oid,status='Đã xác nhận')
 go(admin,'assign_driver',id=oid,driver='Nguyễn Văn Ship')
 go(admin,'order_status',id=oid,status='Đang đóng gói')
 go(admin,'order_status',id=oid,status='Đang giao')
 go(admin,'order_status',id=oid,status='Đã giao')
 go(admin,'cod_settle',id=oid)
 go(cust,'return_request',id=oid,kind='Đổi size',reason='Giày chật hơn dự kiến')
 go(cust,'review',product_id=data['products'][0]['id'],rating=5,text='Rất êm chân và đẹp')
 go(cust,'chat_send',body='Mình cần tư vấn size giày 41')
 chatid=admin.get(url+'/api/admin').json()['chats'][0]['id']
 go(admin,'chat_reply',chat_id=chatid,body='Bạn có thể thử size EU 41 nhé.')
 go(admin,'po_create',supplier='Nhà cung cấp demo',variant_id=v['id'],qty=3,unit_cost=2000000)
 po=admin.get(url+'/api/admin').json()['purchase_orders'][0]['id']
 go(admin,'po_receive',id=po)
 assert cust.get(url+'/api/bootstrap').json()['products'][0]['variants'][0]['stock']==begin+2
 go(admin,'coupon_save',code='TEST20',type='percent',value=20,min_total=100000,active=True)
 go(admin,'content_save',type='faq',title='Câu hỏi test demo',body='Câu trả lời test',active=True)
 go(cust,'contact',subject='Test Ticket',body='Tôi muốn được hỗ trợ đổi hàng')
 ticket=admin.get(url+'/api/admin').json()['tickets'][0]['id']
 go(admin,'ticket_reply',id=ticket,reply='Chúng tôi đã tiếp nhận phản hồi.')
 assert admin.get(url+'/api/admin').status_code==200
 # Cancellation must restore stock; separate new order
 go(cust,'cart_add',variant_id=v['id'],qty=1)
 cid=go(cust,'order_place',name='Khách Test',phone='0988111222',address='123 Đường Nguyễn Trãi, Hà Nội',method='ONLINE')['order_id']
 go(cust,'order_cancel',id=cid)
 assert cust.get(url+'/api/bootstrap').json()['products'][0]['variants'][0]['stock']==begin+2
 print('PASS: auth, RBAC, cart, address, wishlist, order, delivery, COD, RMA, review, chat, PO, coupon, content, ticket, cancel/restock')
finally:
 p.terminate();p.wait(timeout=8)
 try:os.unlink(f.name)
 except:pass
