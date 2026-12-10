"""Quy tac tinh gia Flash Sale: khong phu thuoc HTTP/SQLite."""
def price_after_flash(price_vnd, percent):
    price, discount = int(price_vnd), int(percent)
    if price <= 0 or not (0 <= discount <= 100):
        raise ValueError("Gia hoac ty le giam gia khong hop le")
    return max(1, (price * (100 - discount) + 50) // 100)
