# 2AM Thời Trang Ads Dashboard

Dashboard Meta Ads (chi tiêu → tin nhắn) cho tài khoản **2AM Thời Trang | BiBi Huế**, 30 ngày gần nhất (31/10 – 29/11/2026).

Xem trực tiếp: GitHub Pages của repo này.

- `index.html`: dashboard tĩnh (HTML + d3), dữ liệu nhúng sẵn
- `data.json`: dữ liệu dashboard (tự cập nhật)
- `sync_meta.py`: script lấy dữ liệu từ Meta Marketing API

Quy tắc: Cost/Mes tính trên tổng (không lấy trung bình theo ngày); tin nhắn không phải đơn hàng; chưa có doanh thu nên chưa tính ROAS/%CIR.

## Tự đồng bộ (GitHub Actions)

Workflow `.github/workflows/sync.yml` chạy mỗi giờ (và chạy tay qua tab Actions → Sync Meta Ads → Run workflow), gọi Meta Marketing API rồi ghi lại `data.json`.

Cần thêm 2 secret trong **Settings → Secrets and variables → Actions**:

- `META_ACCESS_TOKEN`: System User token (quyền `ads_read`) của Business Manager
- `META_AD_ACCOUNT_ID`: ID tài khoản quảng cáo (không có `act_`)

Token chỉ nằm trong GitHub Secrets, không bao giờ xuất hiện trong trang web.
