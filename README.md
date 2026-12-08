# NIKE ONLINE V4.3 – Website đồ án phân tích thiết kế hướng đối tượng

Website mô phỏng phục vụ báo cáo học phần, **không phải website Nike chính thức**. Ảnh giày trong `assets/products/` là bộ ảnh minh họa gốc đã đóng gói cùng mã nguồn, không phải ảnh sản phẩm do Nike cung cấp.

## Cách chạy (Windows, VS Code)

1. Giải nén, mở thư mục `Nike_Online_Website_V4` (đổi tên tùy ý).
2. Nháy đúp `CHAY_WEB_WINDOWS.bat`, hoặc mở VS Code Terminal trong thư mục chứa `server.py`, chạy `py server.py` (hoặc `python server.py`).
3. Truy cập `http://127.0.0.1:8000` để xem trang khách. Trang xác thực ở `/auth.html`; trang vận hành ở `/admin.html` cần tài khoản Admin hoặc Staff.
4. Không mở `index.html` bằng `file://` hoặc Live Server: dữ liệu cần backend Python + SQLite.
5. Yêu cầu Python 3.9+, không cần `pip install` để **chạy website**. Các script `test_*.py` dùng thư viện tùy chọn `requests`.

### Tài khoản dùng thử

| Vai trò | Tên đăng nhập | Mật khẩu | Ghi chú |
|---|---|---|---|
| Admin | `admin@nike.demo` | `Admin@123` | Quản trị toàn hệ thống |
| Customer | `khach@nike.demo` | `Khach@123` | Chỉ mua sắm và xem đơn của mình |
| Staff | Admin tự tạo trong **Tài khoản & phân quyền** | Do Admin đặt | Chỉ xử lý đơn, kho và hỗ trợ; không có Staff mặc định |

Hãy đổi mật khẩu demo trước khi triển khai tại mạng có người khác truy cập. Mã nguồn **không được thiết kế để đưa lên Internet công cộng**.

## Đối chiếu 15 nhóm FDD

- **F1 – Tài khoản:** Đăng ký với điện thoại 10 số; đăng nhập, đăng xuất; quên mật khẩu (mã giả lập), đổi mật khẩu, hồ sơ, sổ địa chỉ.
- **F2 – Khách hàng:** Đơn của tôi, tổng doanh số hợp lệ, hạng Member/Silver/Gold/VIP và điểm, yêu thích và địa chỉ.
- **F3 – Sản phẩm:** Bộ sưu tập cuộn tới toàn bộ sản phẩm; tìm tên/SKU, lọc dòng/size/giá/giới tính; xem ảnh, giá, màu, size, tồn và đánh giá được duyệt.
- **F4 – Giỏ hàng:** Thêm/sửa/xóa SKU, kiểm tra tồn, voucher, tạm tính, ship, tổng tiền; giỏ khách vãng lai tạm trên máy.
- **F5 – Đặt hàng:** Bắt buộc đăng nhập Customer; kiểm tra địa chỉ/số điện thoại, stock transaction và mã đơn; COD hoặc ONLINE **mô phỏng**.
- **F6 – Sau bán:** Lịch sử/timeline, hủy đơn đúng điều kiện, yêu cầu đổi trả, đánh giá khi Đã giao, in phiếu bán hàng.
- **F7 – Hỗ trợ:** Chat và ticket có phản hồi của nhân viên, FAQ, chính sách, bài viết/banner, đăng ký bản tin (lưu email).
- **B1 – Tài khoản & RBAC:** Customer / Staff / Admin. Admin tạo và phân quyền Staff; xóa mềm tài khoản, khóa/mở và audit.
- **B2 – CRM:** Danh sách khách, tổng đã mua/hạng tự tính, lịch sử đơn, trả lời chat/ticket.
- **B3 – Catalog:** CRUD sản phẩm, xóa mềm, ảnh gói sẵn, danh mục dòng giày, SKU màu × size, duyệt/ẩn đánh giá.
- **B4 – Kho & thu mua:** Biến thể tồn, cảnh báo tồn thấp, điều chỉnh và sổ kho, kiểm kê ghi biên bản, danh bạ nhà cung cấp, PO và nhập hàng.
- **B5 – Đơn & giao hàng:** Tất cả đơn, tìm kiếm, duyệt, đóng gói, phân công người giao, xử lý đổi trả, phiếu bán và in phiếu giao.
- **B6 – Kế toán:** COD, hoàn tiền online **mô phỏng**, ghi chi phí, thống kê thu/chi. Chỉ Admin được thao tác tài chính.
- **B7 – Marketing:** Voucher có giá trị đơn tối thiểu, Flash Sale có ngày hiệu lực **tính trực tiếp vào giá bán**, bài viết/banner/FAQ, bản tin.
- **B8 – Dashboard:** Số đơn, doanh số đơn Đã giao, thống kê tồn thấp, mẫu bán chạy, xuất CSV, nhật ký audit. Chỉ số conversion theo phiên truy cập thật **chưa triển khai**.

## Kiến trúc và quy tắc

- `server.py`: máy chủ HTTP với SQLite, xác thực cookie HttpOnly và RBAC server-side; không cần cài thư viện ngoài.
- `index.html`, `auth.html`, `admin.html`: cửa hàng, xác thực và khu vận hành riêng.
- `js/shop.js`, `js/auth.js`, `js/admin.js`: xử lý giao diện; `css/app.css`: kiểu hiển thị.
- `assets/products/`: 8 ảnh giày WebP offline. Quản trị hiện chọn ảnh gói sẵn, **chưa có upload ảnh tùy ý**.
- `nike_demo.sqlite3`: file cơ sở dữ liệu **tự tạo lần đầu**, không đóng gói trong ZIP. Có thể chuyển dữ liệu từ V4.1/V4.2 bằng cách sao lưu và chép file SQLite cũ vào thư mục bản mới trước khi chạy. `init_db` tự tạo bảng/cột V4.3 còn thiếu.
- Kho trừ tại thời điểm tạo đơn và hoàn lại khi hủy hợp lệ; lịch sử đơn giữ snapshot giá. Flash Sale giảm trực tiếp đơn giá của biến thể trong giỏ/đơn, còn đơn cũ không bị đổi giá.
- Đánh giá mới ở trạng thái **Chờ duyệt**; Admin duyệt hoặc ẩn mới thay đổi danh sách đánh giá công khai.
- Staff chỉ xử lý đơn hàng, nhập/kiểm kê kho và hỗ trợ. Staff không tạo tài khoản, sửa sản phẩm/danh mục, quản lý Flash Sale, duyệt đánh giá hoặc đối soát tiền. Khách không vào được Admin qua giao diện lẫn API.

## Kiểm thử và giới hạn

Chạy `python test_api.py`, `python test_v41.py`, `python test_staff.py` và `python test_v43.py` (yêu cầu `pip install requests`). Các script tạo **SQLite tạm**, không xóa dữ liệu mua sắm đã dùng.

Thanh toán online/hoàn tiền, phân công người giao hàng, hóa đơn, banner và gửi email vẫn có mức **demo/mô phỏng**. Không có payment gateway thật, webhook xác thực chữ ký, đối tác vận chuyển thật, kiểm soát mã sản phẩm chính hãng, multi-warehouse, tỷ lệ conversion theo lượt truy cập, phân tích tài chính chuẩn kế toán hoặc email marketing gửi thật. Đây không phải website có thể thương mại hóa mà không bổ sung bảo mật và vận hành.

**Muốn khởi tạo lại dữ liệu mẫu:** tắt server, sao lưu rồi xóa `nike_demo.sqlite3`, chạy `python server.py`. Việc này sẽ xóa tài khoản/đơn đã tạo trong file demo.
