# Thanh khoản cổ phiếu

Công cụ cho biết **mua hoặc bán ngay X đồng một cổ phiếu sẽ mất bao nhiêu vì thanh khoản**. Số liệu được tính từ sổ lệnh
3 mức giá của cổ phiếu HOSE, HNX và UPCOM, tự thu thập qua SSI FastConnect.

> Đây là công cụ học thuật, **không phải khuyến nghị đầu tư**. Chương trình chỉ đọc dữ liệu thị trường, không đặt, sửa
> hay hủy lệnh.

## Mục lục

1. [Vấn đề và người dùng](#1-vấn-đề-và-người-dùng)
2. [Chức năng](#2-chức-năng)
3. [Chạy nhanh để xem sản phẩm](#3-chạy-nhanh-để-xem-sản-phẩm)
4. [Thu thập dữ liệu mới](#4-thu-thập-dữ-liệu-mới)
5. [Hướng dẫn dùng dashboard](#5-hướng-dẫn-dùng-dashboard)
6. [Kiến trúc và cấu trúc thư mục](#6-kiến-trúc-và-cấu-trúc-thư-mục)
7. [Dữ liệu](#7-dữ-liệu)
8. [Phương pháp tính](#8-phương-pháp-tính)
9. [Dự báo khô thanh khoản](#9-dự-báo-khô-thanh-khoản)
10. [Kiểm thử và kiểm chứng](#10-kiểm-thử-và-kiểm-chứng)
11. [Xử lý lỗi thường gặp](#11-xử-lý-lỗi-thường-gặp)
12. [Giới hạn đã biết](#12-giới-hạn-đã-biết)
13. [Bảo mật](#13-bảo-mật)

## 1. Vấn đề và người dùng

Khối lượng khớp cho biết cổ phiếu đã giao dịch bao nhiêu, không cho biết lệnh của bạn khớp được ở giá nào ngay lúc này. Nếu
sổ lệnh mỏng, lệnh lớn phải khớp ở giá xấu hơn. Phần chênh so với giá giữa là **chi phí thoát hàng**.

| Người dùng | Câu hỏi | Phần trả lời trên dashboard |
|---|---|---|
| Nhà đầu tư cá nhân | Bán ngay số tiền này mất bao nhiêu? | Thẻ kết luận, vị trí so với thị trường |
| Người quản lý danh mục | Mã nào chịu được lệnh lớn hơn? | Đường cong chi phí, bảng so sánh |
| Bộ phận quản lý rủi ro | Mã nào đang khó thoát hàng? Có ổn định không? | Cảnh báo, xếp hạng, so sánh nhiều phiên |

## 2. Chức năng

- **Đo chi phí mua/bán ngay** cho lệnh từ 100 triệu đến 10 tỷ đồng, theo bps và theo đồng.
- **Xếp hạng** mã rủi ro nhất và tốt nhất trong phạm vi VN30, HOSE, HNX, UPCOM hoặc tất cả.
- **Cảnh báo:** khóa thanh khoản, không đủ chỗ trong 3 mức giá, spread bất thường. Mỗi loại ghi rõ ngưỡng.
- **Vị trí so với thị trường:** mã đang xem tốt hơn bao nhiêu % số mã cùng sàn và cùng quy mô.
- **So sánh 2–5 mã:** đường cong chi phí, bảng chỉ số, kết quả qua nhiều phiên.
- **Dự báo khô thanh khoản sau 15 phút:** dự báo từ sổ lệnh mới nhất khi bộ ghi đang chạy; hiện sẵn kết quả đánh giá so với baseline và cho xem lại dự báo theo ngày,
  giờ, kèm kết quả thật.
- **Bộ ghi thời gian thực:** tự đăng ký lại hoặc kết nối lại khi mất tin, có thông báo Windows.

## 3. Chạy nhanh để xem sản phẩm

Phần này **không cần tài khoản hay khóa SSI**, chỉ cần dữ liệu đã thu. Cần mạng trong lần cài thư viện đầu tiên.

**Môi trường đã thử:** Windows 11, Python 3.14.7, Streamlit 1.65.0, pandas 3.0.6, scikit-learn 1.9.1. Các phiên bản hoặc hệ
điều hành khác chưa được thử. `requirements.txt` cố định Streamlit 1.65.0 vì nền động và nút đổi giao diện dùng
`st.components.v1.html`, hàm mà Streamlit đã thông báo sẽ gỡ bỏ. Không nâng cấp Streamlit trước khi thay hàm này.

**Bước 1. Giải nén.** Giải nén gói mã nguồn, rồi giải nén gói dữ liệu **vào cùng thư mục**. Sau khi giải nén, `data_raw/`
phải nằm ngang hàng với `src/`:

```text
thu-muc-du-an/
├── src/
├── tests/
├── results/         <- kết quả dự báo tính sẵn (có trong gói mã nguồn)
├── data_raw/        <- từ gói dữ liệu
├── data_clean/      <- từ gói dữ liệu
├── requirements.txt
└── README.md
```

**Bước 2. Mở PowerShell tại thư mục dự án**, tạo môi trường riêng và cài thư viện:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Bước 3. Chạy dashboard:**

```powershell
.\.venv\Scripts\python.exe -m streamlit run src/app/dashboard.py
```

**Bước 4.** Mở <http://localhost:8501>. Dừng chương trình bằng `Ctrl+C`.

Nếu chỉ có gói mã nguồn, dashboard vẫn mở được nhưng báo chưa có sổ lệnh. Khi đó cần giải nén thêm gói dữ liệu hoặc tự thu dữ
liệu theo mục 4.

Các lệnh bên dưới viết gọn là `python`. Nếu dùng môi trường riêng ở trên, thay bằng `.\.venv\Scripts\python.exe`.

## 4. Thu thập dữ liệu mới

Cần tài khoản SSI có quyền dùng FastConnect.

### 4.1. Cấu hình

1. Tạo API Key tại <https://developers.ssi.com.vn> (Bảng điều khiển → Quản lý API Key).
2. Tạo file cấu hình: `copy .env.example .env`
3. Mở `.env` và điền thông tin:

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `SSI_CLIENT_ID` | Theo thông tin SSI cấp | Mã khách hàng của ứng dụng. Chương trình không tự kiểm tra biến này có trống không |
| `SSI_API_KEY`, `SSI_API_SECRET` | Có | Cặp khóa API; thiếu một trong hai thì chương trình dừng và báo rõ |
| `SSI_PRIVATE_KEY` hoặc `SSI_PRIVATE_KEY_FILE` | Nếu SSI cấp | Nội dung khóa riêng hoặc đường dẫn tới file khóa |
| `SSI_OTP` | Khi SSI yêu cầu | Mã dùng một lần; nên truyền bằng `--otp` thay vì lưu vào file |
| `SSI_QUOTE_PRICE_SCALE` | Không | `auto` (mặc định), `1` (giá tính bằng đồng) hoặc `1000` (nghìn đồng) |
| `DATA_DIR` | Không | Nơi bộ ghi lưu dữ liệu. **Dashboard luôn đọc `data_raw/`**, nên hãy giữ giá trị mặc định |

### 4.2. Kiểm tra kết nối

```powershell
python -m src.ssi_api.check
```

Lệnh này đăng nhập, đếm số mã từng sàn và nghe luồng dữ liệu trong 20 giây. Ngoài giờ giao dịch có thể không có tin nào.

### 4.3. Chạy bộ ghi

```powershell
python -m src.ssi_api.stream --until 15:05    # chạy ngay, dừng lúc 15:05 hôm nay
python -m src.ssi_api.stream --sessions 5     # 5 phiên, thứ 2–6, 8:50–15:05, tự chờ giữa các phiên
```

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--until HH:MM` | `15:05` | Giờ dừng trong ngày (giờ Việt Nam) |
| `--sessions N` | `0` | Ghi N phiên liên tiếp; khi N > 0 thì dùng khung 8:50–15:05. Chương trình **không biết lịch nghỉ lễ** |
| `--universe` | `all` | `all` (cả 3 sàn) hoặc `vn30` |
| `--vn30-every` | `5` | Số giây giữa hai ảnh chụp VN30 |
| `--market-every` | `60` | Số giây giữa hai ảnh chụp toàn thị trường (tối thiểu 10) |
| `--otp` | – | Mã OTP, nếu SSI yêu cầu |

Giữ máy bật, không để máy ngủ và không đóng terminal. Bấm `Ctrl+C` để dừng sớm; chạy lại trong ngày thì dữ liệu được **ghi nối
tiếp**. Nhật ký nằm ở `logs/recorder.log`.

**Nên khởi động gần giờ mở cửa.** Danh sách mã lấy lúc 7:02 (23/11) và 8:03 (19/11) bị thiếu, nên hai phiên đó thiếu mã. Danh
sách mã không được tải lại trong lúc ghi. Riêng giá tham chiếu thì được thử lại mỗi 60 giây.

**Cách đăng ký luồng dữ liệu.** Mặc định là đăng ký theo cả sàn. Có thể quay lại cách đăng ký theo từng mã bằng biến môi
trường, đặt trong cùng cửa sổ PowerShell trước khi chạy bộ ghi:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SSI_SUBSCRIBE_MODE` | `board` | `board`: theo sàn; đặt giá trị khác, ví dụ `symbol`: theo từng mã |
| `SSI_SUBSCRIBE_CHUNK` | `50` | Số mã mỗi yêu cầu (chỉ dùng khi đăng ký theo từng mã) |
| `SSI_SUBSCRIBE_PAUSE` | `0.15` | Số giây nghỉ giữa hai yêu cầu (chỉ dùng khi đăng ký theo từng mã) |

### 4.4. Lệnh bổ sung

```powershell
# Bù giá tham chiếu, trần, sàn cho một ngày đã ghi
python -m src.ssi_api.master --day 2026-11-17

# Tải nến 1 phút và tổng hợp ngày. Đây KHÔNG phải sổ lệnh và dashboard không hiển thị
python -m src.ssi_api.history --from 2026-11-23 --to 2026-11-23 --universe vn30
```

## 5. Hướng dẫn dùng dashboard

1. **Thanh lọc:** chọn ngày, phạm vi sàn, giá trị lệnh, chiều mua/bán và giao diện tối/sáng. Khi bộ ghi đang chạy, bật "Tự cập
   nhật 30 giây" để xem dữ liệu mới.
2. **Cột trái:** độ rộng thị trường, phân nhóm thanh khoản, spread và chi phí trung vị, số mã không đủ chỗ.
3. **Cột giữa:** 20 mã rủi ro nhất hoặc tốt nhất. Dấu `*` và thanh sọc nghĩa là 3 mức giá không đủ chỗ, nên chi phí hiển thị
   chỉ là **cận dưới**.
4. **Cột phải:** giá, vùng giá, chi phí ước tính, vị trí so với thị trường, sổ lệnh và cách tính của mã đang xem.
5. **Cảnh báo:** số mã và lý do của từng loại cảnh báo.

| Tab | Nội dung |
|---|---|
| Bảng giá thanh khoản | Toàn bộ mã trong phạm vi đang chọn, có ô tìm mã |
| So sánh | 2–5 mã: đường cong chi phí, bảng chỉ số, kết quả qua nhiều phiên |
| Trong phiên | Spread theo phút và bản đồ nhiệt 15 phút |
| Kiểm chứng | 7 bất biến tài chính và chất lượng dữ liệu đã ghi |
| Phương pháp | Công thức và giới hạn |
| Dự báo | Dự báo từ dữ liệu mới nhất, kết quả đánh giá tính sẵn, xem lại dự báo theo ngày và giờ, hệ số của mô hình (mục 9) |

**Ảnh chụp mới nhất của một ngày đã xong thường là sau giờ đóng cửa.** Dashboard ghi chú khi không còn mã nào trong giờ khớp
lệnh liên tục. Đừng dùng ảnh này để kết luận về thanh khoản trong phiên; hãy xem phần "Qua nhiều phiên" trong tab So sánh, phần
này chỉ dùng giờ khớp lệnh liên tục.

## 6. Kiến trúc và cấu trúc thư mục

```text
SSI FastConnect ──> Bộ ghi ──> data_raw/ ──> Chuẩn hóa + phân tích ──> Dashboard
 (WebSocket, REST)                                   │
                                                     ├──> data_clean/ (tóm tắt phiên, kết quả đánh giá)
                                                     └──> results/forecast.json (dự báo tính sẵn)
```

Dashboard chỉ đọc file, không kết nối tới SSI. Vì vậy mở hay tắt dashboard không làm dừng bộ ghi.

```text
src/
├── common.py              Thư mục gốc, múi giờ, giờ giao dịch, lịch phiên
├── ssi_api/
│   ├── config.py          Đọc cấu hình từ .env
│   ├── stream.py          Bộ ghi: đăng ký luồng, chụp ảnh, giám sát, kết nối lại
│   ├── book.py            Dựng sổ lệnh mới nhất từng mã, quy đổi giá về đồng
│   ├── master.py          Giá tham chiếu, trần, sàn
│   ├── storage.py         Ghi JSONL và gzip
│   ├── notify.py          Thông báo Windows
│   ├── check.py           Kiểm tra kết nối
│   └── history.py         Tải nến và tổng hợp ngày
├── data/parse.py          Chuẩn hóa sổ lệnh thô
├── finance/
│   ├── market.py          Bước giá và giờ giao dịch từng sàn
│   ├── liquidity.py       Spread, độ sâu, mất cân bằng, mô phỏng khớp lệnh
│   └── history.py         Chỉ số ước tính từ nến (Corwin–Schultz, Amihud)
├── analytics/
│   ├── sanity.py          7 bất biến tài chính
│   ├── liquidity_ml.py    Đặc trưng, nhãn, mô hình, đánh giá walk-forward
│   ├── forecast_replay.py Tính sẵn dự báo và phần xem lại theo ngày
│   └── forecast_live.py   Dự báo từ sổ lệnh mới nhất bằng mô hình học sẵn
└── app/
    ├── dashboard.py       Giao diện Streamlit
    ├── data.py            Lớp dữ liệu, cảnh báo, xếp hạng, so sánh
    ├── multiday.py        Tóm tắt và so sánh nhiều phiên
    ├── theme.py           Màu, font, CSS
    └── background.py      Nền động và đổi giao diện
tests/                     85 kiểm thử tự động
results/forecast.json      Kết quả dự báo tính sẵn mà dashboard đọc
results/live_model.json    Mô hình logistic và ngưỡng đã học, dùng cho dự báo từ dữ liệu mới nhất
```

## 7. Dữ liệu

### 7.1. Nguồn

| Nguồn SSI | Dữ liệu |
|---|---|
| WebSocket `quote` | Giá và khối lượng chờ mua/bán; dự án dùng 3 mức tốt nhất |
| WebSocket `trade` | Giá khớp, khối lượng, giá trị |
| WebSocket `room` | Giao dịch và room của khối ngoại |
| REST `securitiesByBoard` | Danh sách mã theo sàn và rổ VN30 |
| REST `masterdata` | Giá tham chiếu, trần, sàn |
| REST `ohlc`, `securitiesSummary` | Nến và tổng hợp ngày (chỉ lệnh `history`) |

Chương trình giữ các mã đúng 3 ký tự (chữ cái đứng đầu) trong danh sách theo sàn. Cách này loại chứng quyền, ETF và các mã
chứng khoán khác có mã dài hơn.

### 7.2. File của mỗi ngày: `data_raw/<YYYY-MM-DD>/`

| File | Nội dung |
|---|---|
| `market_snapshots.jsonl.gz` | Ảnh toàn thị trường, mặc định mỗi 60 giây; mỗi dòng là một ảnh |
| `rest_snapshots.jsonl` | Ảnh VN30, mặc định mỗi 5 giây. Tên file có chữ `rest` nhưng dữ liệu đến từ **WebSocket** |
| `latest_market.json` | Ảnh toàn thị trường mới nhất |
| `eod.json` | Trạng thái lúc bộ ghi dừng; dùng để nhận biết phiên đã kết thúc |
| `master.json` | Giá tham chiếu, trần, sàn. Ngày 16/11 không có file này vì giá đã nằm sẵn trong các ảnh chụp |
| `vn30.json` | Danh sách VN30 lấy khi khởi động |
| `stream.jsonl` | Các sự kiện kết nối, mất tin và dừng |

`data_clean/daily/` lưu bản tóm tắt từng phiên, `data_clean/ml_results.json` lưu kết quả đánh giá mô hình gần nhất,
`results/forecast.json` lưu dự báo tính sẵn. Cả ba có thể tạo lại từ `data_raw/`.

### 7.3. Từ điển dữ liệu

| Trường | Đơn vị | Ý nghĩa |
|---|---|---|
| `recv_ts` | ISO 8601, UTC+7 | Thời điểm chụp ảnh, áp dụng cho mọi mã trong ảnh; không phải giờ khớp lệnh |
| `symbol`, `exchangeCode` | – | Mã và sàn |
| `bidPrice1..3`, `bidVol1..3` | đồng, cổ phiếu | 3 mức mua tốt nhất; trống nghĩa là không có lệnh chờ |
| `askPrice1..3`, `askVol1..3` | đồng, cổ phiếu | 3 mức bán tốt nhất; trống nghĩa là không có lệnh chờ |
| `refPrice`, `ceilingPrice`, `floorPrice` | đồng | Giá tham chiếu, trần, sàn |
| `closePrice` | đồng | Giá khớp gần nhất |
| `totalTradingVolume`, `totalTradingValue` | cổ phiếu, đồng | Lũy kế trong ngày |
| `mid`, `spread_bps`, `spread_ticks` | đồng, bps, bước giá | Giá giữa và spread (tính ra) |
| `depth_bid_vnd`, `depth_ask_vnd` | đồng | Tổng giá trị chờ ở 3 mức mỗi bên (tính ra) |
| `imbalance` | −1 đến 1 | Dương: bên mua chờ nhiều hơn (tính ra) |
| `cost_bps`, `cost_vnd`, `full` | bps, đồng, đúng/sai | Chi phí trên phần khớp được; 3 mức giá có đủ chỗ cho cả lệnh không (tính ra) |

### 7.4. Các phiên đã thu

"Số mã" là số mã có sổ lệnh trong giờ khớp lệnh liên tục. Số ảnh VN30 là số ảnh **bộ ghi gốc** đã chụp.

| Phiên | Số mã | Ảnh VN30 | Ảnh toàn thị trường | Ghi chú |
|---|---:|---:|---:|---|
| 16/11/2026 | 1.145 | 3.277 | 273 | Bắt đầu 10:31 |
| 17/11/2026 | 1.292 | 4.379 | 365 | Bù giá tham chiếu sau phiên; DKC và HHN sai đơn vị giá (mục 12) |
| 18/11/2026 | 1.297 | 4.347 | 362 | Gián đoạn 10:16–10:19 |
| 19/11/2026 | 773 | 4.379 | 365 | UPCOM chỉ có 90 mã |
| 20/11/2026 | 1.393 | 4.379 | 365 | Đủ thời gian |
| 23/11/2026 | 1.290 | 4.380 | 365 | Thiếu HPG |
| 25/11/2026 | 1.293 | 4.380 | 365 | Đủ thời gian |
| 26/11/2026 | 1.152 | 3.780 | 315 | Bắt đầu 9:49 |
| 27/11/2026 | 1.256 | 4.128 | 345 | Trước 9:42 chỉ có dưới 50 mã do SSI từ chối phần lớn yêu cầu đăng ký |
| 30/11/2026 | 1.300 | 4.379 | 365 | Đủ thời gian; đăng ký theo sàn |

Ngày 24/11 không nhận được tin nào và SSI cũng không trả nến VN30, nên không tính là một phiên.

### 7.5. Gói dữ liệu kèm bài nộp

Dữ liệu gốc của 10 phiên khoảng 951 MB, phần lớn là ảnh VN30 mỗi 5 giây. Gói nộp kèm:

- **Giữ nguyên** ảnh toàn thị trường và các file nhỏ của cả 10 phiên.
- **Lấy thưa** `rest_snapshots.jsonl`: giữ một ảnh sau mỗi 50 giây trở lên, đúng quy tắc phần dự báo dùng khi đọc file, và giữ
  thêm ảnh cuối ngày. Khi đóng gói đã so dữ liệu VN30 mà phần dự báo đọc được từ file gốc và file lấy thưa: giống nhau ở cả
  10 phiên.
- Vì lấy thưa, tab Kiểm chứng hiện **ít ảnh VN30 hơn** bảng 7.4. Biểu đồ trong phiên của các mã VN30 có thể lệch nhẹ.

## 8. Phương pháp tính

| Chỉ số | Công thức |
|---|---|
| Giá giữa | `mid = (bid1 + ask1) / 2`, chỉ tính khi có cả hai bên |
| Spread (bps) | `(ask1 − bid1) / mid × 10.000` (1 bps = 0,01%) |
| Độ sâu mỗi bên | `Σ giá_i × khối lượng_i`, với i = 1..3 |
| Mất cân bằng | `(sâu mua − sâu bán) / (sâu mua + sâu bán)` |
| Chi phí (bps) | `abs(VWAP − mid) / mid × 10.000` |
| Chi phí (đồng) | `chi phí bps / 10.000 × giá trị khớp được` |

**Mô phỏng khớp lệnh.** Lệnh bán khớp với bên mua, lệnh mua khớp với bên bán, lần lượt từ mức giá tốt nhất. VWAP là giá khớp
bình quân. Mô hình không mua hay bán lẻ dưới 1 cổ phiếu và **không áp dụng lô giao dịch**. Nếu 3 mức giá không đủ, chi phí chỉ
tính trên phần khớp được và là cận dưới.

**Ví dụ.** HPG có mua 1 = 20.400 đ (540.000 cổ phiếu) và bán 1 = 20.450 đ, nên mid = 20.425 đ. Bán 1 tỷ đồng khớp được 49.019
cổ phiếu ở 20.400 đ, vậy chi phí là `(20.425 − 20.400) / 20.425 × 10.000 ≈ 12,2 bps`, tương đương khoảng 1,22 triệu đồng.

**Bước giá.** HOSE: 10 đ (dưới 10.000 đ), 50 đ (từ 10.000 đến dưới 50.000 đ), 100 đ (từ 50.000 đ). HNX và UPCOM: 100 đ. Nếu giá
mua và giá bán thuộc hai bậc khác nhau, số bước được đếm riêng trong từng bậc.

**Xếp nhóm, cảnh báo và so sánh**

| Nội dung | Quy tắc |
|---|---|
| Tốt / Trung bình / Rủi ro | Chia ba theo chi phí của các mã **trong phạm vi đang chọn**; mã không đủ chỗ luôn là Rủi ro. Đây là xếp hạng tương đối |
| Không đo được | Không có giá giữa, thường do sổ lệnh chỉ có một bên |
| Spread bất thường | Spread hiện tại cao hơn phân vị 90 của chính mã trong ngày đó; cần ít nhất 30 phút dữ liệu. Với ngày đã xong, phân vị tính trên cả ngày |
| Không đủ chỗ | 3 mức giá không hấp thụ hết lệnh đang chọn |
| Khóa thanh khoản | Bên đối ứng không có lệnh chờ |
| Vị trí so với thị trường | % số mã kém hơn, so với mã cùng sàn và mã cùng nhóm 1/5 giá trị khớp, **trong phạm vi đang chọn**; hai mã bằng nhau tính một nửa |
| Qua nhiều phiên | Spread và độ sâu: trung vị trong giờ khớp lệnh liên tục. Chi phí: lấy mẫu mỗi 15 phút rồi lấy trung vị. Độ dao động là độ lệch chuẩn giữa các phiên |

## 9. Dự báo khô thanh khoản

Tab Dự báo có hai phần và không huấn luyện khi mở trang: **dự báo từ dữ liệu mới nhất** (mục 9.3) và **kết quả kiểm tra**
đọc từ `results/forecast.json`. Hai lệnh dưới đây dùng mọi ngày có sổ lệnh, **kể cả phiên đang ghi dở**, để tính lại kết
quả kiểm tra:

```powershell
python -m src.analytics.forecast_replay   # ghi đè results/forecast.json (dashboard đọc file này)
python -m src.analytics.liquidity_ml      # in bảng đánh giá, ghi đè data_clean/ml_results.json
```

Với 9 phiên đầu, một lần đo phần tính toán trên Windows (16 nhân CPU) dùng **2,92 GB RAM** lúc cao nhất (Windows cấp
phát tới 4,00 GB) và mất 164 giây. Với 10 phiên, một lần chạy `forecast_replay` mất 204 giây và `liquidity_ml` mất 248
giây; chưa đo RAM. Chưa đo trên Linux.

- **Câu hỏi:** mã đang có sổ lệnh hai phía có bị khô thanh khoản sau 15 phút không?
- **Nhãn khô:** sau 15 phút (chấp nhận lệch tối đa 3 phút), spread vượt P90, hoặc độ sâu dưới P10 của chính mã, hoặc sổ lệnh chỉ
  còn một phía. P90 và P10 chỉ tính từ các ngày huấn luyện.
- **"Hai phía" không có nghĩa là "bình thường".** Một mã có thể đã vượt ngưỡng khô ngay lúc dự báo.
- **Đặc trưng:** spread, độ sâu, mất cân bằng, mức so với gần đây và so với ngưỡng riêng của mã, giờ trong phiên, sàn. Các đặc trưng
  này không dùng dữ liệu sau thời điểm dự báo.
- **Mô hình:** hồi quy logistic và Gradient Boosting, học chung cho cả ba sàn.
- **Baseline:** mã đang kém nhất so với ngưỡng riêng của nó thì 15 phút sau vẫn kém.
- **Đánh giá walk-forward:** chỉ học các ngày trước ngày kiểm tra, không xáo trộn. Precision@5 là tỷ lệ đúng trong 5 mã có điểm
  cao nhất ở mỗi phút. Lift bằng Precision@5 chia cho tỷ lệ khô chung.

Đánh giá dùng **10 phiên** (16/11–30/11). Phiên đầu chỉ dùng để học, nên có 9 ngày kiểm tra.

**Kết quả gộp** của 9 ngày kiểm tra (1.699.584 dòng, 37,9% có nhãn khô):

| Mô hình | AUC-PR | Precision@5 | Lift |
|---|---:|---:|---:|
| **Baseline** | **0,844** | **96,3%** | **2,54** |
| Gradient Boosting | 0,812 | 93,9% | 2,48 |
| Hồi quy logistic | 0,618 | 91,2% | 2,41 |

**Tính gộp, chưa mô hình nào hơn baseline.** Nếu tính từng ngày, Gradient Boosting có AUC-PR cao hơn baseline ở 7/9 ngày và
Precision@5 cao hơn ở 3/9 ngày. Nếu xếp hạng riêng trên HOSE, Precision@5 của Gradient Boosting là 90,3%, của baseline là
89,4%; ở HNX và UPCOM, baseline cao hơn. Kết quả này chưa đủ để kết luận mô hình tốt hơn. Để giảm rủi ro quá khớp, dự án chia dữ liệu theo ngày, so với
baseline và báo cáo mọi ngày kiểm tra. Các dòng gần nhau có tương quan, nên số dòng lớn không có nghĩa là có nhiều quan sát độc lập.

### 9.1. Xem lại dự báo theo ngày

Người xem chọn một ngày từ 17/11 đến 30/11 (trừ các ngày không có dữ liệu), một trong bốn giờ **10:00, 11:00, 13:30, 14:00**
và một trong ba cách dự báo. Dashboard hiện 5 mã có điểm cao nhất của mỗi sàn, trạng thái lúc dự báo và kết quả thật khoảng 15
phút sau. Đây là **xem lại quá khứ**, không phải dự báo cho ngày đang xem.

- Mô hình và ngưỡng chỉ học từ **các ngày trước** ngày được chọn. Vì vậy không có ngày 16/11, và ngày 17/11 kém tin cậy vì chỉ
  học từ một ngày.
- Điểm dự báo chỉ dùng dữ liệu tới thời điểm được chọn (dòng mới nhất của mỗi mã trong 2 phút gần nhất). Có test xác nhận thay đổi
  giá trị dữ liệu sau thời điểm đó không làm đổi danh sách.
- Mã chưa biết kết quả **vẫn nằm trong danh sách** và được ghi "Chưa rõ".
- Bốn giờ được chọn trước, giống nhau cho mọi ngày. Sàn có dưới 10 mã đủ điều kiện thì không xếp hạng.
- Mã có dưới 20 phút dữ liệu **tính trên cả ngày** bị loại. Đây là bước lọc khi xem lại, chưa thể biết trước vào lúc dự báo trực tiếp.

Kết quả cộng của 108 danh sách (9 ngày × 4 giờ × 3 sàn), mỗi cách dự báo chọn 540 lượt mã:

| Cách dự báo | Dự báo đúng | Đã khô ngay lúc dự báo |
|---|---:|---:|
| Baseline | 507/540 (93,9%) | 540/540 (100%) |
| Gradient Boosting | 509/540 (94,3%) | 532/540 (98,5%) |
| Hồi quy logistic | 489/540 (90,6%) | 522/540 (96,7%) |

Gradient Boosting chỉ đúng nhiều hơn baseline 2 lượt ở bốn giờ xem lại. Kết luận vẫn dựa vào bảng kết quả gộp ở trên.

**Gần như mọi mã được chọn đã khô sẵn.** Vì vậy tỷ lệ đúng cao chủ yếu cho thấy tình trạng khô thường kéo dài, **không chứng minh
mô hình cảnh báo sớm được một mã đang bình thường sắp khô**. Một mã có thể được chọn nhiều lần, nên 540 lượt không độc lập với nhau.

### 9.2. Nút "Chạy dự báo"

Nút này huấn luyện lại và chỉ hiện kết quả trong cửa sổ đang mở, **không ghi đè** `results/forecast.json`. Mặc định nút chỉ hiện trên
Windows. Trên Linux (VPS, Streamlit Cloud), nút được ẩn để tránh hết RAM. Nếu cần đổi, đặt biến môi trường `NA01_ALLOW_TRAIN` trước khi
chạy dashboard: `1` để hiện, `0` để ẩn. Không bật nút này trên VPS 2 GB.

### 9.3. Dự báo từ dữ liệu mới nhất

`results/live_model.json` lưu hồi quy logistic và ngưỡng riêng từng mã, học từ **9 phiên 16/11–27/11** trước khi có phiên 30/11.
Phần đánh giá trong `results/forecast.json` dùng **10 phiên**, còn mô hình này **được giữ nguyên, không học từ 30/11**, để
phiên 30/11 luôn là dữ liệu mới đối với phần dự báo trực tiếp. Dashboard dùng mô hình này để chấm điểm sổ lệnh của phiên mới nhất **sau** các phiên đã học. Mô hình không
học từ phiên đang được dự báo. Cách dự báo là logistic hoặc baseline; Gradient Boosting chỉ có ở phần kiểm tra.

```powershell
python -m src.analytics.forecast_live     # học lại, ghi đè results/live_model.json
```

**Lưu ý:** lệnh trên học mọi phiên có trong `results/forecast.json`. Với file hiện tại, lệnh sẽ học cả 30/11. Khi đó mô hình không
còn giống bản đã dùng để dự báo ngày 30/11, và dashboard chỉ dự báo tiếp khi có phiên sau 30/11. Không cần chạy lệnh này để xem
sản phẩm.

- **Cập nhật:** bật "Tự cập nhật 30 giây" khi bộ ghi đang chạy. Dashboard chỉ đọc phần mới ghi và chỉ dùng các phút đã kết thúc,
  nên danh sách đổi khoảng mỗi phút. Khi bộ ghi không chạy (ví dụ bản web chỉ có dữ liệu
  đã lưu), phần này hiện lần dự báo cuối của phiên 30/11 và ghi rõ **không phải dự báo cho hiện tại**. Nếu không có phiên nào sau
  các phiên đã học, phần này báo chưa thể dự báo.
- **Điều kiện:** mỗi mã cần ít nhất 20 phút dữ liệu **tính tới lúc dự báo**, sổ lệnh hai phía và ngưỡng đã học. Chỉ dự báo khi 15 phút
  sau vẫn trong giờ khớp lệnh liên tục. Khi dự báo cũ hơn 3 phút, dashboard ghi rõ đó không phải dự báo cho hiện tại.
- **Đối chiếu:** dashboard dùng mô hình chấm lại thời điểm cách phút mới nhất ít nhất 18 phút (15 phút và 3 phút dung sai), chỉ với dữ
  liệu tới lúc đó, rồi so với kết quả thật. Các danh sách không được lưu lại khi dự báo. Một lần đối chiếu chỉ là ví dụ.
- **Điểm logistic** chỉ dùng để xếp hạng, chưa được kiểm tra như một xác suất. Nhiều mã được chọn có thể đã khô sẵn, nên giới hạn nêu ở
  mục 9.1 vẫn áp dụng.

## 10. Kiểm thử và kiểm chứng

```powershell
python -m pytest -q                                  # kết quả mong đợi: 85 passed
python -m src.analytics.sanity                       # ngày mới nhất
python -m src.analytics.sanity --day 2026-11-25      # một ngày cụ thể
```

Kiểm thử tự động dùng dữ liệu giả lập, không cần khóa SSI và không cần gói dữ liệu. `sanity` soát 7 bất biến trên ảnh mới nhất của
một ngày:

1. Giá mua 1 thấp hơn giá bán 1 khi sổ lệnh có hai phía.
2. Spread là số nguyên bước giá và ít nhất 1 bước.
3. Giá mua giảm dần, giá bán tăng dần theo mức.
4. Mọi mức giá nằm trong khoảng sàn–trần.
5. Mất cân bằng nằm trong khoảng −1 đến 1.
6. Chi phí không giảm khi lệnh lớn hơn.
7. Chi phí bán không nhỏ hơn nửa spread.

**Kết quả:** 9/10 phiên đạt 7/7. Phiên **17/11 đạt 6/7** vì lỗi đơn vị giá ở DKC và HHN. Lỗi trong code đã được sửa, còn dữ liệu thô
được giữ nguyên, nên `sanity --day 2026-11-17` **vẫn báo không đạt**.

## 11. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `streamlit` không được nhận diện | Dùng `python -m streamlit run src/app/dashboard.py` |
| `No module named 'src'` | Chạy lệnh từ thư mục gốc của dự án, nơi có thư mục `src/` |
| Dashboard báo chưa có sổ lệnh | Kiểm tra `data_raw/` nằm ngang hàng với `src/`, không bị lồng thêm một thư mục |
| `Port 8501 is not available` | Tắt dashboard cũ hoặc thêm `--server.port 8503` |
| Đã sửa code nhưng giao diện chưa đổi | Bấm `Ctrl+C` rồi chạy lại dashboard |
| Thiết bị khác không mở được `localhost` | `localhost` chỉ dùng trên máy đang chạy. Thiết bị cùng mạng dùng Network URL mà Streamlit in ra; tường lửa có thể chặn |
| Tab Dự báo báo chưa có kết quả tính sẵn | Kiểm tra `results/forecast.json` nằm trong thư mục dự án, hoặc chạy `python -m src.analytics.forecast_replay` |
| `Thiếu [...] trong file .env` | Điền `SSI_API_KEY` và `SSI_API_SECRET` (mục 4.1) |
| `Server refused a subscribe request` | Dùng chế độ mặc định `board`. Nếu đã đặt `SSI_SUBSCRIBE_MODE`, hãy xóa biến đó rồi chạy lại bộ ghi |
| `Không nhận được tin nào` | Bộ ghi tự đăng ký lại sau 120 giây và kết nối lại sau 300 giây không có tin; nếu chưa có tin nào từ đầu phiên thì kết nối lại ngay ở lần kiểm tra. Nếu vẫn lỗi, kiểm tra mạng, khóa API và ngày nghỉ của thị trường |
| Không có giá tham chiếu | Chờ bộ ghi thử lại, hoặc dùng `python -m src.ssi_api.master --day <ngày>` |

## 12. Giới hạn đã biết

- **Chỉ thấy 3 mức giá.** Chi phí của lệnh không đủ chỗ là cận dưới. "Không đủ chỗ" không có nghĩa là không bán được.
- **Chỉ có 10 phiên**, trong đó nhiều phiên chưa trọn vẹn (bảng 7.4). Dự án chỉ có sổ lệnh từ khi bộ ghi chạy, không bù được các
  phiên trước đó.
- **Số mã UPCOM mỗi ngày khác nhau**, nên không so trực tiếp số liệu gộp ba sàn giữa các ngày.
- **Đăng ký theo sàn (từ 27/11):** mã không có thay đổi sổ lệnh có thể không xuất hiện. Cách đăng ký này khác các phiên trước.
- **Lỗi đơn vị giá trong dữ liệu cũ:** ở 9 phiên 16/11–27/11, 449/2.321.690 dòng (0,019%) là dòng của DKC và HHN bị ghi 100 đ
  thành 100.000 đ, gồm 447 dòng ngày
  17/11 và 2 dòng ở ngày 20/11, 25/11. Các dòng này đều là sổ lệnh một phía nên không được dùng để tính spread và chi phí. Không
  dùng độ sâu của DKC và HHN trong ngày 17/11. Ở ảnh toàn thị trường ngày 30/11, không có dòng nào có giá mua hoặc bán cao hơn 2
  lần giá trần.
- **Kết quả kiểm tra và mô hình học sẵn không tự học thêm** khi có phiên mới. Kết quả kiểm tra được cập nhật bằng
  `forecast_replay`; mô hình dự báo trực tiếp được cập nhật bằng `forecast_live` (đọc lưu ý ở mục 9.3 trước khi chạy). Dự báo từ dữ liệu mới nhất chỉ chấm điểm dữ liệu mới bằng mô hình đã học.
- **Chưa tính** phí giao dịch, thuế, lô giao dịch và phản ứng của thị trường trước lệnh lớn.
- **Chưa biết lịch nghỉ lễ** và chưa tự tải lại danh sách mã trong phiên.
- **Không nên dùng để** dự báo giá, tự động ra quyết định mua bán, hoặc coi chi phí ước tính là giá khớp chắc chắn.

## 13. Bảo mật

- Khóa SSI chỉ đặt trong `.env` trên máy cá nhân. `.env` đã có trong `.gitignore` và **không nằm trong gói nộp**.
- Không đưa khóa, OTP, địa chỉ IP hay thông tin tài khoản vào mã nguồn, ảnh, báo cáo hoặc video. Nếu khóa từng bị lộ, hãy thu hồi và
  tạo khóa mới; chỉ xóa khỏi file là chưa đủ.
- `.gitignore` trong gói mã nguồn bỏ qua `data_raw/` và `data_clean/`. Kho GitHub của dự án dùng `.gitignore` riêng để lưu bản dữ
  liệu đã lấy thưa. Trước khi chia sẻ dữ liệu công khai, hãy kiểm tra điều khoản sử dụng
  dữ liệu của SSI.
