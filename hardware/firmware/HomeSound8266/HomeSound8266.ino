// HomeSound Team 13, ESP8266 NodeMCU 1.0, Arduino ESP8266 core 3.1.2.
// USB commands are sent by src/edge/board.py. No credentials are in flash.
#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <SPI.h>
#include <core_esp8266_i2s.h>

constexpr uint16_t PORT = 4210;
constexpr unsigned N = 320;
struct Frame {
  char magic[4];
  uint32_t session, seq, tick;
  uint16_t rate, flags;
  int16_t pcm[N];
};
static_assert(sizeof(Frame) == 660, "PCM wire format");
static_assert(D5 == 14 && D6 == 12 && D7 == 13, "Select NodeMCU 1.0 ESP-12E");
Frame frame, previous;
WiFiUDP udp;
IPAddress pc;
char mode = 0;
uint8_t gain = 8, slot = 2;
uint32_t goodSince, lastFrame, nextChunk, lastTry;
bool hadWiFi = false;
char line[270];
size_t fill = 0;
uint8_t pattern[64] __attribute__((aligned(4)));
uint8_t inputBytes[64] __attribute__((aligned(4)));
unsigned indexInFrame = 0, sent = sizeof(Frame);
int32_t words[2][N];
uint32_t activity[2] = {};
int32_t lastWord[2] = {};
int32_t dc = 0;
unsigned selected = 0;
unsigned discarded = 0;

static int16_t scalePcm(int32_t x) {
  // 24-bit domain, first-order DC removal, then fixed gain and saturation.
  dc += (x - dc) >> 8;
  int32_t y = ((x - dc) * gain) >> 8;
  return (int16_t)constrain(y, -32768L, 32767L);
}

static bool decodeHex(const char *p, char *out, size_t maxLen) {
  if (!p) return false;
  size_t n = strlen(p);
  if ((n & 1) || n / 2 > maxLen) return false;
  for (size_t i = 0; i < n; i += 2) {
    if (!isxdigit(p[i]) || !isxdigit(p[i+1])) return false;
    char b[] = {p[i], p[i+1], 0};
    out[i/2] = (char)strtoul(b, nullptr, 16);
    if (!out[i/2]) return false;
  }
  out[n/2] = 0;
  return true;
}

static void startStream() {
  memcpy(frame.magic, "HS04", 4);
  frame.session = ESP.getChipId() ^ micros() ^ ESP.getCycleCount();
  frame.seq = 0;
  frame.rate = 16000;
  frame.flags = 0;
  lastFrame = millis();
  goodSince = millis();
  sent = sizeof(Frame);
  indexInFrame = 0;
  discarded = 0;
  selected = slot < 2 ? slot : 0;
  activity[0] = activity[1] = 0;
  dc = 0;
}

static void stopStream() {
  if (mode == 'S') {
    SPI.endTransaction();
    SPI.end();
  } else if (mode != 0) {
    i2s_end();
  }
  mode = 0;
  udp.stop();
  WiFi.disconnect();
  WiFi.mode(WIFI_OFF);
  hadWiFi = false;
}

static void handleCommand() {
  if (!strcmp(line, "Q")) {
    stopStream();
    Serial.println("HS_IDLE");
    return;
  }
  if (mode || !line[0]) return;
  char *kind = strtok(line, " ");
  char *amp = strtok(nullptr, " ");
  char *ch = strtok(nullptr, " ");
  if (!kind || !amp || !ch || strlen(kind) != 1 || !strchr("UWS", *kind)) return;
  gain = constrain(atoi(amp), 1, 32);
  slot = constrain(atoi(ch), 0, 2);
  if (*kind == 'W') {
    char ssid[33] = {}, pass[65] = {};
    char *host = strtok(nullptr, " ");
    char *name = strtok(nullptr, " ");
    char *key = strtok(nullptr, " ");
    if (!host || !pc.fromString(host) || !decodeHex(name, ssid, 32) ||
        !decodeHex(key, pass, 64)) {
      Serial.println("HS_ERROR config");
      return;
    }
    WiFi.mode(WIFI_STA);
    WiFi.setSleepMode(WIFI_NONE_SLEEP);
    WiFi.setAutoReconnect(true);
    WiFi.begin(ssid, pass);
    memset(pass, 0, sizeof(pass));
    lastTry = millis();
    Serial.println("HS_WIFI connecting");
  }
  if (*kind == 'S') {
    // Alternative 64-clock bursts via HSPI. SCK/WS are swapped for this mode!
    for (unsigned i = 0; i < 64; ++i) pattern[i] = ((i%8) < 2 || (i%8) >= 6) ? 255 : 0;
    SPI.begin();
    SPI.beginTransaction(SPISettings(1082000, MSBFIRST, SPI_MODE0));
    nextChunk = micros();
  } else {
    // Native RX: SD = D6, BCLK = D7, WS = D5. 24-bit slots (48 clocks).
    // Diagnostic only: INMP441 specifies 64 clocks. See docs/deployment.md.
    if (!i2s_set_bits(24) || !i2s_rxtx_begin(true, false)) {
      Serial.println("HS_ERROR i2s");
      return;
    }
    i2s_set_rate(16000);
  }
  mode = *kind;
  startStream();
  Serial.println("HS_START");
}

static void readCommands() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      line[fill] = 0;
      handleCommand();
      memset(line, 0, sizeof(line));
      fill = 0;
    } else if (c != '\r' && fill < sizeof(line)-1) {
      line[fill++] = c;
    }
  }
}

static void sendFrame() {
  frame.tick = millis();
  if (frame.tick - lastFrame > 35) frame.flags |= 4;
  lastFrame = frame.tick;
  if (mode == 'W') {
    if (udp.beginPacket(pc, PORT)) {
      udp.write((const uint8_t *)&frame, sizeof(frame));
      udp.endPacket();
    }
  } else if (mode == 'U') {
    Serial.write((const uint8_t *)&frame, sizeof(frame));
  } else {
    previous = frame;
    sent = 0;
  }
  ++frame.seq;
  frame.flags = 0;
}

static void nativeInput() {
  // i2s_read_sample splits ONE DMA word into two halves in 24-bit mode.
  // Two reads give the two slots. Calibrate once using the more active lane.
  int16_t lo, hi;
  for (unsigned i = 0; i < N; ++i) {
    for (unsigned k = 0; k < 2; ++k) {
      i2s_read_sample(&lo, &hi, true);
      int32_t x = (int32_t)(((uint32_t)(uint16_t)hi << 16) | (uint16_t)lo) >> 8;
      words[k][i] = x;
      if (discarded >= 20 && discarded < 40) {
        activity[k] += min((unsigned)abs(x - lastWord[k]), 65535u);
        lastWord[k] = x;
      }
    }
  }
  if (discarded < 40) {
    if (++discarded == 40) {
      if (slot == 2) selected = activity[1] > activity[0];
      lastFrame = millis();
    }
    return;
  }
  frame.flags = selected;
  for (unsigned i = 0; i < N; ++i) frame.pcm[i] = scalePcm(words[selected][i]);
  sendFrame();
}

static void burstInput() {
  // Experimental USB-only alternative. Eight 64-clock frames per SPI transfer.
  int32_t late = (int32_t)(micros() - nextChunk);
  if (late < 0) return;
  if (late > 500) {
    frame.flags |= 4;
    nextChunk = micros();
  }
  nextChunk += 500;
  SPI.transferBytes(pattern, inputBytes, 64);
  if (sent < sizeof(Frame)) {
    const unsigned count = min(17u, (unsigned)sizeof(Frame)-sent);
    Serial.write(((const uint8_t *)&previous) + sent, count);
    sent += count;
  }
  for (unsigned i = 0; i < 64; i += 8) {
    const uint8_t *p = inputBytes + i + 2;
    uint32_t word = ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
                    ((uint32_t)p[2] << 8) | p[3];
    frame.pcm[indexInFrame++] = scalePcm((int32_t)(word << 1) >> 8);
  }
  if (indexInFrame == N) {
    indexInFrame = 0;
    if (millis()-goodSince >= 400) {
      frame.flags |= 2;
      sendFrame();
    } else lastFrame = millis();
  }
}

void setup() {
  Serial.begin(921600);
  Serial.setRxBufferSize(512);
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  Serial.println("HS_IDLE");
}

void loop() {
  readCommands();
  if (mode == 0) { delay(1); return; }
  if (mode == 'W') {
    if (WiFi.status() != WL_CONNECTED) {
      if (hadWiFi) { udp.stop(); hadWiFi = false; Serial.println("HS_WIFI lost"); }
      if (millis() - lastTry > 12000) {
        Serial.println("HS_WIFI retry");
        WiFi.reconnect();
        lastTry = millis();
      }
      delay(5);
      return;
    }
    if (!hadWiFi) {
      if (!udp.begin(4211)) { delay(100); return; }
      startStream();
      Serial.print("HS_IP ");
      Serial.println(WiFi.localIP());
      hadWiFi = true;
    }
  }
  if (mode == 'S') burstInput();
  else nativeInput();
}
