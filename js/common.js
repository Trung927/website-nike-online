'use strict';
const $=(q,p=document)=>p.querySelector(q),$$=(q,p=document)=>Array.from(p.querySelectorAll(q));
const E=x=>String(x??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const V=x=>Number(x||0).toLocaleString('vi-VN')+'đ';
const DATE=x=>x?new Date(x).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'short'}):'-';
const IMG=x=>E(x||'assets/products/air-force-white.webp');
const blank=s=>`<div class="empty"><div class="empty-icon">◌</div><b>${E(s)}</b><p>Không có dữ liệu phù hợp trong bản demo.</p></div>`;
const OPT=(arr,selected)=>arr.map(x=>`<option value="${E(x)}" ${String(x)===String(selected)?'selected':''}>${E(x)}</option>`).join('');
async function API(path='/api/bootstrap',options={}){const r=await fetch(path,{credentials:'same-origin',...options});let d;try{d=await r.json()}catch{throw Error('Không kết nối được máy chủ. Vui lòng chạy python server.py.')}if(!r.ok)throw Error(d.error||'Đã xảy ra lỗi.');return d;}
const ACTION=(action,body={})=>API('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,...body})});
const fd=form=>Object.fromEntries(new FormData(form).entries());
// Cùng quy tắc với server.py: số di động Việt Nam gồm đúng 10 chữ số.
const isValidPhone=value=>/^0[35789][0-9]{8}$/.test(String(value??'').trim());
const PHONE_ERROR='Số điện thoại phải đủ 10 chữ số, bắt đầu bằng 03, 05, 07, 08 hoặc 09.';
// Hỗ trợ các form được dựng động (đăng ký, hồ sơ, giao hàng, trang Admin).
function validatePhoneField(el,show=true){
  if(!el)return true;
  const value=el.value.trim();
  const valid=(!el.required&&!value)||isValidPhone(value);
  el.setCustomValidity(valid?'':PHONE_ERROR);
  const hint=el.parentElement?.querySelector('.phone-error');
  if(hint){hint.textContent=PHONE_ERROR;hint.classList.toggle('visible',show&&!valid)}
  el.classList.toggle('input-invalid',show&&!valid);
  return valid;
}
document.addEventListener('input',e=>{if(e.target.matches('[data-phone]'))validatePhoneField(e.target,true)});
document.addEventListener('focusout',e=>{if(e.target.matches('[data-phone]'))validatePhoneField(e.target,true)});

let timeout;
function toast(msg,error=false){const node=$('#toast');if(!node)return;node.textContent=msg;node.className='toast show'+(error?' error':'');clearTimeout(timeout);timeout=setTimeout(()=>node.className='toast',3800)}
async function run(fn,success='Đã cập nhật thành công.'){try{const x=await fn();if(success)toast(success);return x}catch(e){toast(e.message,true);return null}}
function modal(title,html){const node=$('#modal');if(!node)return;node.innerHTML=`<div class="modal-card"><div class="panel-title"><h2>${E(title)}</h2><button class="close-btn" data-close>✕</button></div>${html}</div>`;node.classList.remove('hidden');$('#overlay')?.classList.remove('hidden');document.body.style.overflow='hidden'}
function closeModal(){$('#modal')?.classList.add('hidden');$('#overlay')?.classList.add('hidden');document.body.style.overflow=''}
function drawer(title,html){let node=$('#drawer');if(!node){modal(title,html);return}node.innerHTML=`<div class="panel-title"><h2>${E(title)}</h2><button class="close-btn" data-close>✕</button></div><div class="drawer-inner">${html}</div>`;node.classList.remove('hidden');$('#overlay').classList.remove('hidden');document.body.style.overflow='hidden'}
function closePanels(){closeModal();$('#drawer')?.classList.add('hidden')}
document.addEventListener('click',e=>{if(e.target.closest('[data-close]')||e.target.id==='overlay')closePanels()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closePanels()});
function csvDownload(name,rows){if(!rows?.length){toast('Chưa có dữ liệu để xuất.',true);return}const keys=Object.keys(rows[0]);const line=r=>keys.map(k=>'"'+String(r[k]??'').replace(/"/g,'""')+'"').join(',');const data='\ufeff'+keys.join(',')+'\n'+rows.map(line).join('\n');const url=URL.createObjectURL(new Blob([data],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url)}

function htmlInvoice(order){const t=(order.items||[]).map(x=>`<tr><td>${E(x.name)}</td><td>${E(x.color)} / ${x.size}</td><td>${x.qty}</td><td>${V(x.price)}</td><td>${V(x.price*x.qty)}</td></tr>`).join('');const html=`<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Phiếu bán hàng ${E(order.id)}</title><style>body{max-width:850px;margin:30px auto;font:15px Arial,sans-serif;color:#222}table{width:100%;border-collapse:collapse;margin:25px 0}th,td{padding:9px;border:1px solid #ddd;text-align:left}h1{letter-spacing:-2px}small{color:#666}</style></head><body><h1>NIKE ONLINE · PHIẾU BÁN HÀNG DEMO</h1><p>Mã đơn: <b>${E(order.id)}</b> · Ngày: ${DATE(order.created)}</p><p>Người nhận: ${E(order.name)} · ${E(order.phone)}<br>Địa chỉ: ${E(order.address)}</p><table><thead><tr><th>Sản phẩm</th><th>Màu/size</th><th>SL</th><th>Đơn giá</th><th>Thành tiền</th></tr></thead><tbody>${t}</tbody></table><p>Tạm tính: ${V(order.subtotal)}<br>Phí vận chuyển: ${V(order.shipping)}<br>Giảm giá: ${V(order.discount)}</p><h2>Tổng cộng: ${V(order.total)}</h2><p>Trạng thái: ${E(order.status)} · Hình thức: ${E(order.method)} / ${E(order.payment_status)}</p><hr><small>Tài liệu minh họa dùng trong bài tập lớn; không phải hóa đơn VAT hoặc chứng từ giao dịch thực.</small></body></html>`;let url=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));let a=document.createElement('a');a.href=url;a.download='Phieu_ban_hang_'+order.id+'.html';a.click();URL.revokeObjectURL(url)}
