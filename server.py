#!/usr/bin/env python3
"""Nike Online OOAD learning demo. Standard-library HTTP + SQLite server.
Not for public Internet deployment or real money payments.
"""
import os, sys, json, re, time, hashlib, hmac, secrets, sqlite3, mimetypes, traceback, threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse
from business_rules import price_after_flash

ROOT=Path(__file__).resolve().parent
DBPATH=Path(os.environ.get('NIKE_DB_PATH',str(ROOT/'nike_demo.sqlite3')))
LOCK=threading.RLock()
# Quy tắc thành viên của bản demo: tổng giá trị các đơn đã giao hợp lệ.
# Đơn trả hàng được chấp nhận không tính vào doanh số xếp hạng.
MEMBERSHIP_LEVELS=(('Member',0),('Silver',5_000_000),('Gold',10_000_000),('VIP',20_000_000))
PHONE_RULE=re.compile(r'^0[35789][0-9]{8}$')

def valid_phone(phone):
 return bool(PHONE_RULE.fullmatch(str(phone or '').strip()))

def check_phone(phone):
 if not valid_phone(phone):
  fail('Số điện thoại phải đủ 10 chữ số, bắt đầu bằng 03, 05, 07, 08 hoặc 09. Vui lòng nhập lại.')
 return str(phone).strip()
HOST=os.environ.get('NIKE_HOST','127.0.0.1')
PORT=int(os.environ.get('NIKE_PORT','8000'))
NOW=lambda:datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
fmt=lambda x:dict(x) if x else None
j=lambda x:json.dumps(x,ensure_ascii=False,default=str)
def digest(p,salt=None):
    salt=salt or secrets.token_hex(16)
    key=hashlib.pbkdf2_hmac('sha256',str(p).encode(),bytes.fromhex(salt),210000).hex()
    return salt+'$'+key

def validpw(got,stored):
    try:
        salt,key=stored.split('$',1)
        return hmac.compare_digest(digest(got,salt).split('$')[1],key)
    except Exception:return False

def db():
    c=sqlite3.connect(DBPATH,timeout=20)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def allrows(c,sql,args=()):return [dict(x) for x in c.execute(sql,args).fetchall()]
def one(c,sql,args=()):return fmt(c.execute(sql,args).fetchone())
def queryjson(c,sql,args=()):return allrows(c,sql,args)
def fail(message,code=400):raise APIError(message,code)
class APIError(Exception):
    def __init__(self,message,code=400):self.message=message;self.code=code

def init_db():
 with LOCK,db() as c:
    c.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,phone TEXT DEFAULT '',passhash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('customer','staff','admin')),locked INTEGER DEFAULT 0,deleted INTEGER NOT NULL DEFAULT 0,tier TEXT DEFAULT 'Member',points INTEGER DEFAULT 0,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),expires TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS addresses(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER REFERENCES users(id),receiver TEXT,phone TEXT,address TEXT,is_default INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY,sku TEXT UNIQUE,name TEXT NOT NULL,line TEXT,gender TEXT,price INTEGER NOT NULL,old_price INTEGER,image TEXT,description TEXT,hidden INTEGER DEFAULT 0,deleted INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS variants(id INTEGER PRIMARY KEY AUTOINCREMENT,product_id TEXT REFERENCES products(id),color TEXT,size INTEGER,stock INTEGER CHECK(stock>=0) DEFAULT 0,UNIQUE(product_id,color,size));
    CREATE TABLE IF NOT EXISTS carts(user_id INTEGER REFERENCES users(id),variant_id INTEGER REFERENCES variants(id),qty INTEGER NOT NULL CHECK(qty>0),PRIMARY KEY(user_id,variant_id));
    CREATE TABLE IF NOT EXISTS wishlist(user_id INTEGER REFERENCES users(id),product_id TEXT REFERENCES products(id),PRIMARY KEY(user_id,product_id));
    CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),name TEXT,phone TEXT,address TEXT,method TEXT,payment_status TEXT,status TEXT,subtotal INTEGER,shipping INTEGER,discount INTEGER,total INTEGER,coupon TEXT,driver TEXT DEFAULT '',created TEXT,updated TEXT);
    CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT REFERENCES orders(id),variant_id INTEGER,product_id TEXT,name TEXT,color TEXT,size INTEGER,price INTEGER,qty INTEGER);
    CREATE TABLE IF NOT EXISTS order_history(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT REFERENCES orders(id),status TEXT,note TEXT,actor TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS payment_attempts(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT REFERENCES orders(id),method TEXT,amount INTEGER,status TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS returns(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT REFERENCES orders(id),user_id INTEGER REFERENCES users(id),kind TEXT,reason TEXT,status TEXT,admin_note TEXT DEFAULT '',created TEXT);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER REFERENCES users(id),product_id TEXT REFERENCES products(id),rating INTEGER,text TEXT,created TEXT,UNIQUE(user_id,product_id));
    CREATE TABLE IF NOT EXISTS coupons(code TEXT PRIMARY KEY,type TEXT,value INTEGER,min_total INTEGER,active INTEGER DEFAULT 1,expiry TEXT DEFAULT '',uses INTEGER DEFAULT 0,max_uses INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER REFERENCES users(id),status TEXT DEFAULT 'Mở',created TEXT);
    CREATE TABLE IF NOT EXISTS chat_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER REFERENCES chats(id),sender TEXT,body TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER REFERENCES users(id),subject TEXT,body TEXT,status TEXT DEFAULT 'Mới',reply TEXT DEFAULT '',created TEXT);
    CREATE TABLE IF NOT EXISTS content(id INTEGER PRIMARY KEY AUTOINCREMENT,type TEXT,title TEXT,body TEXT,active INTEGER DEFAULT 1,created TEXT);
    CREATE TABLE IF NOT EXISTS newsletter(id INTEGER PRIMARY KEY AUTOINCREMENT,email TEXT UNIQUE,created TEXT);
    CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY AUTOINCREMENT,supplier TEXT,variant_id INTEGER REFERENCES variants(id),qty INTEGER,unit_cost INTEGER,status TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS stock_log(id INTEGER PRIMARY KEY AUTOINCREMENT,variant_id INTEGER REFERENCES variants(id),delta INTEGER,reason TEXT,actor TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS finance(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT,kind TEXT,amount INTEGER,note TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT,action TEXT,detail TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,description TEXT DEFAULT '',active INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,phone TEXT DEFAULT '',email TEXT DEFAULT '',address TEXT DEFAULT '',active INTEGER DEFAULT 1,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS inventory_counts(id INTEGER PRIMARY KEY AUTOINCREMENT,variant_id INTEGER REFERENCES variants(id),before_qty INTEGER,actual_qty INTEGER,delta INTEGER,reason TEXT,actor TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS flash_sales(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,product_id TEXT REFERENCES products(id),percent INTEGER NOT NULL CHECK(percent BETWEEN 1 AND 90),start_date TEXT NOT NULL,end_date TEXT NOT NULL,active INTEGER DEFAULT 1,created TEXT NOT NULL);

    CREATE INDEX IF NOT EXISTS idx_orders_uid ON orders(user_id);CREATE INDEX IF NOT EXISTS idx_orderhistory_order ON order_history(order_id);
    ''')
    ucols=[r['name'] for r in c.execute('PRAGMA table_info(users)')]
    pcols=[r['name'] for r in c.execute('PRAGMA table_info(products)')]
    if 'points' not in ucols:c.execute('ALTER TABLE users ADD COLUMN points INTEGER DEFAULT 0')
    if 'deleted' not in ucols:c.execute('ALTER TABLE users ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0')
    if 'deleted' not in pcols:c.execute('ALTER TABLE products ADD COLUMN deleted INTEGER NOT NULL DEFAULT 0')
    rcols=[r['name'] for r in c.execute('PRAGMA table_info(reviews)')]
    if 'status' not in rcols:c.execute("ALTER TABLE reviews ADD COLUMN status TEXT NOT NULL DEFAULT 'Đã duyệt'")
    # Đồng bộ danh mục xuất phát từ các dòng giày trong sản phẩm hiện có.
    for item in c.execute("SELECT DISTINCT line FROM products WHERE TRIM(COALESCE(line,''))<>''").fetchall():
     c.execute('INSERT OR IGNORE INTO categories(name) VALUES(?)',(item['line'],))
    # Khôi phục vai trò STAFF trên cơ sở dữ liệu cũ (V4.1 có CHECK 2 vai trò).
    # Không chuyển STAFF thành CUSTOMER hay thay đổi quyền của các tài khoản cũ.
    schema=one(c,"SELECT sql FROM sqlite_master WHERE type='table' AND name='users'")['sql']
    if "'staff'" not in schema:
     # SQLite không hỗ trợ sửa CHECK trực tiếp; sao chép bảng rồi đổi tên.
     c.commit()
     c.execute('PRAGMA foreign_keys=OFF')
     try:
      c.execute("CREATE TABLE users_staff_migrated(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,phone TEXT DEFAULT '',passhash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('customer','staff','admin')),locked INTEGER DEFAULT 0,deleted INTEGER NOT NULL DEFAULT 0,tier TEXT DEFAULT 'Member',points INTEGER DEFAULT 0,created TEXT NOT NULL)")
      c.execute('INSERT INTO users_staff_migrated(id,name,email,phone,passhash,role,locked,deleted,tier,points,created) SELECT id,name,email,phone,passhash,role,locked,deleted,tier,points,created FROM users')
      c.execute('DROP TABLE users')
      c.execute('ALTER TABLE users_staff_migrated RENAME TO users')
      c.commit()
     finally:
      c.execute('PRAGMA foreign_keys=ON')
     errors=c.execute('PRAGMA foreign_key_check').fetchall()
     if errors:raise RuntimeError('Migration STAFF gây lỗi khóa ngoại: '+str(errors[:2]))
    if not one(c,'SELECT id FROM suppliers LIMIT 1'):
     c.execute('INSERT INTO suppliers(name,phone,email,created) VALUES(?,?,?,?)',('Nike Distributor Demo','0900000123','distributor@example.com',NOW()))
    if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]:
     for row in c.execute("SELECT id FROM users WHERE role='customer' AND deleted=0").fetchall():recalculate_membership(c,row['id'])
     return
    t=NOW()
    c.executemany('INSERT INTO users(name,email,phone,passhash,role,tier,created) VALUES(?,?,?,?,?,?,?)',[
      ('Quản trị viên','admin@nike.demo','0900000000',digest('Admin@123'),'admin','Admin',t),
      ('Khách hàng Demo','khach@nike.demo','0911111111',digest('Khach@123'),'customer','Member',t)])
    seeds=[
      ('AF1-W','CW2288-111','Nike Air Force 1 ’07','Air Force 1','Nam / Nữ',2929000,3299000,'air-force-white.webp','Thiết kế kinh điển với đệm Air.','Trắng','Kem'),
      ('AF1-B','CW2288-001','Nike Air Force 1 Triple Black','Air Force 1','Nam / Nữ',2929000,None,'air-force-black.webp','Thiết kế đen tối giản phong cách cổ điển.','Đen','Xám'),
      ('JORDAN-LOW','CZ0790-161','Air Jordan 1 Low Red','Jordan','Nam / Nữ',3690000,4290000,'jordan-low-red.webp','Phối màu đỏ trắng phong cách bóng rổ.','Đỏ / Trắng','Đen / Đỏ'),
      ('DUNK-PANDA','DD1391-100','Nike Dunk Low Retro Panda','Dunk','Nam / Nữ',3190000,None,'dunk-low-panda.webp','Phối màu trắng đen trẻ trung.','Đen / Trắng','Trắng / Xám'),
      ('AIRMAX270','AH8050-005','Nike Air Max 270','Air Max','Nam / Nữ',3490000,3890000,'air-max-270.webp','Đệm khí Air Max và thân giày thoáng khí.','Đen','Than chì'),
      ('AIRMAX95','DM0011-100','Nike Air Max 95','Air Max','Nam / Nữ',4190000,None,'air-max-95.webp','Thiết kế nhiều lớp độc đáo, êm ái.','Trắng / Xám','Xám khói'),
      ('PEGASUS41','FD2722-102','Nike Pegasus 41','Pegasus','Nam / Nữ',3290000,3690000,'pegasus-41.webp','Giày chạy bộ năng động, phản hồi tốt.','Trắng','Bạc'),
      ('VOMERO17','FB1309-401','Nike Vomero 17','Running','Nam / Nữ',3890000,4290000,'vomero-17.webp','Giày chạy bộ với bộ đệm êm chân.','Xanh navy','Xanh dương')]
    for k,(pid,sku,name,line,gender,price,old,image,desc,a,b) in enumerate(seeds):
      c.execute('INSERT INTO products(id,sku,name,line,gender,price,old_price,image,description,hidden,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(pid,sku,name,line,gender,price,old,'assets/products/'+image,desc,0,t))
      for ci,color in enumerate([a,b]):
        for size in (38,39,40,41,42,43,44):
          stock=max(0,2+(k+ci+size*3)%6-(2 if ci else 0))
          c.execute('INSERT INTO variants(product_id,color,size,stock) VALUES(?,?,?,?)',(pid,color,size,stock))
    c.executemany('INSERT INTO coupons(code,type,value,min_total,expiry) VALUES(?,?,?,?,?)', [('NIKE10','percent',10,1000000,''),('WELCOME5','percent',5,1000000,''),('FREESHIP','shipping',30000,500000,'')])
    c.executemany('INSERT INTO content(type,title,body,active,created) VALUES(?,?,?,?,?)',[
       ('faq','Làm thế nào để chọn đúng size?','Bạn có thể tham khảo bảng quy đổi size hoặc nhắn tư vấn. Mẫu thử sử dụng size EU 38–44.',1,t),
       ('faq','Đổi trả được thực hiện thế nào?','Vào Đơn của tôi, chọn đơn Đã giao và gửi yêu cầu Đổi size hoặc Trả hàng. Nhân viên xử lý trên trang quản trị.',1,t),
       ('policy','Chính sách đổi trả','Đây là chính sách mô phỏng cho đề tài học tập: yêu cầu đổi trả chỉ tạo được khi đơn đã giao và chờ Admin duyệt.',1,t),
       ('policy','Chính sách vận chuyển','Phí giao hàng mặc định 30.000đ, miễn phí từ 3.000.000đ (trước giảm giá) trong bản demo.',1,t),
       ('news','Bộ sưu tập Nike nổi bật','Khám phá các dòng Air Force 1, Jordan, Air Max, Pegasus và Dunk tại Nike Online Demo.',1,t)])
    for item in c.execute("SELECT DISTINCT line FROM products WHERE TRIM(COALESCE(line,''))<>''").fetchall():
     c.execute('INSERT OR IGNORE INTO categories(name) VALUES(?)',(item['line'],))
    c.execute('INSERT OR IGNORE INTO suppliers(name,phone,email,created) VALUES(?,?,?,?)',('Nike Distributor Demo','0900000123','distributor@example.com',NOW()))
    c.commit()

def audit(c,actor,action,detail=''):
 c.execute('INSERT INTO audit(actor,action,detail,created) VALUES(?,?,?,?)',(str(actor),action,str(detail)[:1200],NOW()))

def public_product(c):
 products=allrows(c,'SELECT * FROM products WHERE deleted=0 ORDER BY created DESC')
 for p in products:
  p['variants']=allrows(c,'SELECT id,color,size,stock FROM variants WHERE product_id=? ORDER BY color,size',(p['id'],))
 return products

def current_user(c,headers):
 cookie=SimpleCookie()
 try:cookie.load(headers.get('Cookie',''))
 except Exception:return None
 raw=cookie.get('nike_session')
 if not raw:return None
 hashv=hashlib.sha256(raw.value.encode()).hexdigest()
 return one(c,"SELECT u.id,u.name,u.email,u.phone,u.role,u.tier,u.points,u.locked,u.created FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.expires>? AND u.locked=0 AND u.deleted=0",(hashv,NOW()))

def required(u,admin=False):
 if not u:fail('Vui lòng đăng nhập trước.',401)
 if admin and u['role'] not in ('admin','staff'):fail('Chỉ tài khoản Admin/Staff được vào phân hệ tác nghiệp.',403)
 return u

def customer(u):
 required(u)
 if u['role']!='customer':fail('Vui lòng dùng tài khoản khách hàng.',403)
 return u

def current_flash(c):
 today=NOW()[:10]
 rows=allrows(c,"SELECT * FROM flash_sales WHERE active=1 AND start_date<=? AND end_date>=? ORDER BY percent DESC",(today,today))
 active={}
 for row in rows:
  active.setdefault(row['product_id'],row['percent'])
 return active

def effective_price(price,percent):
    return price_after_flash(price, percent)

def products_with(c,only_visible=False):
 pp=public_product(c)
 active=current_flash(c)
 for p in pp:
  p['flash_percent']=active.get(p['id'],0)
  p['selling_price']=effective_price(p['price'],p['flash_percent'])

 if only_visible:return [x for x in pp if not x['hidden']]
 return pp

def cart_get(c,u):
 rows=allrows(c,'''SELECT c.variant_id,c.qty,v.stock,v.color,v.size,p.id product_id,p.name,p.price,p.image,p.sku,p.hidden,p.deleted FROM carts c JOIN variants v ON c.variant_id=v.id JOIN products p ON p.id=v.product_id WHERE c.user_id=?''',(u['id'],))
 flash=current_flash(c)
 for x in rows:
  x['price']=effective_price(x['price'],flash.get(x['product_id'],0))
 return rows

def cart_sum(c,items,code=None):
 subtotal=sum(int(x['price'])*int(x['qty']) for x in items)
 shipping=0 if subtotal==0 or subtotal>=3000000 else 30000
 discount=0;cp=None
 if code:
  cp=one(c,'SELECT * FROM coupons WHERE code=? AND active=1',(str(code).strip().upper(),))
  if not cp:fail('Mã giảm giá không tồn tại hoặc đã tắt.')
  if cp['expiry'] and cp['expiry']<NOW()[:10]:fail('Mã đã hết hạn.')
  if cp['max_uses'] and cp['uses']>=cp['max_uses']:fail('Mã đã hết lượt sử dụng.')
  if subtotal<cp['min_total']:fail('Chưa đạt giá trị tối thiểu của mã.')
  if cp['type']=='percent':discount=round(subtotal*min(cp['value'],100)/100)
  elif cp['type']=='fixed':discount=min(subtotal,cp['value'])
  elif cp['type']=='shipping':shipping=0
 return dict(subtotal=subtotal,shipping=shipping,discount=discount,total=max(0,subtotal+shipping-discount),coupon=cp['code'] if cp else None)

def order_get(c,orderid):
 o=one(c,'SELECT * FROM orders WHERE id=?',(orderid,))
 if o:
  o['items']=allrows(c,'SELECT * FROM order_items WHERE order_id=?',(orderid,))
  o['history']=allrows(c,'SELECT * FROM order_history WHERE order_id=? ORDER BY id',(orderid,))
 return o

def orders_get(c,user_id=None):
 sql='SELECT o.*,u.email customer_email FROM orders o JOIN users u ON u.id=o.user_id'
 args=()
 if user_id is not None:sql+=' WHERE o.user_id=?';args=(user_id,)
 sql+=' ORDER BY o.created DESC'
 arr=allrows(c,sql,args)
 for o in arr:
  o['items']=allrows(c,'SELECT * FROM order_items WHERE order_id=?',(o['id'],))
  o['history']=allrows(c,'SELECT * FROM order_history WHERE order_id=? ORDER BY id',(o['id'],))
 return arr

TRANSITIONS={'Chờ xác nhận':['Đã xác nhận','Đã hủy'],'Đã xác nhận':['Đang đóng gói','Đã hủy'],'Đang đóng gói':['Đang giao','Đã hủy'],'Đang giao':['Đã giao','Giao thất bại'],'Giao thất bại':['Đang giao','Đã hủy'],'Đã giao':[],'Đã hủy':[]}

def membership_details(c,uid):
 # Chỉ tính các đơn giao thành công; một đơn trả hàng được duyệt sẽ bị loại khỏi doanh số tích lũy.
 spent=one(c,"""SELECT COALESCE(SUM(o.total),0) AS amount FROM orders o
  WHERE o.user_id=? AND o.status='Đã giao'
  AND NOT EXISTS (SELECT 1 FROM returns r WHERE r.order_id=o.id AND r.kind='Trả hàng' AND r.status='Chấp nhận')""",(uid,))['amount']
 tier='Member'
 for label,threshold in MEMBERSHIP_LEVELS:
  if spent>=threshold:tier=label
 nxt=next(((label,threshold) for label,threshold in MEMBERSHIP_LEVELS if threshold>spent),None)
 return {'tier':tier,'spent':spent,'points':spent//100_000,'next_tier':nxt[0] if nxt else None,'next_threshold':nxt[1] if nxt else None,'remaining':max(0,nxt[1]-spent) if nxt else 0}

def recalculate_membership(c,uid):
 m=membership_details(c,uid)
 c.execute("UPDATE users SET tier=?,points=? WHERE id=? AND role='customer' AND deleted=0",(m['tier'],m['points'],uid))
 return m

def order_update(c,o,status,actor):
 if status not in TRANSITIONS.get(o['status'],[]):fail('Chuyển trạng thái đơn hàng không hợp lệ.')
 if status=='Đang giao' and not o['driver']:fail('Cần phân công tài xế trước khi giao.')
 if status=='Đã hủy':
  for x in allrows(c,'SELECT * FROM order_items WHERE order_id=?',(o['id'],)):
   if x['variant_id']:
    c.execute('UPDATE variants SET stock=stock+? WHERE id=?',(x['qty'],x['variant_id']))
    c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(x['variant_id'],x['qty'],'Hoàn kho do hủy đơn',actor,NOW()))
 c.execute('UPDATE orders SET status=?,updated=? WHERE id=?',(status,NOW(),o['id']))
 if status=='Đã giao':recalculate_membership(c,o['user_id'])
 c.execute('INSERT INTO order_history(order_id,status,note,actor,created) VALUES(?,?,?,?,?)',(o['id'],status,'Cập nhật trạng thái',actor,NOW()))

def parse_int(value,name,minimum=None):
 try: n=int(value)
 except:fail(name+' phải là số nguyên.')
 if minimum is not None and n<minimum:fail(name+f' phải ≥ {minimum}.')
 return n

def validate_stock_adjustment(new_stock, reason):
 # Dữ liệu JSON có thể là chuỗi số hoặc số nguyên; không chấp nhận bool, float hoặc số âm.
 if isinstance(new_stock,bool) or not (
     isinstance(new_stock,int) or
     isinstance(new_stock,str) and re.fullmatch(r'[0-9]+',new_stock.strip())
 ):
  fail('Tồn mới phải là số nguyên không âm.')
 new_qty=int(new_stock)
 if new_qty<0:fail('Tồn mới phải là số nguyên không âm.')
 if not isinstance(reason,str) or not (5<=len(reason.strip())<=200):
  fail('Lý do điều chỉnh tồn kho phải có từ 5 đến 200 ký tự.')
 return new_qty,reason.strip()

def string(v,n=300):return str(v or '').strip()[:n]

def bootstrap(c,u):
 return {'user':u,'membership':membership_details(c,u['id']) if u and u['role']=='customer' else None,'products':products_with(c,not bool(u and u['role'] in ('admin','staff'))),'coupons':allrows(c,'SELECT code,type,value,min_total,active,expiry,max_uses,uses FROM coupons'),'flash_sales':allrows(c,'SELECT * FROM flash_sales ORDER BY id DESC'),'categories':allrows(c,'SELECT * FROM categories ORDER BY name'),'content':allrows(c,'SELECT * FROM content WHERE active=1 ORDER BY id DESC'), 'cart':cart_get(c,u) if u and u['role']=='customer' else [],'wishlist':[r['product_id'] for r in allrows(c,'SELECT product_id FROM wishlist WHERE user_id=?',(u['id'],))] if u else [],'addresses':allrows(c,'SELECT * FROM addresses WHERE user_id=? ORDER BY is_default DESC,id DESC',(u['id'],)) if u else []}

def data_action(c,u,data):
 action=data.get('action','')
 if action=='register':
  name=string(data.get('name'),100);email=string(data.get('email'),180).lower();phone=check_phone(data.get('phone'));pw=str(data.get('password',''))
  if len(name)<2 or not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$',email) or len(pw)<8:fail('Tên từ 2 ký tự, email hợp lệ và mật khẩu ít nhất 8 ký tự.')
  if one(c,'SELECT id FROM users WHERE email=?',(email,)):fail('Email đã tồn tại.')
  c.execute('INSERT INTO users(name,email,phone,passhash,role,created) VALUES(?,?,?,?,?,?)',(name,email,phone,digest(pw),'customer',NOW()))
  return {'ok':True,'notice':'Đăng ký thành công. Hãy đăng nhập.'}
 if action=='login':
  email=string(data.get('email')).lower();pw=str(data.get('password',''))
  row=one(c,'SELECT * FROM users WHERE email=?',(email,))
  if not row or row['locked'] or row['deleted'] or not validpw(pw,row['passhash']):fail('Email/mật khẩu không đúng hoặc tài khoản bị khóa.',401)
  token=secrets.token_urlsafe(36)
  c.execute('INSERT INTO sessions(hash,user_id,expires) VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),row['id'],(datetime.now(timezone.utc)+timedelta(days=5)).strftime('%Y-%m-%dT%H:%M:%SZ')))
  audit(c,row['id'],'login',email)
  return {'ok':True,'user':{'id':row['id'],'name':row['name'],'email':email,'role':row['role']},'_cookie':token}
 if action=='logout':
  if u:
   raw=SimpleCookie();raw.load(data.get('_cookies',''))
   if 'nike_session' in raw:c.execute('DELETE FROM sessions WHERE hash=?',(hashlib.sha256(raw['nike_session'].value.encode()).hexdigest(),))
  return {'ok':True,'_clear_cookie':True}
 if action=='forgot':
  email=string(data.get('email')).lower()
  # Local-only demo reset token is returned deliberately; no email provider is configured.
  row=one(c,'SELECT id FROM users WHERE email=? AND deleted=0',(email,))
  if row:
   code=secrets.token_urlsafe(12)
   c.execute("CREATE TABLE IF NOT EXISTS reset_codes(user_id INTEGER PRIMARY KEY, hash TEXT, expiry TEXT)")
   c.execute('INSERT OR REPLACE INTO reset_codes VALUES(?,?,?)',(row['id'],hashlib.sha256(code.encode()).hexdigest(),(datetime.now(timezone.utc)+timedelta(minutes=15)).strftime('%Y-%m-%dT%H:%M:%SZ')))
   return {'ok':True,'demo_code':code,'notice':'Mã đặt lại chỉ hiện trong bản demo, không gửi email.'}
  return {'ok':True,'notice':'Nếu email tồn tại, yêu cầu đã được ghi nhận.'}
 if action=='reset_password':
  email=string(data.get('email')).lower();code=string(data.get('code'));pw=str(data.get('password',''))
  if len(pw)<8:fail('Mật khẩu mới phải ít nhất 8 ký tự.')
  row=one(c,'SELECT id FROM users WHERE email=?',(email,))
  rc=one(c,'SELECT * FROM reset_codes WHERE user_id=?',(row['id'],)) if row else None
  if not rc or rc['expiry']<NOW() or not hmac.compare_digest(rc['hash'],hashlib.sha256(code.encode()).hexdigest()):fail('Mã không hợp lệ hoặc hết hạn.')
  c.execute('UPDATE users SET passhash=? WHERE id=?',(digest(pw),row['id']))
  c.execute('DELETE FROM reset_codes WHERE user_id=?',(row['id'],))
  c.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
  return {'ok':True}
 if action=='newsletter':
  email=string(data.get('email')).lower()
  if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$',email):fail('Email không hợp lệ.')
  c.execute('INSERT OR IGNORE INTO newsletter(email,created) VALUES(?,?)',(email,NOW()))
  return {'ok':True}
 if action=='contact':
  required(u)
  subject=string(data.get('subject'),120);body=string(data.get('body'),2000)
  if len(body)<10:fail('Nội dung liên hệ tối thiểu 10 ký tự.')
  c.execute('INSERT INTO tickets(user_id,subject,body,created) VALUES(?,?,?,?)',(u['id'],subject,body,NOW()))
  return {'ok':True}
 if action=='chat_send':
  customer(u)
  text=string(data.get('body'),1500)
  if not text:fail('Vui lòng nhập nội dung tin nhắn.')
  conversation=one(c,"SELECT id FROM chats WHERE user_id=? AND status='Mở' ORDER BY id DESC LIMIT 1",(u['id'],))
  if not conversation:
   cur=c.execute('INSERT INTO chats(user_id,created) VALUES(?,?)',(u['id'],NOW()));chatid=cur.lastrowid
  else:chatid=conversation['id']
  c.execute('INSERT INTO chat_messages(chat_id,sender,body,created) VALUES(?,?,?,?)',(chatid,'Khách hàng',text,NOW()))
  return {'ok':True}
 if action=='chat_reply':
  required(u,True);chatid=parse_int(data.get('chat_id'),'Chat ID',1);body=string(data.get('body'),1500)
  if not body:fail('Tin nhắn không được trống.')
  if not one(c,'SELECT id FROM chats WHERE id=?',(chatid,)):fail('Cuộc hội thoại không tồn tại.')
  c.execute('INSERT INTO chat_messages(chat_id,sender,body,created) VALUES(?,?,?,?)',(chatid,'Nhân viên' if u['role']=='staff' else 'Admin',body,NOW()))
  return {'ok':True}
 if action=='profile':
  required(u)
  name=string(data.get('name'),100);phone=check_phone(data.get('phone'))
  if len(name)<2:fail('Tên quá ngắn.')
  c.execute('UPDATE users SET name=?,phone=? WHERE id=?',(name,phone,u['id']))
  return {'ok':True}
 if action=='change_password':
  required(u)
  stored=one(c,'SELECT passhash FROM users WHERE id=?',(u['id'],))
  if not validpw(str(data.get('old','')),stored['passhash']):fail('Mật khẩu hiện tại không đúng.')
  pw=str(data.get('password',''))
  if len(pw)<8:fail('Mật khẩu mới ít nhất 8 ký tự.')
  c.execute('UPDATE users SET passhash=? WHERE id=?',(digest(pw),u['id']))
  return {'ok':True}
 if action=='address_save':
  customer(u)
  receiver=string(data.get('receiver'),100);phone=check_phone(data.get('phone'));address=string(data.get('address'),400)
  if len(receiver)<2 or len(address)<10:fail('Tên người nhận hoặc địa chỉ chưa hợp lệ.')
  idx=data.get('id');default=int(bool(data.get('default')))
  if default:c.execute('UPDATE addresses SET is_default=0 WHERE user_id=?',(u['id'],))
  if idx:
   c.execute('UPDATE addresses SET receiver=?,phone=?,address=?,is_default=? WHERE id=? AND user_id=?',(receiver,phone,address,default,idx,u['id']))
  else:c.execute('INSERT INTO addresses(user_id,receiver,phone,address,is_default) VALUES(?,?,?,?,?)',(u['id'],receiver,phone,address,default))
  return {'ok':True}
 if action=='address_delete':
  customer(u);c.execute('DELETE FROM addresses WHERE id=? AND user_id=?',(data.get('id'),u['id']))
  return {'ok':True}
 if action=='wishlist':
  customer(u);pid=string(data.get('product_id'))
  if not one(c,'SELECT id FROM products WHERE id=? AND hidden=0 AND deleted=0',(pid,)):fail('Không tìm thấy sản phẩm.')
  if one(c,'SELECT 1 FROM wishlist WHERE user_id=? AND product_id=?',(u['id'],pid)):
   c.execute('DELETE FROM wishlist WHERE user_id=? AND product_id=?',(u['id'],pid));fav=False
  else:c.execute('INSERT INTO wishlist VALUES(?,?)',(u['id'],pid));fav=True
  return {'ok':True,'favorite':fav}
 if action=='cart_set':
  customer(u)
  vid=parse_int(data.get('variant_id'),'SKU',1);n=parse_int(data.get('qty'),'Số lượng',0)
  v=one(c,'SELECT v.*,p.hidden,p.deleted FROM variants v JOIN products p ON p.id=v.product_id WHERE v.id=?',(vid,))
  if not v or v['hidden'] or v['deleted']:fail('SKU không tồn tại hoặc sản phẩm tạm ẩn.')
  if n>v['stock']:fail(f'SKU này chỉ còn {v["stock"]} đôi.')
  if n:c.execute('INSERT INTO carts(user_id,variant_id,qty) VALUES(?,?,?) ON CONFLICT(user_id,variant_id) DO UPDATE SET qty=excluded.qty',(u['id'],vid,n))
  else:c.execute('DELETE FROM carts WHERE user_id=? AND variant_id=?',(u['id'],vid))
  return {'ok':True}
 if action=='cart_add':
  customer(u)
  vid=parse_int(data.get('variant_id'),'SKU',1);n=parse_int(data.get('qty',1),'Số lượng',1)
  v=one(c,'SELECT v.*,p.hidden,p.deleted FROM variants v JOIN products p ON p.id=v.product_id WHERE v.id=?',(vid,))
  if not v or v['hidden'] or v['deleted']:fail('SKU không tồn tại hoặc sản phẩm tạm ẩn.')
  curr=one(c,'SELECT qty FROM carts WHERE user_id=? AND variant_id=?',(u['id'],vid))
  target=n+(curr['qty'] if curr else 0)
  if target>v['stock']:fail(f'SKU này chỉ còn {v["stock"]} đôi.')
  c.execute('INSERT INTO carts(user_id,variant_id,qty) VALUES(?,?,?) ON CONFLICT(user_id,variant_id) DO UPDATE SET qty=excluded.qty',(u['id'],vid,target))
  return {'ok':True}
 if action=='order_place':
  customer(u)
  items=cart_get(c,u)
  if not items:fail('Giỏ hàng trống.')
  if any(x['qty']>x['stock'] or x['hidden'] or x['deleted'] for x in items):fail('Kho đã thay đổi. Vui lòng điều chỉnh giỏ hàng.')
  name=string(data.get('name'),100);phone=check_phone(data.get('phone'));address=string(data.get('address'),400)
  method=string(data.get('method'))
  if len(name)<2 or len(address)<10 or method not in ('COD','ONLINE'):fail('Thiếu thông tin nhận hàng hoặc phương thức không đúng.')
  summary=cart_sum(c,items,data.get('coupon'))
  oid='NK'+datetime.now().strftime('%y%m%d%H%M%S')+secrets.token_hex(2).upper()
  paystatus='Chưa thanh toán' if method=='COD' else 'Đã thanh toán (demo)'
  c.execute('INSERT INTO orders(id,user_id,name,phone,address,method,payment_status,status,subtotal,shipping,discount,total,coupon,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(oid,u['id'],name,phone,address,method,paystatus,'Chờ xác nhận',summary['subtotal'],summary['shipping'],summary['discount'],summary['total'],summary['coupon'],NOW(),NOW()))
  for x in items:
   c.execute('UPDATE variants SET stock=stock-? WHERE id=? AND stock>=?',(x['qty'],x['variant_id'],x['qty']))
   if c.execute('SELECT changes()').fetchone()[0]!=1:fail('Hết hàng ở một biến thể. Vui lòng thử lại.')
   c.execute('INSERT INTO order_items(order_id,variant_id,product_id,name,color,size,price,qty) VALUES(?,?,?,?,?,?,?,?)',(oid,x['variant_id'],x['product_id'],x['name'],x['color'],x['size'],x['price'],x['qty']))
   c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(x['variant_id'],-x['qty'],'Đặt hàng '+oid,u['email'],NOW()))
  c.execute('INSERT INTO order_history(order_id,status,note,actor,created) VALUES(?,?,?,?,?)',(oid,'Chờ xác nhận','Khách gửi đơn',u['email'],NOW()))
  c.execute('INSERT INTO payment_attempts(order_id,method,amount,status,created) VALUES(?,?,?,?,?)',(oid,method,summary['total'],paystatus,NOW()))
  if summary['coupon']:c.execute('UPDATE coupons SET uses=uses+1 WHERE code=?',(summary['coupon'],))
  c.execute('DELETE FROM carts WHERE user_id=?',(u['id'],))
  audit(c,u['email'],'place_order',oid)
  return {'ok':True,'order_id':oid}
 if action=='order_cancel':
  customer(u)
  o=one(c,'SELECT * FROM orders WHERE id=? AND user_id=?',(data.get('id'),u['id']))
  if not o or o['status']!='Chờ xác nhận':fail('Chỉ có thể hủy đơn của bạn đang chờ xác nhận.')
  order_update(c,o,'Đã hủy',u['email'])
  if o['method']=='ONLINE':c.execute('UPDATE orders SET payment_status=? WHERE id=?',('Chờ hoàn tiền (demo)',o['id']))
  return {'ok':True}
 if action=='return_request':
  customer(u)
  o=one(c,'SELECT * FROM orders WHERE id=? AND user_id=?',(data.get('id'),u['id']))
  if not o or o['status']!='Đã giao':fail('Chỉ yêu cầu đổi trả đơn đã giao của mình.')
  kind=string(data.get('kind'));reason=string(data.get('reason'),1000)
  if kind not in ('Đổi size','Trả hàng') or len(reason)<8:fail('Chọn hình thức và nhập lý do ít nhất 8 ký tự.')
  c.execute('INSERT INTO returns(order_id,user_id,kind,reason,status,created) VALUES(?,?,?,?,?,?)',(o['id'],u['id'],kind,reason,'Chờ xử lý',NOW()))
  return {'ok':True}
 if action=='review':
  customer(u)
  pid=string(data.get('product_id'));rating=parse_int(data.get('rating'),'Số sao',1);body=string(data.get('text'),1000)
  if rating>5 or len(body)<5:fail('Chọn từ 1–5 sao và bình luận ít nhất 5 ký tự.')
  bought=one(c,"SELECT oi.id FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.user_id=? AND o.status='Đã giao' AND oi.product_id=?",(u['id'],pid))
  if not bought:fail('Chỉ đánh giá sản phẩm thuộc đơn hàng đã giao.')
  c.execute("INSERT INTO reviews(user_id,product_id,rating,text,created,status) VALUES(?,?,?,?,?,'Chờ duyệt') ON CONFLICT(user_id,product_id) DO UPDATE SET rating=excluded.rating,text=excluded.text,created=excluded.created,status='Chờ duyệt'",(u['id'],pid,rating,body,NOW()))
  return {'ok':True}
 # ---------------- ADMIN ----------------
 required(u,True)
 actor=u['email']
 # STAFF chỉ có quyền thực hiện nghiệp vụ: đơn hàng, kho và hỗ trợ khách.
 # Các lệnh sửa tài khoản, sản phẩm, marketing, tài chính chỉ ADMIN được phép.
 if u['role']=='staff' and action not in {'order_status','assign_driver','return_status','stock_adjust','stock_count','po_create','po_receive','ticket_reply','chat_reply'}:
  fail(
    f'Tài khoản STAFF không có quyền thực hiện thao tác "{action}". '
    'Vui lòng liên hệ ADMIN.',
    403
)
 if action=='category_save':
  name=string(data.get('name'),100);description=string(data.get('description'),300)
  if len(name)<2:fail('Tên danh mục phải có ít nhất hai ký tự.')
  idx=data.get('id')
  if idx:
   if not c.execute('UPDATE categories SET name=?,description=?,active=? WHERE id=?',(name,description,int(bool(data.get('active',True))),idx)).rowcount:fail('Không tìm thấy danh mục.',404)
  else:c.execute('INSERT INTO categories(name,description,active) VALUES(?,?,1)',(name,description))
  audit(c,actor,action,name)
  return {'ok':True}
 if action=='supplier_save':
  name=string(data.get('name'),140);phone=string(data.get('phone'),30);email=string(data.get('email'),150).lower();address=string(data.get('address'),300)
  if len(name)<3:fail('Tên nhà cung cấp quá ngắn.')
  if phone:check_phone(phone)
  if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail('Email nhà cung cấp không hợp lệ.')
  idx=data.get('id')
  if idx:
   if not c.execute('UPDATE suppliers SET name=?,phone=?,email=?,address=?,active=? WHERE id=?',(name,phone,email,address,int(bool(data.get('active',True))),idx)).rowcount:fail('Không tìm thấy nhà cung cấp.',404)
  else:c.execute('INSERT INTO suppliers(name,phone,email,address,created) VALUES(?,?,?,?,?)',(name,phone,email,address,NOW()))
  audit(c,actor,action,name)
  return {'ok':True}
 if action=='flash_save':
  title=string(data.get('title'),100);pid=string(data.get('product_id'),60)
  percent=parse_int(data.get('percent'),'Giảm phần trăm',1)
  start=string(data.get('start_date'),10);end=string(data.get('end_date'),10)
  if percent>90 or len(title)<3 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',start) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',end) or end<start:fail('Tên, tỷ lệ giảm 1–90% hoặc khoảng ngày Flash Sale không hợp lệ.')
  if not one(c,'SELECT id FROM products WHERE id=? AND deleted=0',(pid,)):fail('Sản phẩm không tồn tại.')
  idx=data.get('id')
  if idx:
   if not c.execute('UPDATE flash_sales SET title=?,product_id=?,percent=?,start_date=?,end_date=?,active=? WHERE id=?',(title,pid,percent,start,end,int(bool(data.get('active',True))),idx)).rowcount:fail('Flash Sale không tồn tại.',404)
  else:c.execute('INSERT INTO flash_sales(title,product_id,percent,start_date,end_date,active,created) VALUES(?,?,?,?,?,?,?)',(title,pid,percent,start,end,int(bool(data.get('active',True))),NOW()))
  audit(c,actor,action,title)
  return {'ok':True}
 if action=='review_status':
  idx=parse_int(data.get('id'),'Đánh giá',1);status=string(data.get('status'))
  if status not in ('Đã duyệt','Đã ẩn','Chờ duyệt'):fail('Trạng thái đánh giá không hợp lệ.')
  if not c.execute('UPDATE reviews SET status=? WHERE id=?',(status,idx)).rowcount:fail('Đánh giá không tồn tại.',404)
  audit(c,actor,action,str(idx)+' '+status)
  return {'ok':True}
 if action=='stock_count':
  vid=parse_int(data.get('variant_id'),'SKU',1);actual=parse_int(data.get('actual_qty'),'Tồn kiểm kê',0)
  reason=string(data.get('reason'),250)
  if len(reason)<5:fail('Cần ghi lý do kiểm kê từ 5 ký tự.')
  row=one(c,'SELECT stock FROM variants WHERE id=?',(vid,))
  if not row:fail('SKU không tồn tại.',404)
  diff=actual-row['stock']
  c.execute('UPDATE variants SET stock=? WHERE id=?',(actual,vid))
  c.execute('INSERT INTO inventory_counts(variant_id,before_qty,actual_qty,delta,reason,actor,created) VALUES(?,?,?,?,?,?,?)',(vid,row['stock'],actual,diff,reason,actor,NOW()))
  c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(vid,diff,'Kiểm kê: '+reason,actor,NOW()))
  audit(c,actor,action,str(vid))
  return {'ok':True,'delta':diff}
 if action=='user_save':
  idx=data.get('id');role=string(data.get('role'))
  if role not in ('admin','staff','customer'):fail('Vai trò phải là CUSTOMER, STAFF hoặc ADMIN.')
  name=string(data.get('name'),100);email=string(data.get('email'),180).lower();phone=string(data.get('phone'),50)
  if phone:phone=check_phone(phone)
  if len(name)<2 or '@' not in email:fail('Tên/email không hợp lệ.')
  if idx:
   if int(idx)==u['id'] and role!='admin':fail('Không được bỏ quyền Admin của chính mình.')
   c.execute('UPDATE users SET name=?,email=?,phone=?,role=? WHERE id=?',(name,email,phone,role,idx))
  else:
   pw=str(data.get('password',''))
   if len(pw)<8:fail('Mật khẩu nhân viên ít nhất 8 ký tự.')
   c.execute('INSERT INTO users(name,email,phone,passhash,role,created) VALUES(?,?,?,?,?,?)',(name,email,phone,digest(pw),role,NOW()))
  audit(c,actor,action,email)
  return {'ok':True}
 if action=='user_delete':
  idx=parse_int(data.get('id'),'ID tài khoản',1)
  row=one(c,'SELECT id,role,email FROM users WHERE id=? AND deleted=0',(idx,))
  if not row:fail('Không tìm thấy tài khoản đang hoạt động.',404)
  if idx==u['id']:fail('Không thể xóa tài khoản Admin đang đăng nhập.')
  if row['role']=='admin':
   remaining=one(c,"SELECT COUNT(*) AS n FROM users WHERE role='admin' AND deleted=0 AND locked=0")['n']
   if remaining<=1:fail('Phải giữ ít nhất một tài khoản Admin hoạt động.')
  # Xóa mềm có ẩn danh: không phá khóa ngoại và vẫn bảo toàn lịch sử đơn/đối soát.
  c.execute('DELETE FROM sessions WHERE user_id=?',(idx,))
  c.execute('DELETE FROM carts WHERE user_id=?',(idx,))
  c.execute('DELETE FROM wishlist WHERE user_id=?',(idx,))
  c.execute('DELETE FROM addresses WHERE user_id=?',(idx,))
  c.execute("UPDATE users SET deleted=1,locked=1,name=?,email=?,phone='',passhash=?,points=0 WHERE id=?",
            ('Tài khoản đã xóa #'+str(idx),f'deleted-{idx}-{secrets.token_hex(4)}@invalid.local',digest(secrets.token_urlsafe(32)),idx))
  audit(c,actor,action,'Tài khoản #'+str(idx)+' đã xóa khỏi danh sách hoạt động')
  return {'ok':True,'notice':'Đã xóa tài khoản khỏi hệ thống hoạt động và vô hiệu hóa đăng nhập; lịch sử đơn hàng được giữ lại.'}
 if action=='user_lock':
  idx=parse_int(data.get('id'),'User ID',1)
  if idx==u['id']:fail('Không thể khóa chính mình.')
  status=int(bool(data.get('locked')))
  c.execute('UPDATE users SET locked=? WHERE id=?',(status,idx))
  if status:c.execute('DELETE FROM sessions WHERE user_id=?',(idx,))
  audit(c,actor,action,str(idx))
  return {'ok':True}
 if action=='product_save':
  pid=string(data.get('id'),60) or 'SP'+secrets.token_hex(3).upper()
  old=one(c,'SELECT id FROM products WHERE id=?',(pid,))
  name=string(data.get('name'),180);sku=string(data.get('sku'),60);line=string(data.get('line'),100);gender=string(data.get('gender'),50);price=parse_int(data.get('price'),'Giá',1)
  old_price=parse_int(data.get('old_price'),'Giá cũ',0) if data.get('old_price') not in ('',None) else None
  image=string(data.get('image'),300) or 'assets/products/air-force-white.webp'
  # Image must be a bundled local asset; external arbitrary URLs not accepted.
  if not re.fullmatch(r'assets/products/[a-z0-9-]+\.webp',image):fail('Ảnh phải là tên tài nguyên có trong assets/products/.')
  if not (ROOT/image).is_file():fail('Ảnh sản phẩm không có trong gói website.')
  if len(name)<3 or len(sku)<3:fail('Tên hoặc SKU chưa đúng.')
  desc=string(data.get('description'),1500);hidden=int(bool(data.get('hidden')))
  if old:
   c.execute('UPDATE products SET sku=?,name=?,line=?,gender=?,price=?,old_price=?,image=?,description=?,hidden=? WHERE id=?',(sku,name,line,gender,price,old_price,image,desc,hidden,pid))
  else:
   c.execute('INSERT INTO products(id,sku,name,line,gender,price,old_price,image,description,hidden,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(pid,sku,name,line,gender,price,old_price,image,desc,hidden,NOW()))
  audit(c,actor,action,pid)
  return {'ok':True,'id':pid}
 if action=='product_delete':
  pid=string(data.get('id'),60)
  p=one(c,'SELECT id,name FROM products WHERE id=? AND deleted=0',(pid,))
  if not p:fail('Sản phẩm không tồn tại hoặc đã xóa.',404)
  # Lưu chứng từ hàng hóa và snapshot order_items, chỉ loại khỏi trang bán và quản lý hiện hành.
  c.execute('DELETE FROM wishlist WHERE product_id=?',(pid,))
  c.execute('DELETE FROM carts WHERE variant_id IN (SELECT id FROM variants WHERE product_id=?)',(pid,))
  c.execute('UPDATE products SET deleted=1,hidden=1 WHERE id=?',(pid,))
  audit(c,actor,action,pid+' · '+p['name'])
  return {'ok':True,'notice':'Đã xóa sản phẩm khỏi cửa hàng và danh mục Admin; lịch sử đơn hàng vẫn được giữ.'}
 if action=='variant_add':
  pid=string(data.get('product_id'));color=string(data.get('color'),80);size=parse_int(data.get('size'),'Size',1);stock=parse_int(data.get('stock'),'Tồn kho',0)
  if not one(c,'SELECT id FROM products WHERE id=? AND deleted=0',(pid,)):fail('Không tìm thấy sản phẩm.')
  if not color:fail('Chưa có màu sắc.')
  c.execute('INSERT INTO variants(product_id,color,size,stock) VALUES(?,?,?,?)',(pid,color,size,stock))
  vid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
  c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(vid,stock,'Tạo SKU',actor,NOW()))
  return {'ok':True}
 if action=='stock_adjust':
  vid=parse_int(data.get('variant_id'),'SKU',1)
  new_qty,reason=validate_stock_adjustment(data.get('stock'),data.get('reason'))
  v=one(c,'SELECT stock FROM variants WHERE id=?',(vid,))
  if not v:fail('SKU không tồn tại.')
  diff=new_qty-v['stock']
  if diff==0:fail('Tồn mới trùng tồn hiện tại; không phát sinh điều chỉnh.')
  c.execute('UPDATE variants SET stock=? WHERE id=?',(new_qty,vid))
  c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(vid,diff,reason,actor,NOW()))
  audit(c,actor,action,'SKU '+str(vid)+'; chênh lệch '+str(diff)+'; '+reason)
  return {'ok':True}
 if action=='po_create':
  vid=parse_int(data.get('variant_id'),'SKU',1);qty=parse_int(data.get('qty'),'Số lượng',1);cost=parse_int(data.get('unit_cost'),'Giá nhập',0)
  if not one(c,'SELECT id FROM variants WHERE id=?',(vid,)):fail('SKU không tồn tại.')
  supplier=string(data.get('supplier'),140)
  if not supplier:fail('Chưa chọn nhà cung cấp.')
  if not one(c,'SELECT id FROM suppliers WHERE name=?',(supplier,)):
   c.execute('INSERT INTO suppliers(name,created) VALUES(?,?)',(supplier,NOW()))
  if not one(c,'SELECT id FROM suppliers WHERE name=? AND active=1',(supplier,)):fail('Nhà cung cấp đang bị vô hiệu hóa.')
  c.execute('INSERT INTO purchase_orders(supplier,variant_id,qty,unit_cost,status,created) VALUES(?,?,?,?,?,?)',(supplier,vid,qty,cost,'Chờ nhập',NOW()))
  return {'ok':True}
 if action=='po_receive':
  idx=parse_int(data.get('id'),'Phiếu nhập',1)
  po=one(c,'SELECT * FROM purchase_orders WHERE id=?',(idx,))
  if not po or po['status']!='Chờ nhập':fail('Phiếu nhập đã được xử lý hoặc không tồn tại.')
  c.execute("UPDATE purchase_orders SET status='Đã nhập' WHERE id=?",(idx,))
  c.execute('UPDATE variants SET stock=stock+? WHERE id=?',(po['qty'],po['variant_id']))
  c.execute('INSERT INTO stock_log(variant_id,delta,reason,actor,created) VALUES(?,?,?,?,?)',(po['variant_id'],po['qty'],'Nhập kho từ PO '+str(idx),actor,NOW()))
  return {'ok':True}
 if action=='order_status':
  o=one(c,'SELECT * FROM orders WHERE id=?',(data.get('id'),))
  if not o:fail('Không có đơn.')
  order_update(c,o,string(data.get('status')),actor)
  if data.get('status')=='Đã hủy' and o['method']=='ONLINE':
   c.execute("UPDATE orders SET payment_status='Chờ hoàn tiền (demo)' WHERE id=?",(o['id'],))
  if data.get('status')=='Đã giao' and o['method']=='ONLINE':
   c.execute('INSERT INTO finance(order_id,kind,amount,note,created) VALUES(?,?,?,?,?)',(o['id'],'Thu online',o['total'],'Mô phỏng giao dịch online',NOW()))
  audit(c,actor,action,o['id'])
  return {'ok':True}
 if action=='assign_driver':
  o=one(c,'SELECT * FROM orders WHERE id=?',(data.get('id'),))
  if not o or o['status'] not in ('Đã xác nhận','Đang đóng gói','Giao thất bại'):fail('Đơn chưa đủ điều kiện phân công.')
  driver=string(data.get('driver'),120)
  if len(driver)<2:fail('Tên người giao chưa đúng.')
  c.execute('UPDATE orders SET driver=?,updated=? WHERE id=?',(driver,NOW(),o['id']))
  c.execute('INSERT INTO order_history(order_id,status,note,actor,created) VALUES(?,?,?,?,?)',(o['id'],o['status'],'Phân công giao: '+driver,actor,NOW()))
  return {'ok':True}
 if action=='refund_demo':
  o=one(c,'SELECT * FROM orders WHERE id=?',(data.get('id'),))
  if not o or o['method']!='ONLINE' or o['payment_status']!='Chờ hoàn tiền (demo)':fail('Chỉ hoàn tiền demo cho đơn online đang chờ hoàn tiền.')
  c.execute("UPDATE orders SET payment_status='Đã hoàn tiền (demo)' WHERE id=?",(o['id'],))
  c.execute('INSERT INTO finance(order_id,kind,amount,note,created) VALUES(?,?,?,?,?)',(o['id'],'Hoàn tiền demo',-o['total'],'Giao dịch hoàn tiền giả lập, không chuyển tiền thật',NOW()))
  return {'ok':True}
 if action=='cod_settle':
  o=one(c,'SELECT * FROM orders WHERE id=?',(data.get('id'),))
  if not o or o['method']!='COD' or o['status']!='Đã giao' or o['payment_status']=='Đã đối soát COD':fail('Chỉ đối soát COD với đơn đã giao, chưa đối soát.')
  c.execute("UPDATE orders SET payment_status='Đã đối soát COD' WHERE id=?",(o['id'],))
  c.execute('INSERT INTO finance(order_id,kind,amount,note,created) VALUES(?,?,?,?,?)',(o['id'],'Thu COD',o['total'],string(data.get('note'),500) or 'Tài xế bàn giao tiền mặt',NOW()))
  return {'ok':True}
 if action=='return_status':
  idx=parse_int(data.get('id'),'Phiếu đổi trả',1)
  status=string(data.get('status'))
  if status not in ('Chờ xử lý','Đang xử lý','Chấp nhận','Từ chối'):fail('Trạng thái không đúng.')
  r=one(c,'SELECT * FROM returns WHERE id=?',(idx,))
  if not r:fail('Không có yêu cầu.')
  c.execute('UPDATE returns SET status=?,admin_note=? WHERE id=?',(status,string(data.get('note'),500),idx))
  if r['kind']=='Trả hàng':
   ordrow=one(c,'SELECT user_id FROM orders WHERE id=?',(r['order_id'],))
   if ordrow:recalculate_membership(c,ordrow['user_id'])
  return {'ok':True}
 if action=='coupon_save':
  code=string(data.get('code'),40).upper();typ=string(data.get('type'));v=parse_int(data.get('value'),'Mức giảm',0);mini=parse_int(data.get('min_total',0),'Đơn tối thiểu',0)
  if not re.fullmatch(r'[A-Z0-9_-]{3,40}',code) or typ not in ('percent','fixed','shipping'):fail('Mã hoặc loại ưu đãi không hợp lệ.')
  if typ=='percent' and v>100:fail('Giảm phần trăm tối đa 100%.')
  c.execute('INSERT INTO coupons(code,type,value,min_total,active,expiry) VALUES(?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET type=excluded.type,value=excluded.value,min_total=excluded.min_total,active=excluded.active,expiry=excluded.expiry',(code,typ,v,mini,int(bool(data.get('active',True))),string(data.get('expiry'),15)))
  return {'ok':True}
 if action=='coupon_toggle':
  c.execute('UPDATE coupons SET active=? WHERE code=?',(int(bool(data.get('active'))),string(data.get('code'))))
  return {'ok':True}
 if action=='content_save':
  idx=data.get('id');typ=string(data.get('type'))
  if typ not in ('faq','policy','news','banner'):fail('Loại nội dung không hợp lệ.')
  title=string(data.get('title'),160);body=string(data.get('body'),2000)
  if len(title)<3:fail('Tiêu đề quá ngắn.')
  if idx:c.execute('UPDATE content SET type=?,title=?,body=?,active=? WHERE id=?',(typ,title,body,int(bool(data.get('active',True))),idx))
  else:c.execute('INSERT INTO content(type,title,body,active,created) VALUES(?,?,?,?,?)',(typ,title,body,int(bool(data.get('active',True))),NOW()))
  return {'ok':True}
 if action=='ticket_reply':
  idx=parse_int(data.get('id'),'Phiếu hỗ trợ',1)
  c.execute("UPDATE tickets SET reply=?,status='Đã trả lời' WHERE id=?",(string(data.get('reply'),2000),idx))
  return {'ok':True}
 if action=='finance_expense':
  amount=parse_int(data.get('amount'),'Số tiền',1)
  c.execute('INSERT INTO finance(kind,amount,note,created) VALUES(?,?,?,?)',('Chi phí',-amount,string(data.get('note'),300),NOW()))
  return {'ok':True}
 fail('Thao tác không được hỗ trợ: '+action)

def get_route(c,u,path):
 if path=='/api/bootstrap':return bootstrap(c,u)
 if path=='/api/reviews':return allrows(c,"SELECT r.*,u.name FROM reviews r JOIN users u ON u.id=r.user_id WHERE r.status='Đã duyệt' ORDER BY r.created DESC")
 if path=='/api/my':
  customer(u)
  chats=allrows(c,'SELECT * FROM chats WHERE user_id=? ORDER BY id DESC',(u['id'],))
  for x in chats:x['messages']=allrows(c,'SELECT * FROM chat_messages WHERE chat_id=? ORDER BY id',(x['id'],))
  return {'orders':orders_get(c,u['id']),'returns':allrows(c,'SELECT * FROM returns WHERE user_id=? ORDER BY id DESC',(u['id'],)), 'reviews':allrows(c,'SELECT * FROM reviews WHERE user_id=?',(u['id'],)),'tickets':allrows(c,'SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC',(u['id'],)),'chats':chats}
 if path=='/api/admin':
  required(u,True)
  users=allrows(c,"SELECT id,name,email,phone,role,locked,tier,points,created FROM users WHERE deleted=0 ORDER BY id DESC")
  for member in users:
   if member['role']=='customer':member['spent']=membership_details(c,member['id'])['spent']
  chats=allrows(c,'SELECT ch.*,u.name,u.email FROM chats ch JOIN users u ON ch.user_id=u.id ORDER BY ch.id DESC')
  for x in chats:x['messages']=allrows(c,'SELECT * FROM chat_messages WHERE chat_id=? ORDER BY id',(x['id'],))
  result={'users':users,'orders':orders_get(c),'returns':allrows(c,'SELECT r.*,u.email FROM returns r JOIN users u ON u.id=r.user_id ORDER BY r.id DESC'),'reviews':allrows(c,'SELECT * FROM reviews ORDER BY id DESC'),'tickets':allrows(c,'SELECT t.*,u.email FROM tickets t JOIN users u ON t.user_id=u.id ORDER BY t.id DESC'),'chats':chats,'purchase_orders':allrows(c,'SELECT p.*,v.color,v.size,pr.name FROM purchase_orders p JOIN variants v ON v.id=p.variant_id JOIN products pr ON pr.id=v.product_id ORDER BY p.id DESC'),'stock_log':allrows(c,'SELECT l.*,pr.name,v.color,v.size FROM stock_log l JOIN variants v ON v.id=l.variant_id JOIN products pr ON pr.id=v.product_id ORDER BY l.id DESC LIMIT 100'),'finance':allrows(c,'SELECT * FROM finance ORDER BY id DESC'),'audit':allrows(c,'SELECT * FROM audit ORDER BY id DESC LIMIT 100'),'newsletter':allrows(c,'SELECT * FROM newsletter ORDER BY id DESC'),'content':allrows(c,'SELECT * FROM content ORDER BY id DESC'),'categories':allrows(c,'SELECT * FROM categories ORDER BY name'),'suppliers':allrows(c,'SELECT * FROM suppliers ORDER BY name'),'inventory_counts':allrows(c,'SELECT * FROM inventory_counts ORDER BY id DESC LIMIT 100'),'flash_sales':allrows(c,'SELECT * FROM flash_sales ORDER BY id DESC')}
  if u['role']=='staff':
   # STAFF chỉ xem người mua, đơn và dữ liệu cần xử lý. Không gửi tài chính,
   # tài khoản quản trị, nhật ký bảo mật hay danh sách email marketing.
   result['users']=[r for r in users if r['role']=='customer']
   for restricted in ('finance','audit','newsletter','content','flash_sales'):
    result[restricted]=[]
  return result
 fail('API không tồn tại.',404)

class Handler(BaseHTTPRequestHandler):
 server_version='NikeDemo/4.3'
 def log_message(self,fmt,*args):sys.stderr.write('[%s] %s\n'%(NOW(),fmt%args))
 def send_json(self,code,obj,cookie=None,clear=False):
  payload=j(obj).encode('utf-8');self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(payload)))
  if cookie:self.send_header('Set-Cookie',f'nike_session={cookie}; HttpOnly; SameSite=Lax; Path=/; Max-Age=432000')
  if clear:self.send_header('Set-Cookie','nike_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0')
  self.end_headers();self.wfile.write(payload)
 def do_GET(self):
  path=urlparse(self.path).path
  if path.startswith('/api/'):
   try:
    with LOCK,db() as c:self.send_json(200,get_route(c,current_user(c,self.headers),path))
   except APIError as e:self.send_json(e.code,{'error':e.message})
   except Exception:traceback.print_exc();self.send_json(500,{'error':'Lỗi hệ thống.'})
   return
  if path=='/':path='/index.html'
  p=(ROOT/path.lstrip('/')).resolve()
  if ROOT not in p.parents or not p.is_file():self.send_error(404,'Not found');return
  # admin page protected on server as well as its APIs
  if path=='/admin.html':
   with LOCK,db() as c:
    who=current_user(c,self.headers)
   if not who or who['role'] not in ('admin','staff'):
    self.send_response(302);self.send_header('Location','/auth.html?next=admin' if not who else '/index.html?forbidden=1');self.end_headers();return
  data=p.read_bytes();mime=mimetypes.guess_type(str(p))[0] or 'application/octet-stream'
  if mime=='text/javascript':mime='application/javascript'
  self.send_response(200);self.send_header('Content-Type',mime+'; charset=utf-8' if mime.startswith(('text/','application/javascript')) else mime);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
 def do_POST(self):
  if urlparse(self.path).path!='/api/action':self.send_json(404,{'error':'Not found'});return
  try:
   length=int(self.headers.get('Content-Length','0'))
   if length>40000:fail('Dữ liệu yêu cầu quá lớn.',413)
   if 'application/json' not in self.headers.get('Content-Type',''):fail('Chỉ chấp nhận JSON.',415)
   origin=self.headers.get('Origin','')
   if origin and not origin.startswith(('http://localhost:'+str(PORT),'http://127.0.0.1:'+str(PORT))):fail('Origin không được phép.',403)
   payload=json.loads(self.rfile.read(length) or b'{}')
   payload['_cookies']=self.headers.get('Cookie','')
   with LOCK,db() as c:
    try:result=data_action(c,current_user(c,self.headers),payload);c.commit()
    except Exception:c.rollback();raise
   self.send_json(200,{k:v for k,v in result.items() if not k.startswith('_')},result.get('_cookie'),result.get('_clear_cookie',False))
  except APIError as e:self.send_json(e.code,{'error':e.message})
  except sqlite3.IntegrityError:self.send_json(400,{'error':'Trùng dữ liệu hoặc vi phạm ràng buộc.'})
  except Exception:traceback.print_exc();self.send_json(500,{'error':'Lỗi máy chủ. Xem terminal để kiểm tra.'})

if __name__=='__main__':
 init_db()
 print(f'Nike Online Demo – http://{HOST}:{PORT} (SQLite: {DBPATH})',flush=True)
 print('Admin demo: admin@nike.demo / Admin@123 | Khách: khach@nike.demo / Khach@123',flush=True)
 ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
