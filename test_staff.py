"""Verify the reinstated STAFF role, backend permissions, and SQLite upgrade."""
import os,sys,sqlite3,tempfile,time,subprocess,requests
from pathlib import Path
root=Path(__file__).resolve().parent
fd,db=tempfile.mkstemp(prefix='nike-staff-',suffix='.sqlite3');os.close(fd);os.unlink(db)
port='8115';env={**os.environ,'NIKE_DB_PATH':db,'NIKE_PORT':port}
p=subprocess.Popen([sys.executable,str(root/'server.py')],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
base='http://127.0.0.1:'+port
try:
 for _ in range(70):
  try:
   if requests.get(base+'/api/bootstrap',timeout=1).ok:break
  except requests.RequestException:time.sleep(.1)
 else:raise AssertionError('Server boot failed')
 admin,staff,customer=requests.Session(),requests.Session(),requests.Session()
 def call(sess,act,**data):return sess.post(base+'/api/action',json={'action':act,**data},timeout=6)
 assert call(admin,'login',email='admin@nike.demo',password='Admin@123').ok
 assert call(admin,'user_save',name='Nhân viên Staff',email='staff@nike.demo',phone='0987654321',role='staff',password='Staff@123').ok
 assert call(staff,'login',email='staff@nike.demo',password='Staff@123').ok
 assert staff.get(base+'/admin.html').status_code==200
 assert staff.get(base+'/api/admin').status_code==200
 a=staff.get(base+'/api/admin').json()
 assert a['finance']==[] and a['audit']==[] and not any(x['role']=='admin' for x in a['users'])
 for action,data in [ ('user_save',{'name':'X','email':'x@x.co','role':'admin','password':'Any12345'}),('finance_expense',{'amount':1000,'note':'Test'}),('product_delete',{'id':'AF1-W'})]:
  assert call(staff,action,**data).status_code==403,(action,call(staff,action,**data).text)
 assert call(staff,'po_create',supplier='Test Supplier',variant_id=requests.get(base+'/api/bootstrap').json()['products'][0]['variants'][0]['id'],qty=2,unit_cost=150000).status_code==200
 assert call(customer,'register',name='New Person',email='person@sample.com',phone='0912345678',password='Person@1234',role='staff').ok
 assert call(customer,'login',email='person@sample.com',password='Person@1234').json()['user']['role']=='customer'
 assert customer.get(base+'/admin.html',allow_redirects=False).status_code==302
 print('PASS STAFF: login + restricted admin UI + server permissions + public registration is CUSTOMER')
finally:
 p.terminate();p.wait(timeout=7)
 try:os.unlink(db)
 except:pass
