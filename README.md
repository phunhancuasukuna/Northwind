# CHẠY BẢN CUỐI

## 1. Đặt folder

Giải nén vào:

```text
D:\NorthWind\Northwind_BanCuoi_TiengViet
```

Giữ database nguồn tại:

```text
D:\NorthWind\source\northwind.db
```

## 2. Chạy notebook

Mở folder bằng VS Code, mở Terminal, chạy:

```powershell
python -m pip install -r requirements.txt
```

Mở notebook `Northwind_PhanTich_TiengViet_Sach_Output.ipynb`.

- Chọn kernel: `Python 3.11.0`.
- Bấm `Restart Kernel`.
- Bấm `Run All`.
- Bấm `Save`.

Việc Restart Kernel + Run All rất quan trọng: nó xóa toàn bộ output cũ trong notebook và tạo output mới nhất.

## 3. Chạy dashboard

Chỉ sau khi notebook hiện:

```text
ĐÃ ĐÓNG DUCKDB — BẠN CÓ THỂ MỞ DASHBOARD.
```

mới chạy:

```powershell
python -m streamlit run app_northwind.py
```

## Đã bỏ khỏi phạm vi

- Holt-Winters forecast.
- Logistic Regression retention.
- Order-to-ship dashboard.
- `mart.vw_order_summary`.
- CSV/ZIP export tự động.
