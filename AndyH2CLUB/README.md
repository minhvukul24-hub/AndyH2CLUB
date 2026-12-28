# AndyH2CLUB
Tải và dọn thư viện nhạc. Miễn phí, mã nguồn mở, không cần key.

## Chạy trên Windows
1. Cài Python 3.11 (tick "Add to PATH") và FFmpeg (`winget install ffmpeg`), rồi mở lại CMD.
2. `pip install -r requirements.txt`
3. `python andyh2club.py`

## Đưa lên GitHub
Tạo repository mới, chọn "uploading an existing file", kéo toàn bộ file trong thư mục này vào
(kể cả thư mục `.github`), rồi Commit. Vào tab Actions, chạy "Build EXE" và tải file exe
ở mục Artifacts.

Chỉ tải nhạc bạn có quyền tải.

## Đóng gói file exe
Nhấp đúp `build_exe.bat`. Kết quả nằm ở thư mục `dist\AndyH2CLUB` (gửi khách cả thư mục).

## Phiên bản 1.1.0
- Giao diện đen trắng mới, logo riêng, hiện số bài trong thư mục.
- Thêm mục Giới thiệu.
- Đo BPM bằng FFmpeg và NumPy, phần mềm nhẹ hơn, không cần ffprobe.
- Đóng gói exe kèm FFmpeg.

## Phiên bản 1.2.0
- Đổi nhịp giữ nguyên cao độ, xếp bài theo BPM, giải nén ZIP nhạc.

## Phiên bản 1.3.0
- Auto cue: tìm Intro, Drop, Break, Outro và xuất XML cho rekordbox.

## Phiên bản 1.4.0
- Phân dòng nhạc, gắn màu (không rõ ghi Open), đưa vào XML rekordbox.

## Phiên bản 1.5.0
- Dạng sóng 3 màu theo dải âm, hiện điểm cue.

## Phiên bản 1.6.0
- Chế độ nền Tối, Sáng, Theo máy. Kéo thả file. Chuẩn bị set một nút.

## Phiên bản 2.0.0
- Trang Tổng quan, xử lý song song, nhớ kết quả đo BPM, chế độ tốc độ, màu chủ đạo.

## Phiên bản 3.0.0
- Dò tông Camelot (ước lượng), đưa vào XML rekordbox.
- Biểu đồ phân bố BPM, giao diện bo góc mới.
- Bản build GitHub Actions kèm FFmpeg và logo.

## Phiên bản 3.1.0
- Giao diện kiểu macOS: thanh bên mới, bo tròn, màu xanh, logo đổi theo nền.

## Phiên bản 3.2.0
- Ba nút đỏ, vàng, xanh kiểu macOS (tắt được trong mục Giới thiệu).

## Phiên bản 3.3.0
- Kéo cửa sổ kiểu gốc Windows, tối ưu cho máy yếu (vẽ sóng nhẹ hơn, ffmpeg ưu tiên thấp, đếm bài ở luồng nền).
