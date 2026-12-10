// ===== ระบบตรวจจับไฟไหม้ - Arduino UNO R3 (เวอร์ชัน 4) =====
// ส่งสถานะออก Serial เป็นข้อความสะอาดๆ ("FIRE" / "NORMAL") เมื่อสถานะเปลี่ยน
// -> ต่อ COMPIM ใน Proteus -> VSPE -> โปรแกรมไพธอน -> Telegram
//
// การต่อสาย
//   LCD LM016L : RS=D2, E=D3, D4=D4, D5=D5, D6=D6, D7=D7 (RW, VSS, VEE = GND, VDD = 5V)
//   Flame OUT  : A0
//   LED แดง    : D8  (ผ่านตัวต้านทาน 220 ohm ลง GND)
//   LED เขียว  : D9  (ผ่านตัวต้านทาน 220 ohm ลง GND)
//   Buzzer     : D10 (ขาลบลง GND)
//   ESP8266    : UNO RX = D11, UNO TX = D12   (ใช้เมื่อมีบอร์ดจริง)
//   ปุ่มทดสอบ  : ขาหนึ่งต่อ D13 อีกขาต่อ GND
//   COMPIM     : RXD -> TX (ขา 1) ของ Arduino, TXD -> RX (ขา 0) ของ Arduino

#include <LiquidCrystal.h>
#include <SoftwareSerial.h>

LiquidCrystal lcd(2, 3, 4, 5, 6, 7);   // RS, E, D4, D5, D6, D7
SoftwareSerial espSerial(11, 12);      // RX, TX

const int flamePin   = A0;
const int ledRed     = 8;
const int ledGreen   = 9;
const int buzzer     = 10;
const int testButton = 13;

// ---------- ค่าที่ปรับได้ ----------
// true  = ให้ Flame Sensor ตรวจจับด้วย (ทำงานร่วมกับปุ่มทดสอบ)
// false = ใช้ปุ่มทดสอบอย่างเดียว
const bool USE_FLAME_SENSOR = false;

const int  threshold = 500;
const int  margin    = 50;
const bool FLAME_LOW_WHEN_FIRE = false;   // ถ้ากลับด้านให้สลับค่า

// true = พิมพ์ค่า Flame value ออก Serial ทุกรอบ (ใช้ดูค่าตอนปรับ threshold)
// ตอนใช้กับไพธอนปล่อยเป็น false จะสะอาดกว่า (ไพธอนข้ามบรรทัดพวกนี้ได้อยู่แล้ว)
const bool DEBUG_PRINT = false;
// ------------------------------------

bool fireState  = false;
bool sensorFire = false;

void showNormal() {
  lcd.setCursor(0, 0);
  lcd.print("Normal          ");
  lcd.setCursor(0, 1);
  lcd.print("No fire detected");
  digitalWrite(ledRed, LOW);
  digitalWrite(ledGreen, HIGH);
  digitalWrite(buzzer, LOW);
}

void showFire() {
  lcd.setCursor(0, 0);
  lcd.print("Fire Detected!  ");
  lcd.setCursor(0, 1);
  lcd.print("Please check!   ");
  digitalWrite(ledRed, HIGH);
  digitalWrite(ledGreen, LOW);
  digitalWrite(buzzer, HIGH);
}

void setup() {
  Serial.begin(9600);       // ไป COMPIM / ไพธอน
  espSerial.begin(9600);    // ไป ESP8266 (ถ้ามี)

  pinMode(ledRed, OUTPUT);
  pinMode(ledGreen, OUTPUT);
  pinMode(buzzer, OUTPUT);
  pinMode(testButton, INPUT_PULLUP);

  lcd.begin(16, 2);
  lcd.setCursor(0, 0);
  lcd.print("System Ready    ");
  lcd.setCursor(0, 1);
  lcd.print("                ");
  delay(1500);

  showNormal();
  fireState = false;
  Serial.println("NORMAL");   // แจ้งสถานะเริ่มต้น
}

void loop() {
  // 1) ปุ่มทดสอบ: กด = LOW = เจอไฟ
  bool buttonFire = (digitalRead(testButton) == LOW);

  // 2) Flame Sensor (ใช้เมื่อเปิด USE_FLAME_SENSOR)
  int flameValue = analogRead(flamePin);
  if (USE_FLAME_SENSOR) {
    int level = FLAME_LOW_WHEN_FIRE ? (1023 - flameValue) : flameValue;
    int thr   = FLAME_LOW_WHEN_FIRE ? (1023 - threshold)  : threshold;
    if (level > thr + margin)      sensorFire = true;
    else if (level < thr - margin) sensorFire = false;
  } else {
    sensorFire = false;
  }

  bool newState = buttonFire || sensorFire;

  if (DEBUG_PRINT) {
    Serial.print("Flame value: ");
    Serial.print(flameValue);
    Serial.print("  Button: ");
    Serial.print(buttonFire ? "PRESSED" : "released");
    Serial.print("  State: ");
    Serial.println(newState ? "FIRE" : "NORMAL");
  }

  // ทำงานเฉพาะตอนสถานะเปลี่ยน
  if (newState != fireState) {
    fireState = newState;
    if (fireState) {
      showFire();
      Serial.println("FIRE");
      espSerial.println("FIRE");
    } else {
      showNormal();
      Serial.println("NORMAL");
      espSerial.println("NORMAL");
    }
  }

  delay(100);
}
