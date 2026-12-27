# ✨ SnapNoCap Photo Booth (Raspberry Pi 3 + Sony ZV-E10)

ระบบตู้ **Photo Booth** สำหรับ **Raspberry Pi 3 (RAM 1 GB)** และ **Windows** เชื่อมต่อกล้อง **Sony ZV-E10** ผ่านสาย USB-C เส้นเดียว มาพร้อมหน้าจอ **SnapNoCap Kiosk UI ครบ 6 หน้าจอ** (ฟอนต์ `Prompt` ออฟไลน์ 100%, สเกล `1024×600` คงสัดส่วนเต็มจอ) และชุด **กรอบดิจิตัล 10 แบบ ความละเอียด 300 DPI**

---

## 🌟 ฟีเจอร์หลัก
1. **SnapNoCap Kiosk UI ครบ 6 หน้าจอ**:
   - **หน้า 1 (เริ่มต้น)**: หน้าต้อนรับสไตล์ตาราง Gingham + แถบ Photo Strip + ปุ่ม **`แตะเพื่อเริ่มถ่าย`**
   - **หน้า 2 (เลือกฟิลเตอร์)**: Live View สดจากกล้อง + ฟิลเตอร์ 6 แบบ (`ต้นฉบับ`, `นวลใส`, `อุ่น`, `เย็น`, `ฟิล์ม`, `ขาวดำ`)
   - **หน้า 3 (ถ่าย 10 รูป)**: ล็อกฟิลเตอร์ทันทีหลังกด **`เริ่มถ่าย`** (Backend บังคับ `HTTP 409`) นับถอยหลัง **10 วินาที × 10 รูป** พร้อมวงแหวน SVG + เสียง Beep/Shutter + แฟลชหน้าจอ + บันทึกเฟรม Live View เบื้องหลัง
   - **หน้า 4 (เลือกกรอบและรูป)**: คัดเลือกรูปที่ชอบจากทั้ง 10 รูป + แถบเลือก **กรอบดิจิตัล 10 แบบ (300 DPI)** แบ่งหน้าทีละ 5 กรอบ (`หน้า 1 จาก 2` / `หน้า 2 จาก 2`) พร้อมพรีวิวกรอบจริงแบบเรียลไทม์
   - **หน้า 5 (ย้อนดูตอนถ่าย)**: เล่น **BTS GIF ความเร็ว 1.4x** ที่บันทึกช่วงกำลังโพสท่าก่อนตัดเข้าหน้า QR อัตโนมัติ
   - **หน้า 6 (สแกนรับรูปดิจิทัล)**: แสดงรูปกรอบสำเร็จรูป + **QR Code** + ปุ่ม **`เสร็จสิ้น`** และนับถอยหลังกลับหน้าแรกอัตโนมัติ **60 วินาที**
2. **โหมดผู้ดูแล (Operator Lighting & Fullscreen / `ESC`)**:
   - กด **`⚙️ ตั้งค่าแสง`** เพื่อปรับ **Brightness**, **Exposure (เปิดเงามืด)**, **Contrast**, **Saturation**, **Warmth**, และ **🪞 กลับด้านภาพ Live View (Mirror)** พร้อม Preset ด่วน (`ห้องมืด`, `คมชัดเข้ม`, `ค่าเริ่มต้น`) โดยทำงานก่อนชั้นฟิลเตอร์และบันทึกลง `data/camera_adjustments.json`
   - กด **`⛶ เต็มหน้าจอ`** เพื่อซ่อนแถบผู้ดูแลทั้งหมดให้ลูกค้าเห็นเฉพาะ UI ใช้งานจริง และกด **`ESC`** เมื่อต้องการออกจากเต็มจอเพื่อกลับมาตั้งค่ากล้อง
3. **เก็บรูปในเครื่องเสมอ + Cloud Upload / Local Wi-Fi Fallback**:
   - เก็บไฟล์ครบลง `data/sessions/<session_id>/` (รูปกรอบ, BTS GIF 1.4x, รูปเดี่ยว 10 รูป, ตัวเลือกเก็บไฟล์ดิบ `raw/`, และ QR Code)
   - รองรับอัปโหลดขึ้น **Cloudflare R2 / AWS S3 / Supabase S3** เพื่อให้ลูกค้าสแกนผ่าน 4G/5G ได้ และสลับกลับเป็น **Local Wi-Fi Server** อัตโนมัติเมื่อออฟไลน์

---

## 🖼️ ชุดกรอบดิจิตัล 10 แบบ (300 DPI • ช่องโปร่งใสจริง `alpha = 0`)
ติดตั้งพร้อมใช้งานแล้วใน `app/web/static/frames/` (และไฟล์ต้นฉบับใน `photobooth_frames_final/`):
1. `01_christmas_2x6.png` — คริสต์มาส 2×6 (4 รูป)
2. `02_winter_4x6.png` — วินเทอร์กระดาษยับ 4×6 (4 รูป, ช่องหัวใจ 1 ช่อง)
3. `03_newyear_2x6.png` — ปีใหม่ทรงเมฆ + ปีก `"Cheers to 2027"` 2×6 (4 รูป)
4. `04_nye_plaid_4x6.png` — New Year's Eve ลายสก็อตกรมท่า + กรอบหัวใจทอง 4×6 (4 รูป)
5. `05_pink_4x6.png` — ชมพูหวานลายทาง 4×6 (4 รูป)
6. `06_maroon_3_2x6.png` — แดงเบอร์กันดีเรียบหรู 2×6 (3 รูป)
7. `07_black_4_2x6.png` — คลาสสิกดำเส้นคั่นบาง 2×6 (4 รูป)
8. `08_holiday_2x6.png` — Holiday พื้นเกือบดำ + จุดขอบ 2×6 (4 รูป)
9. `09_duo_2_2x6.png` — Duo ขาวมินิมอล 2×6 (2 รูป)
10. `10_grid_6_4x6.png` — กริดขาว 4×6 (6 รูป ระยะห่างเท่ากันเป๊ะ)

> สามารถสร้างกรอบใหม่หรือรันตรวจสอบสเปก (`600×1800` / `1200×1800` @ 300 DPI + `alpha = 0`) ได้ด้วย:
> ```powershell
> python scripts/build_photobooth_frames.py --phase all --install-app
> ```

---

## 📷 การตั้งค่ากล้อง Sony ZV-E10 (เมนูภาษาไทยตรงรุ่น)

รองรับทั้ง **2 โหมด** ผ่านสาย USB-C เส้นเดียว:

### โหมดที่ 1: การสตรีมผ่าน USB (`USB Streaming`) — ใช้ได้ทั้ง Windows และ Raspberry Pi 3 (30fps ลื่นสุด)
1. **ถอดสาย USB-C ออกจากกล้องก่อน**
2. กดปุ่มสลับโหมดด้านบนกล้องเป็น **วิดีโอ (Movie)**
3. กด `MENU` → แท็บ **ตั้งค่ากล้อง 2** (ไอคอนกล้องสีม่วงเลข `2`) → **การสตรีมผ่าน USB** (`USB Streaming`)
4. **เสียบสาย USB-C เข้าคอมหรือ Raspberry Pi 3** (ระบบจะล็อกเลือก `ZV-E10` อัตโนมัติและตัด OBS/Virtual Camera ออก)

### โหมดที่ 2: รีโมท PC (`PC Remote` / `gphoto2`) — สำหรับ Raspberry Pi 3 เพื่อถ่ายภาพนิ่งเต็ม 24MP
1. กด `MENU` → แท็บ **เครือข่าย** (ลูกโลกสีเขียว) → **ฟังก์ชัน Ctrl w/ สมาร์ทโฟน** → **ปิด**
2. แท็บ **เครือข่าย** → **ฟังก์ชันรีโมท PC** (`PC Remote Function`):
   - **รีโมท PC** → **เปิด**
   - **วิธีการเชื่อมต่อรีโมท PC** → **USB**
   - **ปลายทางการบันทึกภาพนิ่ง** → **PC เท่านั้น** หรือ **PC+กล้อง**
3. แท็บ **ตั้งค่า** (กระเป๋าเหลือง):
   - **การเชื่อมต่อ USB** → **อัตโนมัติ** (`Auto`)
   - **แหล่งจ่ายไฟ USB** → **เปิด** | **อุณหภูมิปิดเครื่องอัตโนมัติ** → **สูง** | **เวลาเริ่มต้นประหยัดพลังงาน** → **30 นาที**

---

## 💻 วิธีรันบนเครื่องตัวเอง (Quick Start สำหรับเพื่อน / Local Setup)

> **สิ่งที่ต้องมีในเครื่อง**: [Python 3.10+](https://www.python.org/downloads/) และ [Git](https://git-scm.com/) *(ไม่ต้องมีกล้อง Sony ZV-E10 ก็รันเล่นได้เลย ระบบจะใช้กล้องเว็บแคมของโน้ตบุ๊ก หรือโหมดจำลองให้อัตโนมัติ)*

### สำหรับ Windows (PowerShell)
```powershell
# 1. โคลนโปรเจกต์ลงเครื่อง
git clone <URL_GITHUB_REPO_ของคุณ>
cd <ชื่อโฟลเดอร์โปรเจกต์>

# 2. สร้าง Virtual Environment และติดตั้งแพ็กเกจ (ทำครั้งเดียว)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. รันแอปแบบ Native Desktop UI (PyQt5 — แนะนำสำหรับ Raspberry Pi 3, ลื่นและประหยัด RAM สุด!)
.\.venv\Scripts\python.exe run_desktop.py

# หรือรันแบบ Web Browser Mode (เปิดใน Chrome ที่ http://127.0.0.1:8000)
.\.venv\Scripts\python.exe run.py
```

### สำหรับ macOS / Linux
```bash
# 1. โคลนโปรเจกต์ลงเครื่อง
git clone <URL_GITHUB_REPO_ของคุณ>
cd <ชื่อโฟลเดอร์โปรเจกต์>

# 2. สร้าง Virtual Environment และติดตั้งแพ็กเกจ (ทำครั้งเดียว)
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 3. รันเซิร์ฟเวอร์ Photo Booth
python run.py
```

### 4. เปิดใช้งานบนเบราว์เซอร์
- เปิด Chrome / Edge แล้วไปที่: **`http://127.0.0.1:8000`**
- **เข้าโหมดลูกค้าเต็มหน้าจอ**: กดปุ่ม **`⛶ เต็มหน้าจอ`** มุมขวาบน (กด **`ESC`** เมื่อต้องการออกมาปรับ **`⚙️ ตั้งค่าแสง`** หรือเปลี่ยนกล้อง)
- **สลับกล้อง / กลับด้านกระจกเงา**: เลือกกล้องจากช่องมุมขวาบน และติ๊กเปิด/ปิด **🪞 Mirror** ใน **`⚙️ ตั้งค่าแสง`** ได้ทันที

### 💡 ทริกสำหรับลองเล่นเร็วๆ (ไม่ต้องรอนับ 10 วิ × 10 รูป)
สามารถลดเวลานับถอยหลังหรือสลับเป็นโหมดกล้องจำลองชั่วคราวก่อนรันได้:
```powershell
# Windows (PowerShell): นับถอยหลังรูปละ 2 วิ
$env:PHOTOBOOTH_COUNTDOWN_SECONDS="2"
.\.venv\Scripts\python.exe run.py

# ถ้าอยากเทสแบบไม่ใช้กล้องจริงเลย (โหมด Mock):
$env:PHOTOBOOTH_CAMERA_MODE="mock"
$env:PHOTOBOOTH_COUNTDOWN_SECONDS="2"
.\.venv\Scripts\python.exe run.py
```
```bash
# macOS / Linux: นับถอยหลังรูปละ 2 วิ
PHOTOBOOTH_COUNTDOWN_SECONDS=2 python run.py
```

> **หมายเหตุเรื่อง QR Code บน Local**: หากอยากสแกน QR Code จากมือถือให้โหลดรูปได้ มือถือต้องต่อ **Wi-Fi วงเดียวกัน** กับคอมที่รันเซิร์ฟเวอร์ (หรือคลิกลิงก์ใต้ QR บนหน้าเว็บเพื่อเปิดดูหน้าดาวน์โหลดบนคอมได้เลยครับ)

---

## 🍓 วิธีติดตั้งและรันบน Raspberry Pi 3

```bash
git clone <YOUR_GITHUB_REPO_URL> ~/Desktop/SnapNoCap
cd ~/Desktop/SnapNoCap
chmod +x scripts/setup_pi.sh scripts/start_kiosk.sh
bash scripts/setup_pi.sh
```

หลังติดตั้งเสร็จ (`photobooth.service` จะรันอัตโนมัติทุกครั้งที่เปิดเครื่อง Pi):
```bash
bash scripts/start_kiosk.sh
```

---

## ☁️ การตั้งค่า Cloud Upload (ตัวเลือกเสริมสำหรับสแกนผ่าน 4G/5G)
1. คัดลอก `.env.example` เป็น `.env` (ไฟล์ `.env` ถูกใส่ใน `.gitignore` แล้ว จะไม่ถูกอัปขึ้น GitHub)
2. กรอกคีย์ของ **Cloudflare R2** / AWS S3 / Supabase S3 และตั้ง `CLOUD_PROVIDER=s3`
3. หากหน้างานไม่มีเน็ต ระบบจะ Fallback ไปใช้ **Local Wi-Fi URL** อัตโนมัติ

---

## 🧪 รันชุดทดสอบอัตโนมัติ

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
