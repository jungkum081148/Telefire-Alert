"""
รับสถานะจากวงจร Proteus (COMPIM -> VSPE -> ไพธอน) แล้วส่งแจ้งเตือนเข้า Telegram (เวอร์ชัน 2)

ติดตั้ง:   pip install pyserial requests
รัน:       python fire_alarm_telegram_v2.py --port COM2 --baud 9600
ทดสอบ Telegram อย่างเดียว (ไม่ต้องใช้พอร์ต):
           python fire_alarm_telegram_v2.py --test-telegram

ที่เพิ่มจากเวอร์ชันแรก
  - แสดงทุกบรรทัดที่รับจากพอร์ต (เห็นทันทีว่าข้อมูลมาถึงไหม)
  - แสดงรายชื่อพอร์ต COM ที่มีในเครื่อง ถ้าเปิดพอร์ตไม่ได้
  - ส่ง Telegram ซ้ำอัตโนมัติถ้าล้มเหลว และบอกสาเหตุให้ชัด
  - ส่งซ้ำได้ทุกครั้งที่สถานะเปลี่ยน (ไม่ติดช่วงหน่วงเวลาแบบเดิม)
"""

import argparse
import os
import sys
import time

import requests
import serial  # pyserial
from serial.tools import list_ports

# ====== ตั้งค่า (แก้ตรงนี้ หรือใช้ environment variable) ======
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "ใส่โทเคนจาก BotFather")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "ใส่ Chat ID ของคุณ")

DEFAULT_PORT = "COM2"   # ฝั่งที่ "ไพธอน" เปิด (ฝั่ง COMPIM ใช้ COM1)
DEFAULT_BAUD = 9600     # ต้องตรงกับ Serial.begin(...) ใน Arduino

MSG_START = "ระบบตรวจจับไฟไหม้พร้อมใช้งาน"
MSG_FIRE = "🔥 ไฟไหม้! โปรดตรวจสอบ"
MSG_NORMAL = "✅ สถานะกลับเป็นปกติ"

SEND_RETRIES = 3
# =============================================================


def send_telegram(text: str) -> bool:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for attempt in range(1, SEND_RETRIES + 1):
        try:
            r = requests.post(url, data={"chat_id": CHAT_ID, "text": text}, timeout=10)
            if r.status_code == 200:
                print(f"[Telegram] ส่งแล้ว: {text}")
                return True
            print(f"[Telegram] ส่งไม่สำเร็จ ({r.status_code}): {r.text}")
            if r.status_code in (400, 401, 403, 404):
                print("  -> โทเคน/Chat ID ผิด หรือยังไม่ได้กด Start กับบอท (ลองซ้ำก็ไม่หาย)")
                return False
        except requests.RequestException as e:
            print(f"[Telegram] เชื่อมต่อไม่ได้ (ครั้งที่ {attempt}/{SEND_RETRIES}): {e}")
        time.sleep(1.5)
    return False


def parse_state(line: str):
    """คืน 'FIRE', 'NORMAL' หรือ None ถ้าบรรทัดนี้ไม่ใช่สถานะ"""
    text = line.strip().upper()
    if not text:
        return None
    if text == "FIRE" or text.endswith("STATE: FIRE"):
        return "FIRE"
    if text == "NORMAL" or text.endswith("STATE: NORMAL"):
        return "NORMAL"
    return None


def check_config() -> bool:
    if "ใส่" in BOT_TOKEN or "ใส่" in CHAT_ID:
        print("ยังไม่ได้ตั้งค่า BOT_TOKEN / CHAT_ID")
        print("แก้ในไฟล์นี้ หรือตั้ง environment variable TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID")
        return False
    return True


def open_port(port: str, baud: int):
    try:
        return serial.Serial(port, baud, timeout=1)
    except serial.SerialException as e:
        print(f"เปิดพอร์ต {port} ไม่ได้: {e}")
        ports = [p.device for p in list_ports.comports()]
        print("พอร์ตที่เครื่องเห็นตอนนี้:", ", ".join(ports) if ports else "(ไม่มีเลย)")
        print("เช็กว่า: VSPE เป็นแบบ Pair และกด Start แล้ว / ชื่อพอร์ตถูก / "
              "ไม่มีโปรแกรมอื่นเปิดพอร์ตนี้ค้างอยู่")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=DEFAULT_PORT)
    ap.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    ap.add_argument("--test-telegram", action="store_true",
                    help="ส่งข้อความทดสอบเข้า Telegram แล้วจบ")
    args = ap.parse_args()

    if not check_config():
        sys.exit(1)

    if args.test_telegram:
        ok = send_telegram("ทดสอบ: ไพธอนส่งข้อความเข้า Telegram ได้")
        sys.exit(0 if ok else 1)

    ser = open_port(args.port, args.baud)
    if ser is None:
        sys.exit(1)

    print(f"กำลังฟังที่ {args.port} @ {args.baud} baud (กด Ctrl+C เพื่อหยุด)")
    send_telegram(MSG_START)

    last_state = None
    last_rx_time = time.time()
    warned_silent = False

    try:
        while True:
            raw = ser.readline()

            if not raw:
                # เงียบนานเกิน 20 วินาที -> เตือนให้ไปเช็ก Proteus/COMPIM
                if not warned_silent and time.time() - last_rx_time > 20:
                    print("(ยังไม่มีข้อมูลเข้ามาเลย: เช็กว่ากด Play ใน Proteus แล้ว "
                          "และ P1 ใช้ COM1 / ไม่มีป้าย ERROR)")
                    warned_silent = True
                continue

            last_rx_time = time.time()
            warned_silent = False
            line = raw.decode("utf-8", errors="ignore")
            print("รับ:", repr(line))

            state = parse_state(line)
            if state is None or state == last_state:
                continue

            print(f"สถานะเปลี่ยน: {last_state} -> {state}")
            ok = send_telegram(MSG_FIRE if state == "FIRE" else MSG_NORMAL)
            if ok:
                last_state = state
            # ถ้าส่งไม่สำเร็จ ไม่บันทึกสถานะ เพื่อให้ลองส่งใหม่เมื่อรับข้อความถัดไป

    except KeyboardInterrupt:
        print("\nหยุดการทำงาน")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
