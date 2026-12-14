#include <SPI.h>
#include <RadioLib.h>
#include <U8g2lib.h>
#include "mbedtls/md.h"
#include "secret.h"

#define USE_OLED 1
#define USE_GSM  1   // SMS backup through a GSM module on Serial1. Set to 0 if no module is fitted.

// ---- Settings: must match the node sketch ----
const float    LORA_FREQ_MHZ = 928.0;
const float    LORA_BW_KHZ   = 125.0;
const uint8_t  LORA_SF       = 12;    // must match LORA_SPREADING_FACTOR in the node sketch
const uint8_t  LORA_CR       = 8;     // 4/8. In the node sketch this is LORA_CODINGRATE 4
const uint8_t  LORA_SYNC     = 0x12;
const uint16_t LORA_PREAMBLE = 8;
const unsigned long HEARTBEAT_MS = 5000;
// -----------------------------------------------

const int PIN_SCK = 9, PIN_MISO = 11, PIN_MOSI = 10;
const int PIN_NSS = 8, PIN_DIO1 = 14, PIN_RST = 12, PIN_BUSY = 13;
const int PIN_FEM_EN = 2;
const int PIN_VEXT = 36;
const int VEXT_ON_LEVEL = LOW;   // flip to HIGH if the OLED stays dark

#if USE_GSM
// ---- GSM backup settings ----
// Wiring: module TX -> GPIO4, module RX -> GPIO6, module GND -> hub GND.
// GPIO4 and GPIO6 are free on every V4 variant. Do not use GPIO5 or GPIO7 (radio front end)
// and avoid GPIO33-37 (used by the octal PSRAM on the R8 board).
const int           GSM_RX_PIN = 4;                 // ESP32 receives here  (module TX)
const int           GSM_TX_PIN = 6;                 // ESP32 sends from here (module RX)
const unsigned long GSM_BAUD   = 9600;              // SIM800L: 9600 (auto-baud). SIM7600/A7670: usually 115200
const unsigned long GSM_SMS_TIMEOUT_MS = 60000;     // how long to wait for the network to accept a message
const unsigned long GSM_STATUS_MS      = 30000;     // how often to read signal and registration
const size_t        SMS_MAX_TEXT       = 160;
// -----------------------------
#endif

SX1262 radio = new Module(PIN_NSS, PIN_DIO1, PIN_RST, PIN_BUSY);
U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, 21, 18, 17);

volatile bool rxFlag = false;
bool radioOk = false;
int radioErr = 0;
unsigned long lastBeat = 0, lastDraw = 0, pktCount = 0;

struct Seen { char node[21]; unsigned long seq; bool used; };
Seen seen[8];

struct NodeInfo { char id[21]; float cm; bool noEcho; bool fl; int rssi; unsigned long last; bool used; };
NodeInfo nodes[4];

void IRAM_ATTR onRx() { rxFlag = true; }

String macOf(const String& msg) {
  unsigned char out[32];
  mbedtls_md_context_t ctx;
  mbedtls_md_init(&ctx);
  mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 1);
  mbedtls_md_hmac_starts(&ctx, (const unsigned char*)SHARED_SECRET, strlen(SHARED_SECRET));
  mbedtls_md_hmac_update(&ctx, (const unsigned char*)msg.c_str(), msg.length());
  mbedtls_md_hmac_finish(&ctx, out);
  mbedtls_md_free(&ctx);
  char hex[17];
  for (int i = 0; i < 8; i++) snprintf(hex + i * 2, 3, "%02x", out[i]);
  return String(hex);
}

bool sameMac(const String& a, const String& b) {
  if (a.length() != b.length()) return false;
  uint8_t diff = 0;
  for (size_t i = 0; i < a.length(); i++) diff |= (uint8_t)(tolower(a[i]) ^ tolower(b[i]));
  return diff == 0;
}

bool isNumber(const String& s) {
  bool digit = false;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c >= '0' && c <= '9') digit = true;
    else if (c != '.') return false;
  }
  return digit;
}

bool validNode(const String& s) {
  if (s.length() < 1 || s.length() > 20) return false;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (!isalnum(c) && c != '-' && c != '_') return false;
  }
  return true;
}

// Accept only a sequence number higher than the last one seen from this node.
bool isReplay(const String& node, unsigned long seq) {
  for (int i = 0; i < 8; i++) {
    if (seen[i].used && node == seen[i].node) {
      if (seq <= seen[i].seq) return true;
      seen[i].seq = seq;
      return false;
    }
  }
  for (int i = 0; i < 8; i++) {
    if (!seen[i].used) {
      node.toCharArray(seen[i].node, 21);
      seen[i].seq = seq;
      seen[i].used = true;
      return false;
    }
  }
  node.toCharArray(seen[0].node, 21);
  seen[0].seq = seq;
  return false;
}

void noteNode(const String& id, float cm, bool noEcho, bool fl, int rssi) {
  int slot = -1;
  for (int i = 0; i < 4; i++) if (nodes[i].used && id == nodes[i].id) { slot = i; break; }
  if (slot < 0) {
    for (int i = 0; i < 4; i++) if (!nodes[i].used) { slot = i; break; }
  }
  if (slot < 0) {
    slot = 0;
    for (int i = 1; i < 4; i++) if (nodes[i].last < nodes[slot].last) slot = i;
  }
  id.toCharArray(nodes[slot].id, 21);
  nodes[slot].cm = cm; nodes[slot].noEcho = noEcho; nodes[slot].fl = fl;
  nodes[slot].rssi = rssi; nodes[slot].last = millis(); nodes[slot].used = true;
}

void reject(const char* why) { Serial.printf("# rejected: %s\n", why); }

void processPacket(String raw, float rssi, float snr) {
  raw.trim();
  int p = raw.lastIndexOf(',');
  if (p < 0) return reject("format");
  String body = raw.substring(0, p);
  String mac = raw.substring(p + 1);
  if (!sameMac(mac, macOf(body))) return reject("bad mac");

  int a = body.indexOf(',');
  int b = body.indexOf(',', a + 1);
  int c = body.indexOf(',', b + 1);
  if (a < 1 || b < 0 || c < 0 || body.indexOf(',', c + 1) >= 0) return reject("fields");

  String node = body.substring(0, a);
  String cm = body.substring(a + 1, b);
  String fl = body.substring(b + 1, c);
  String sq = body.substring(c + 1);

  if (!validNode(node)) return reject("node id");
  if (fl != "0" && fl != "1") return reject("float");
  if (cm != "-" && (!isNumber(cm) || cm.toFloat() > 500.0)) return reject("cm");
  if (!isNumber(sq)) return reject("seq");
  unsigned long seq = strtoul(sq.c_str(), nullptr, 10);
  if (isReplay(node, seq)) return reject("replay");

  pktCount++;
  noteNode(node, cm == "-" ? 0 : cm.toFloat(), cm == "-", fl == "1", (int)rssi);
  Serial.printf("{\"node\":\"%s\",\"cm\":%s,\"float\":%s,\"seq\":%lu,\"rssi\":%.0f,\"snr\":%.1f}\n",
                node.c_str(), cm == "-" ? "null" : cm.c_str(), fl.c_str(), seq, rssi, snr);
}

void debugRx(const String& raw, float rssi) {
  Serial.printf("# rx %u bytes, rssi %.0f: ", (unsigned)raw.length(), rssi);
  for (size_t i = 0; i < raw.length() && i < 40; i++) {
    char c = raw[i];
    Serial.print((c >= 32 && c <= 126) ? c : '.');
  }
  Serial.println();
}

#if USE_GSM
// =====================================================================
// GSM SMS backup
//
// The laptop decides when this is needed. If it could not send a message
// through the online SMS service, it writes one line to this USB serial port:
//     SMS|<id>|<number>|<text>
//     GSM?
// The hub answers with one JSON line:
//     {"sms":"sent","id":42}
//     {"sms":"failed","id":42,"err":"..."}
//     {"sms":"unknown","id":42}     (no answer from the network: do NOT resend blindly)
//     {"sms":"busy","id":42}        (another message is being sent: try again shortly)
//     {"gsm":"status","ready":1,"registered":1,"csq":18}
// Nothing here blocks, so LoRa reception keeps running while a message goes out.
// =====================================================================
enum GsmState : uint8_t { GS_INIT, GS_IDLE, GS_PROMPT, GS_SENDING, GS_CSQ, GS_CREG };

const char* const GSM_INIT[] = { "AT", "ATE0", "AT+CMGF=1", "AT+CSCS=\"IRA\"" };
const int GSM_INIT_COUNT = sizeof(GSM_INIT) / sizeof(GSM_INIT[0]);

GsmState gsmState = GS_INIT;
int gsmInitIdx = 0;
bool gsmReady = false;
bool gsmRegistered = false;
int gsmSignal = 99;               // 0-31 is a signal, 99 = unknown
unsigned long gsmDeadline = 0, gsmLastStatus = 0;
String gsmBuf;

bool smsPending = false;          // a message is waiting for, or in, the module
long smsId = -1;
String smsNumber, smsText;

String hostLine;
bool hostOverflow = false;

void gsmStart(const char* cmd, unsigned long timeoutMs) {
  gsmBuf = "";
  Serial1.print(cmd);
  Serial1.print('\r');
  gsmDeadline = millis() + timeoutMs;
}

bool gsmTimedOut() { return (long)(millis() - gsmDeadline) >= 0; }

int gsmLevel() { return !gsmReady ? 0 : (gsmRegistered ? 2 : 1); }

void smsReply(long id, const char* status, const char* err) {
  if (err) Serial.printf("{\"sms\":\"%s\",\"id\":%ld,\"err\":\"%s\"}\n", status, id, err);
  else Serial.printf("{\"sms\":\"%s\",\"id\":%ld}\n", status, id);
}

void smsFinish(const char* status, const char* err) {
  smsReply(smsId, status, err);
  smsPending = false;
  gsmState = GS_IDLE;
  gsmBuf = "";
  gsmLastStatus = millis();       // do not poll signal straight after a message
}

// Turns "+CMS ERROR: 331" into "cms_331", or a plain ERROR into "error".
void smsErrorText(char* out, size_t n) {
  int at = gsmBuf.indexOf("+CMS ERROR:");
  if (at >= 0) snprintf(out, n, "cms_%d", (int)gsmBuf.substring(at + 11).toInt());
  else snprintf(out, n, "error");
}

void gsmStatusLine() {
  Serial.printf("{\"gsm\":\"status\",\"ready\":%d,\"registered\":%d,\"csq\":%d}\n",
                gsmReady ? 1 : 0, gsmRegistered ? 1 : 0, gsmSignal);
}

void gsmBegin() {
  Serial1.begin(GSM_BAUD, SERIAL_8N1, GSM_RX_PIN, GSM_TX_PIN);
  gsmInitIdx = 0;
  gsmState = GS_INIT;
  gsmStart(GSM_INIT[0], 3000);
}

void gsmPoll() {
  while (Serial1.available()) {
    char c = (char)Serial1.read();
    if (gsmBuf.length() < 240) gsmBuf += c;
  }
  char err[16];

  switch (gsmState) {
    case GS_INIT:
      if (gsmBuf.indexOf("OK") >= 0) {
        gsmInitIdx++;
        if (gsmInitIdx >= GSM_INIT_COUNT) {
          gsmReady = true;
          gsmState = GS_IDLE;
          gsmBuf = "";
          gsmLastStatus = 0;      // read signal soon
          Serial.println("# gsm ready");
        } else {
          gsmStart(GSM_INIT[gsmInitIdx], 3000);
        }
      } else if (gsmTimedOut()) {
        gsmInitIdx = 0;           // module may still be starting: try again from the first command
        gsmStart(GSM_INIT[0], 3000);
      }
      break;

    case GS_IDLE:
      if (smsPending) {
        gsmBuf = "";
        Serial1.print("AT+CMGS=\"");
        Serial1.print(smsNumber);
        Serial1.print("\"\r");
        gsmDeadline = millis() + 10000;
        gsmState = GS_PROMPT;
      } else if (millis() - gsmLastStatus >= GSM_STATUS_MS || gsmLastStatus == 0) {
        gsmLastStatus = millis();
        gsmStart("AT+CSQ", 2000);
        gsmState = GS_CSQ;
      }
      break;

    case GS_PROMPT:
      if (gsmBuf.indexOf('>') >= 0) {
        gsmBuf = "";
        Serial1.print(smsText);
        Serial1.write((uint8_t)0x1A);       // Ctrl+Z ends the message
        gsmDeadline = millis() + GSM_SMS_TIMEOUT_MS;
        gsmState = GS_SENDING;
      } else if (gsmBuf.indexOf("ERROR") >= 0) {
        smsErrorText(err, sizeof(err));
        smsFinish("failed", err);
      } else if (gsmTimedOut()) {
        Serial1.write((uint8_t)0x1B);       // ESC cancels
        smsFinish("failed", "no_prompt");
      }
      break;

    case GS_SENDING:
      if (gsmBuf.indexOf("+CMGS:") >= 0 && gsmBuf.indexOf("OK") >= 0) {
        smsFinish("sent", nullptr);
      } else if (gsmBuf.indexOf("ERROR") >= 0) {
        smsErrorText(err, sizeof(err));
        smsFinish("failed", err);
      } else if (gsmTimedOut()) {
        Serial1.write((uint8_t)0x1B);
        smsFinish("unknown", nullptr);
      }
      break;

    case GS_CSQ:
      if (gsmBuf.indexOf("OK") >= 0 || gsmBuf.indexOf("ERROR") >= 0 || gsmTimedOut()) {
        int at = gsmBuf.indexOf("+CSQ:");
        gsmSignal = (at >= 0) ? gsmBuf.substring(at + 5).toInt() : 99;
        gsmStart("AT+CREG?", 2000);
        gsmState = GS_CREG;
      }
      break;

    case GS_CREG:
      if (gsmBuf.indexOf("OK") >= 0 || gsmBuf.indexOf("ERROR") >= 0 || gsmTimedOut()) {
        int at = gsmBuf.indexOf("+CREG:");
        int comma = (at >= 0) ? gsmBuf.indexOf(',', at) : -1;
        int stat = (comma >= 0) ? gsmBuf.substring(comma + 1).toInt() : 0;
        gsmRegistered = (stat == 1 || stat == 5);   // 1 = home network, 5 = roaming
        gsmState = GS_IDLE;
        gsmBuf = "";
      }
      break;
  }
}

bool validSmsId(const String& s) {
  if (s.length() < 1 || s.length() > 9) return false;
  for (size_t i = 0; i < s.length(); i++) if (s[i] < '0' || s[i] > '9') return false;
  return true;
}

bool validSmsNumber(const String& s) {
  if (s.length() < 8 || s.length() > 16) return false;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == '+' && i == 0) continue;
    if (c < '0' || c > '9') return false;
  }
  return true;
}

// Plain printable ASCII only. These characters take two slots in the GSM alphabet
// or come out wrong, so the laptop must replace them before sending.
bool validSmsText(const String& s) {
  if (s.length() < 1 || s.length() > SMS_MAX_TEXT) return false;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c < 32 || c > 126) return false;
    if (strchr("[]{}\\^~|`", c) != nullptr) return false;
  }
  return true;
}

void handleHostLine(String line) {
  line.trim();
  if (line.length() == 0) return;
  if (line == "GSM?") { gsmStatusLine(); return; }
  if (!line.startsWith("SMS|")) return;

  int b = line.indexOf('|', 4);
  int c = (b < 0) ? -1 : line.indexOf('|', b + 1);
  if (b < 0 || c < 0) { smsReply(-1, "failed", "format"); return; }

  String idS = line.substring(4, b);
  String number = line.substring(b + 1, c);
  String text = line.substring(c + 1);
  if (!validSmsId(idS)) { smsReply(-1, "failed", "id"); return; }
  long id = idS.toInt();
  if (!validSmsNumber(number)) { smsReply(id, "failed", "number"); return; }
  if (!validSmsText(text)) { smsReply(id, "failed", "text"); return; }
  if (smsPending) { smsReply(id, "busy", nullptr); return; }
  if (!gsmReady) { smsReply(id, "failed", "gsm_not_ready"); return; }
  if (!gsmRegistered) { smsReply(id, "failed", "no_network"); return; }

  smsId = id;
  smsNumber = number;
  smsText = text;
  smsPending = true;               // gsmPoll() starts it as soon as the module is idle
}

void readHost() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (!hostOverflow) handleHostLine(hostLine);
      hostLine = "";
      hostOverflow = false;
    } else if (c != '\r') {
      if (hostLine.length() < 260) hostLine += c;
      else hostOverflow = true;
    }
  }
}
#endif

#if USE_OLED
void drawBars(int x, int yBottom, int rssi) {
  int lvl = rssi > -70 ? 4 : rssi > -85 ? 3 : rssi > -100 ? 2 : rssi > -115 ? 1 : 0;
  for (int i = 0; i < 4; i++) {
    int h = 2 + i * 2;
    if (i < lvl) u8g2.drawBox(x + i * 4, yBottom - h, 3, h);
    else u8g2.drawHLine(x + i * 4, yBottom - 1, 3);
  }
}

void drawScreen() {
  char buf[32];
  u8g2.clearBuffer();
  u8g2.setDrawColor(1);
  u8g2.drawBox(0, 0, 128, 12);
  u8g2.setDrawColor(0);
  u8g2.setFont(u8g2_font_helvB08_tr);
  u8g2.drawStr(3, 10, "HYDROHOMIE HUB");
  u8g2.setFont(u8g2_font_5x7_tf);
  u8g2.drawStr(radioOk ? 104 : 100, 9, radioOk ? "LIVE" : "ERROR");
  u8g2.setDrawColor(1);

  if (!radioOk) {
    u8g2.setFont(u8g2_font_6x10_tf);
    if (LORA_FREQ_MHZ <= 0.0) {
      u8g2.drawStr(4, 32, "Set LORA_FREQ_MHZ");
      u8g2.drawStr(4, 46, "then re-flash");
    } else {
      snprintf(buf, sizeof(buf), "Radio error: %d", radioErr);
      u8g2.drawStr(4, 36, buf);
    }
  } else {
    int shown = 0;
    u8g2.setFont(u8g2_font_6x10_tf);
    for (int i = 0; i < 4 && shown < 3; i++) {
      if (!nodes[i].used) continue;
      int y = 24 + shown * 12;
      unsigned long age = (millis() - nodes[i].last) / 1000;
      u8g2.drawStr(0, y, nodes[i].id);
      if (nodes[i].noEcho) snprintf(buf, sizeof(buf), "--");
      else snprintf(buf, sizeof(buf), "%.0fcm", nodes[i].cm);
      u8g2.drawStr(28, y, buf);
      if (nodes[i].fl) {
        u8g2.drawBox(60, y - 9, 31, 11);
        u8g2.setDrawColor(0);
        u8g2.drawStr(61, y, "FLOAT");
        u8g2.setDrawColor(1);
      }
      if (age < 60) snprintf(buf, sizeof(buf), "%lus", age);
      else snprintf(buf, sizeof(buf), "OFF");
      u8g2.drawStr(93, y, buf);
      drawBars(112, y, age < 60 ? nodes[i].rssi : -200);
      shown++;
    }
    if (shown == 0) {
      u8g2.drawStr(10, 38, "Waiting for nodes...");
    }
  }

  u8g2.setFont(u8g2_font_5x7_tf);
  unsigned long up = millis() / 1000;
  snprintf(buf, sizeof(buf), "RX %lu  UP %luh%02lum", pktCount, up / 3600, (up / 60) % 60);
  u8g2.drawStr(0, 63, buf);
#if USE_GSM
  // GSM backup: filled box = on the network, empty box = module ready but no network, dash = no module
  u8g2.drawStr(112, 63, "G");
  if (gsmRegistered) u8g2.drawBox(120, 57, 6, 7);
  else if (gsmReady) u8g2.drawFrame(120, 57, 6, 7);
  else u8g2.drawStr(120, 63, "-");
#endif
  u8g2.sendBuffer();
}
#endif

void setup() {
  Serial.begin(115200);
  delay(500);
  pinMode(PIN_FEM_EN, OUTPUT);
  digitalWrite(PIN_FEM_EN, HIGH);

#if USE_OLED
  pinMode(PIN_VEXT, OUTPUT);
  digitalWrite(PIN_VEXT, VEXT_ON_LEVEL);
  delay(100);
  u8g2.begin();
  u8g2.clearBuffer();
  u8g2.setFont(u8g2_font_helvB14_tr);
  u8g2.drawStr(8, 30, "HYDROHOMIE");
  u8g2.setFont(u8g2_font_6x10_tf);
  u8g2.drawStr(34, 48, "LoRa Hub");
  u8g2.sendBuffer();
#endif
  delay(1200);

  if (LORA_FREQ_MHZ > 0.0) {
    SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_NSS);
    radioErr = radio.begin(LORA_FREQ_MHZ, LORA_BW_KHZ, LORA_SF, LORA_CR,
                           LORA_SYNC, 10, LORA_PREAMBLE, 1.8);
    if (radioErr == RADIOLIB_ERR_NONE) {
      radio.setDio2AsRfSwitch(true);
      radio.setCRC(2);
      radio.setDio1Action(onRx);
      radioErr = radio.startReceive();
      if (radioErr == RADIOLIB_ERR_NONE) {
        radioOk = true;
        Serial.println("# hub ready");
      }
    }
    if (!radioOk) Serial.printf("# radio error: %d\n", radioErr);
  }

#if USE_GSM
  gsmBegin();
#endif
}

void loop() {
  if (millis() - lastBeat >= HEARTBEAT_MS) {
    lastBeat = millis();
    if (!radioOk) Serial.println("# hub not ready: set LORA_FREQ_MHZ or check radio errors");
#if USE_GSM
    // gsm: 0 = no module answering, 1 = module ready but not on the network, 2 = on the network
    Serial.printf("{\"node\":\"HUB\",\"cm\":null,\"float\":0,\"uptime\":%lu,\"gsm\":%d,\"csq\":%d}\n",
                  millis() / 1000, gsmLevel(), gsmSignal);
#else
    Serial.printf("{\"node\":\"HUB\",\"cm\":null,\"float\":0,\"uptime\":%lu}\n", millis() / 1000);
#endif
  }
  if (radioOk && rxFlag) {
    rxFlag = false;
    String s;
    int st = radio.readData(s);
    if (st == RADIOLIB_ERR_NONE) processPacket(s, radio.getRSSI(), radio.getSNR());
    else if (st == RADIOLIB_ERR_CRC_MISMATCH) Serial.println("# crc error");
    radio.startReceive();
  }
#if USE_GSM
  readHost();
  gsmPoll();
#endif
#if USE_OLED
  if (millis() - lastDraw >= 500) { lastDraw = millis(); drawScreen(); }
#endif
}
