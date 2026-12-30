# PlayPulse — Astrocade Analytics

Đây là một dashboard độc lập, được xây dựng mới từ dữ liệu công khai trong bản lưu website người dùng cung cấp. Không sử dụng lại CSS, JavaScript bundle, logo, bố cục hoặc ảnh của AstroRanks. Nguồn dữ liệu mặc định là AstroRanks (theo dõi nền tảng Astrocade).

## Chạy ngay

Mở `index.html` bằng Chrome hoặc tải thư mục lên hosting. Để nút Refresh hoạt động, nên chạy qua HTTP/HTTPS:

```sh
python3 -m http.server 8000
```

Mở http://localhost:8000. Không cần thư viện CDN, SDK, JavaScript build hay cơ sở dữ liệu.

## Cập nhật dữ liệu hằng ngày

**Cần máy chủ có Python 3.9+, kết nối Internet và quyền ghi vào thư mục assets.** Một hosting chỉ chứa file HTML/CSS tĩnh không thể tự chạy cron.

Kiểm tra và cập nhật thủ công:

```sh
python3 scripts/refresh.py --dry-run
python3 scripts/refresh.py
```

Lựa chọn **một** cách sau để chạy hằng ngày, không dùng nhiều scheduler đồng thời.

### 1. VPS / hosting có cron

Tạo cron job lúc 07:00 giờ Việt Nam (00:00 UTC):

```cron
0 0 * * * cd /duong-dan-tuyet-doi/playpulse && /usr/bin/python3 scripts/refresh.py >> refresh.log 2>&1
```

Nếu cron của hosting đã dùng múi giờ Việt Nam, thay `0 0` bằng `0 7`. Tùy hosting, đường dẫn Python có thể khác. Folder `assets` phải cho phép tiến trình cron ghi.

### 2. VPS: server Python tích hợp lịch cập nhật

```sh
python3 scripts/serve.py --bind 0.0.0.0 --port 8000
```

Server tự tải snapshot lúc 07:00 ICT mỗi ngày, và bắt kịp một lượt khi khởi động sau giờ đó nếu dữ liệu còn cũ. Cần giữ tiến trình chạy (systemd, container hoặc supervisor); triển khai công khai sau reverse proxy và HTTPS. Đây là server nhỏ cho MVP, không phải web server sản xuất tải lớn.

### 3. GitHub Actions (static hosting / GitHub Pages)

Đưa nội dung folder lên repo, giữ `.github/workflows/daily-refresh.yml`. Bật Actions và cho workflow quyền ghi repository. Workflow chạy mỗi 00:00 UTC và có nút Run workflow. Cần thiết lập deploy tĩnh để publish commit mới (tuỳ nhà cung cấp). Workflow chưa được kích hoạt trên một repository thực tế.

## Dữ liệu và giới hạn

- Script tải đúng 3 tài nguyên công khai: trang chủ, `/api/stats`, `/api/discover`, mặc định từ https://astroranks.com.
- Nguồn có thể đổi cấu trúc, rate-limit hoặc ngừng cho truy cập. Chỉ vận hành khi được phép theo điều khoản nguồn; không dùng endpoint yêu cầu tài khoản, không vượt chặn.
- Khi tải/kiểm tra thất bại, quy trình giữ snapshot đã xuất bản gần nhất và in lỗi, không xóa dữ liệu.
- `assets/snapshot.json` / `snapshot.js` là phiên bản hiện tại. `assets/history/YYYY-MM-DD.json` là một bản cho ngày dữ liệu quan sát thực tế (ICT), không phải ngày chạy. `history.json` và `history.js` chứa chỉ mục lịch sử.
- Nút Refresh trên frontend tải **snapshot đã publish mới nhất** trên hosting, không gọi nguồn gốc trực tiếp để tránh CORS. Lịch cập nhật thực sự chạy server-side.
- Website phản ánh những game/creator quan sát trong nguồn trả về: tổng số game và creator là số liệu toàn nền tảng, nhưng danh sách chi tiết chỉ gồm subset homepage, featured và genre leaders. Không giả định có toàn bộ database.
- Lịch sử bắt đầu từ dữ liệu đầu tiên, tự tăng mỗi ngày. Giá trị trống là chưa có dữ liệu. Calculator chỉ ước tính theo tỷ lệ tuỳ chỉnh, không phải doanh thu thực tế.
- Watchlist và compare lưu bằng localStorage trên thiết bị. Không có đăng nhập, cloud sync, hay cơ sở dữ liệu tài khoản trong bản MVP.

## Cấu trúc

```text
index.html
assets/
  styles.css
  app.js
  snapshot.json
  snapshot.js
  history.json
  history.js
  history/
scripts/
  refresh.py
  serve.py
.github/workflows/daily-refresh.yml
```

## GitHub Pages deployment

Deployed in the existing user Pages repository under `/playpulse/`. The root website is unchanged. `playpulse-daily.yml` runs at 00:00 UTC (07:00 ICT), also on demand. Since GitHub Actions' GITHUB_TOKEN does not automatically trigger branch-based Pages builds, the dashboard loads the latest public snapshot directly from the repository's raw JSON and falls back to the previously published local snapshot.
