# Bản đồ chỉnh sửa nhanh (khi thầy/cô yêu cầu thay đổi)

Mọi giá trị "hay bị hỏi" nằm ở `lanchat/config.py`. Các yêu cầu khác chỉ cần sửa đúng một hàm.

| Thầy/cô yêu cầu | Sửa ở đâu |
|---|---|
| Đổi chu kỳ broadcast (3 s), thời gian coi là offline (10 s) | `config.py`: `BROADCAST_INTERVAL`, `PEER_TIMEOUT` |
| Đổi cổng UDP / TCP mặc định | `config.py`: `DEFAULT_UDP_PORT`, `DEFAULT_TCP_PORT` (hoặc `--udp-port`, `--port`) |
| Đổi định dạng gói UDP `HELLO\|name\|port\|status` | `protocol.py`: `make_hello()` và `parse_hello()` |
| Đổi định dạng khung TCP (`MSG`, `FILE`, `BYE`) | `protocol.py`: `frame_*()` + vòng đọc trong `chat.chat_receiver()` / `filetransfer.file_receiver()` |
| Đổi giới hạn tin nhắn / kích thước khối file | `config.py`: `MAX_MSG`, `CHUNK` |
| Đổi tần suất báo % khi gửi file (10 %) | `filetransfer.py`: `// 10 * 10` trong `_send_worker` và `_receive_one` |
| Thêm một lệnh mới (ví dụ `/history`, `/who`) | `commands.py`: viết hàm `cmd_xxx(arg)` rồi thêm một dòng vào bảng `_COMMANDS` |
| Đổi nội dung thông báo online/offline/unread | `discovery.py` (`_handle_hello`, `_expire_peers`), `chat.py` (`_deliver`) |
| Đổi cách xử lý khi hai người cùng `/chat` nhau | `chat.py`: `register()` |
| Đổi thư mục lưu file / cách đặt tên khi trùng | `--downloads`, `utils.unique_path()` |
| Giới hạn kích thước file nhận | `filetransfer.py`: `_receive_one()` (đã có kiểm tra dung lượng đĩa, thêm một `if size > ...`) |
| Đổi giao diện sang GUI | thay `terminal.py` + `console.py`; các module còn lại không phải sửa |
| Thời gian chờ khi bên kia treo (gửi tin / gửi file / bắt tay) | `config.py`: `SEND_TIMEOUT`, `FILE_STALL_TIMEOUT`, `HANDSHAKE_TIMEOUT`, `CONNECT_TIMEOUT` |
| Tắt việc vô hiệu hoá QuickEdit trên Windows (để bôi đen copy chữ) | `config.py`: `DISABLE_QUICKEDIT = False` |

# Các tình huống lỗi đã được xử lý (để trả lời khi thầy/cô hỏi)

| Tình huống | Cách xử lý | Nằm ở |
|---|---|---|
| Nhận thiếu / dính dữ liệu TCP | Đọc đủ N byte trong vòng lặp (mẫu `Chat_1Server_1Client` gọi `Receive` một lần có thể thiếu) | `protocol.read_exact` |
| `send()` chỉ gửi được một phần | Lặp gửi đến hết, giống vòng `while (sent < strlen(get))` trong `Socket_WebClient` | `netutil.send_all` |
| Gửi độ dài dạng số nhị phân (mẫu C++ gửi `int`) sẽ sai giữa các máy khác kiến trúc | Dùng số thập phân ASCII trong header | `protocol.frame_msg` |
| Peer treo, không đọc dữ liệu, làm giao diện đứng | Giới hạn thời gian `send` của chat; file có `FILE_STALL_TIMEOUT` | `netutil.set_send_timeout`, `filetransfer.py` |
| Peer mất điện / mất Wi-Fi, không gửi FIN | TCP keep-alive (cách bật khác nhau trên Windows và Linux) | `netutil.enable_keepalive` |
| Client kết nối rồi im lặng, chiếm thread | Giới hạn thời gian bắt tay 5 s | `server._handle_incoming` |
| Gói lạ / độc hại (header quá dài, tên file có `../`, mã ANSI) | Giới hạn header, `safe_filename`, `clean` | `protocol.py`, `utils.py` |
| Deadlock giữa khóa dữ liệu và khóa màn hình | Quy ước: không `say()` khi đang giữ `state.lock`; chỉ một khóa dữ liệu | `state.py`, `commands.py` |
| Thread lỗi chết âm thầm | Mọi thread chạy qua `spawn()` và báo lỗi lên màn hình | `threads.py` |
| Hai bên `/chat` nhau cùng lúc | Giữ kết nối do bên có tên nhỏ hơn (theo chữ cái) khởi tạo | `chat.register` |
| Đứt giữa chừng khi truyền file | Xóa file `.part`, báo lỗi hai bên | `filetransfer._receive_one` |
| Ổ đĩa không đủ chỗ | Kiểm tra trước khi nhận | `filetransfer._receive_one` |
| Flood danh sách online / lịch sử | Giới hạn `MAX_PEERS`, `MAX_HISTORY` | `discovery.py`, `chat.py` |

# Khác biệt Windows ↔ Linux đã xử lý

| Vấn đề | Cách xử lý |
|---|---|
| Windows: `SO_REUSEADDR` cho phép hai chương trình cùng lắng nghe một cổng TCP | Chỉ đặt `SO_REUSEADDR` trên Linux/macOS (`netutil.allow_quick_rebind`) |
| Windows chỉ gửi broadcast `255.255.255.255` qua một card mạng (VPN, VirtualBox, WSL làm lệch) | Nếu có nhiều card, gửi lần lượt từ từng IP (`discovery._send_from_interface`) |
| Windows: click chuột vào console làm đứng toàn bộ việc in màn hình (QuickEdit) | Tắt QuickEdit khi chạy (`terminal.setup_terminal`) |
| Windows 10 cần bật mã ANSI để xoá dòng | Bật `VIRTUAL_TERMINAL_PROCESSING` |
| Linux: bấm phím ESC/mũi tên làm kẹt vòng đọc phím | Đọc bằng `os.read` + `select`, bỏ qua chuỗi ESC, không bao giờ chặn |
| Phím Enter/Backspace khác nhau (`\r`/`\n`, `\x08`/`\x7f`) | Xử lý cả hai loại |
| Tên file hợp lệ trên Linux nhưng không hợp lệ trên Windows (`a:b?.txt`, `CON.txt`, dấu chấm cuối, quá dài) | `utils.safe_filename` |
| Ghi file ở chế độ text sẽ đổi `\n` thành `\r\n` | Luôn mở file ở chế độ nhị phân (`rb`/`wb`) |
| Mã hoá ký tự | Luôn UTF-8; `len` tính theo byte |
