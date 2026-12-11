# Bảng tin theo dõi tự động (bốc thăm / 抽選 thẻ Pokémon, One Piece...)

GitHub Actions chạy mỗi giờ -> `scripts/fetch.py` đọc `docs/data/config.json`, tìm tin,
lọc theo điều kiện, ghi `docs/data/items.json` -> `docs/index.html` (GitHub Pages) hiển thị.
Trang có tab **Thiết lập tìm kiếm** để sửa chủ đề, điều kiện, tần suất (1/3/6/12/24 giờ).

## Cài đặt (một lần)
1. Tạo repo GitHub, upload toàn bộ thư mục này.
2. Settings -> Pages: Deploy from a branch, `main`, thư mục `/docs`.
3. Settings -> Actions -> General -> Workflow permissions: Read and write.
4. Actions -> "Cập nhật tin" -> Run workflow.
5. Tạo token: Settings (tài khoản) -> Developer settings -> Fine-grained tokens,
   chỉ chọn repo này, quyền Contents: Read and write. Dán vào tab Thiết lập để lưu cấu hình.

## SNS (tùy chọn, thêm trong Settings -> Secrets and variables -> Actions)
- Bluesky (miễn phí): `BSKY_HANDLE`, `BSKY_APP_PASSWORD` (app password).
- X/Twitter: `X_BEARER_TOKEN` (API tìm kiếm của X thường phải trả phí).
- Mastodon: không cần khóa, khai báo dạng `mstdn.jp/ポケカ` trong chủ đề.
