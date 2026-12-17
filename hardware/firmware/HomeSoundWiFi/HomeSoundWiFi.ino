// HomeSound · Team 13 · ESP8266 core 3.1.2, NodeMCU 1.0, 160 MHz, 4M2M.
// INMP441: SCK D7, WS D5, SD D6, L/R GND, VDD 3V3, GND GND.
// No passwords in this image. P explicitly saves the Wi-Fi credentials and
// pairing key in unencrypted EEPROM after association. F forgets them.
// Keep the device and any backups private. No audio is written to flash.
#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <EEPROM.h>
#include <core_esp8266_i2s.h>
#include <bearssl/bearssl.h>
#include <osapi.h>

constexpr uint16_t PC_PORT = 4210, BOARD_PORT = 4211;
constexpr unsigned N = 320;
struct Frame {
  char magic[4];
  uint32_t session, seq, tick;
  uint16_t rate, flags;
  int16_t pcm[N];
};
struct Profile {
  char magic[4], ssid[33], pass[64];
  uint8_t secret[32], sum[32];
};
static_assert(sizeof(Frame) == 660, "PCM wire format");
static_assert(sizeof(Profile) == 165, "Profile wire format");
static_assert(D5 == 14 && D6 == 12 && D7 == 13, "Select NodeMCU 1.0 ESP-12E");

Profile saved{}, pending{};
bool paired = false, bound = false, offered = false, listening = false;
WiFiUDP udp;
IPAddress pc, localAddr;
char mode = 0; // 0 stopped, U USB, P testing provisioning, W autonomous
uint8_t gain = 8, slot = 2;
uint32_t lastFrame, lastJoin, lastBeacon, lastReply;
char line[288];
size_t fill = 0;
bool invalidLine = false;
uint8_t beacon[52], peerNonce[16], wire[700];
br_aes_ct_ctr_keys aes;
br_gcm_context gcm;
br_hmac_key_context master;
Frame frame;
int32_t words[2][N], lastWord[2], dc;
uint32_t activity[2];
unsigned selected, discarded;

static void wipe(void *where, size_t n) {
  volatile uint8_t *b = (volatile uint8_t *)where;
  while (n--) *b++ = 0;
}
static bool same(const uint8_t *a, const uint8_t *b, size_t n) {
  volatile uint8_t diff = 0;
  for (size_t i = 0; i < n; ++i) diff |= (a[i] ^ b[i]);
  return diff == 0;
}
static void shaProfile(const Profile &p, uint8_t *sum) {
  br_sha256_context h;
  br_sha256_init(&h);
  br_sha256_update(&h, &p, offsetof(Profile, sum));
  br_sha256_out(&h, sum);
}
static bool valid(const Profile &p) {
  if (memcmp(p.magic, "HSC1", 4) || p.ssid[32] || !p.ssid[0] ||
      p.pass[63] || strlen(p.pass) < 8) return false;
  uint8_t sum[32];
  shaProfile(p, sum);
  return same(sum, p.sum, sizeof(sum));
}
static void readProfile() {
  EEPROM.begin(4096);
  EEPROM.get(0, saved);
  EEPROM.end();
  paired = valid(saved);
  if (!paired) wipe(&saved, sizeof(saved));
}
static bool writeProfile(const Profile &p) {
  EEPROM.begin(4096);  // preserve bytes outside the profile
  EEPROM.put(0, p);
  bool ok = EEPROM.end();
  readProfile();
  return ok && memcmp(&saved, &p, sizeof(p)) == 0;
}
static void mac256(const void *data, size_t n, uint8_t *out) {
  br_hmac_context h;
  br_hmac_init(&h, &master, 32);
  br_hmac_update(&h, data, n);
  br_hmac_out(&h, out);
}
static bool decodeHex(const char *hex, void *dst, size_t low, size_t high, bool text) {
  if (!hex) return false;
  size_t n = strlen(hex);
  if ((n & 1) || n < 2*low || n > 2*high) return false;
  uint8_t *out = (uint8_t *)dst;
  for (size_t i = 0; i < n; i += 2) {
    if (!isxdigit((unsigned char)hex[i]) || !isxdigit((unsigned char)hex[i+1])) return false;
    char byteHex[] = {hex[i], hex[i+1], 0};
    out[i/2] = (uint8_t)strtoul(byteHex, nullptr, 16);
    if (text && !out[i/2]) return false;
  }
  return true;
}
static void stopAudio() {
  if (listening) i2s_end();
  listening = false;
  wipe(&aes, sizeof(aes));
  wipe(&gcm, sizeof(gcm));
  wipe(wire, sizeof(wire));
  wipe(&frame, sizeof(frame));
  wipe(words, sizeof(words));
}
static bool startAudio() {
  // Same native 24-bit RX as W4. The INMP441 clock mismatch (48/64)
  // still applies. The W3 desktop app checks for repeated samples.
  if (!i2s_set_bits(24) || !i2s_rxtx_begin(true, false)) {
    Serial.println("HS_ERROR i2s");
    return false;
  }
  i2s_set_rate(16000);
  memcpy(frame.magic, "HS04", 4);
  frame.session = ESP.getChipId() ^ micros() ^ ESP.getCycleCount();
  frame.seq = 0;
  frame.rate = 16000;
  frame.flags = 0;
  lastFrame = millis();
  discarded = 0;
  selected = slot < 2 ? slot : 0;
  activity[0] = activity[1] = 0;
  lastWord[0] = lastWord[1] = dc = 0;
  listening = true;
  return true;
}
static void unbind() {
  stopAudio();
  udp.stop();
  bound = offered = false;
  wipe(&master, sizeof(master));
}
static void stopAll() {
  unbind();
  mode = 0;
  if (WiFi.getMode() & WIFI_STA) WiFi.disconnect(false, true);
  WiFi.mode(WIFI_OFF);
  wipe(&pending, sizeof(pending));
}
static void joinNetwork(bool provisioning) {
  mode = provisioning ? 'P' : 'W';
  const Profile &p = provisioning ? pending : saved;
  gain = 8;
  slot = 2;
  WiFi.mode(WIFI_STA);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  WiFi.setAutoReconnect(true);
  WiFi.begin(p.ssid, p.pass);
  lastJoin = millis();
}

static void handleCommand() {
  if (!strcmp(line, "Q")) {
    stopAll();
    Serial.println("HS_IDLE");
    return;
  }
  if (!strcmp(line, "V")) {
    Serial.println(paired ? "HS_W5 READY" : "HS_W5 EMPTY");
    return;
  }
  if (!strcmp(line, "F")) {
    stopAll();
    Serial.println(writeProfile(pending) ? "HS_CLEAR" : "HS_ERROR flash");
    return;
  }
  if (!strncmp(line, "P ", 2)) {
    stopAll();
    strtok(line, " ");
    char *ssid = strtok(nullptr, " ");
    char *pass = strtok(nullptr, " ");
    char *key = strtok(nullptr, " ");
    if (strtok(nullptr," ") || !decodeHex(ssid, pending.ssid, 1, 32, true) ||
        !decodeHex(pass, pending.pass, 8, 63, true) ||
        !decodeHex(key, pending.secret, 32, 32, false)) {
      wipe(&pending, sizeof(pending));
      Serial.println("HS_ERROR config");
      return;
    }
    memcpy(pending.magic, "HSC1", 4);
    shaProfile(pending, pending.sum);
    Serial.println("HS_JOIN");
    joinNetwork(true);
    return;
  }
  // The PC first sends Q, as in W4. USB U never starts Wi-Fi.
  if (mode == 0 && !strncmp(line, "U ", 2)) {
    strtok(line, " ");
    char *amp = strtok(nullptr, " ");
    char *ch = strtok(nullptr, " ");
    if (!amp || !ch) { Serial.println("HS_ERROR config"); return; }
    gain = constrain(atoi(amp), 1, 32);
    slot = constrain(atoi(ch), 0, 2);
    if (startAudio()) {
      mode = 'U';
      Serial.println("HS_START");
    }
  }
}
static void readCommands() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      line[fill] = 0;
      if (invalidLine) Serial.println("HS_ERROR input");
      else handleCommand();
      wipe(line, sizeof(line));
      fill = 0;
      invalidLine = false;
    } else if (c != '\r') {
      if (!c || fill >= sizeof(line)-1) invalidLine = true;
      else line[fill++] = c;
    }
  }
}
static void sendData(IPAddress ip, const uint8_t *bytes, size_t len) {
  if (udp.beginPacket(ip, PC_PORT)) {
    udp.write(bytes, len);
    udp.endPacket();
  }
}
static void challenge() {
  lastBeacon = millis();
  offered = false;
  memcpy(beacon, "HSB1", 4);
  if (os_get_random(beacon + 4, 16) != 0) return;
  mac256(beacon, 20, beacon + 20);
  offered = true;
  sendData(listening ? pc : WiFi.broadcastIP(), beacon, sizeof(beacon));
}
static void checkReply() {
  uint8_t reply[68], tag[32];
  int n = udp.parsePacket();
  if (n != 68 || !offered || millis() - lastBeacon >= 1000 ||
      udp.remotePort() != PC_PORT) return;
  IPAddress source = udp.remoteIP();
  uint32_t mask = (uint32_t)WiFi.subnetMask();
  if (!mask || !source.isV4() || !source.isSet() || source == localAddr ||
      source == WiFi.broadcastIP() || (((uint32_t)source ^ (uint32_t)localAddr) & mask))
    return;
  if (udp.read(reply, sizeof(reply)) != 68 || memcmp(reply, "HSR1", 4) ||
      memcmp(reply + 4, beacon + 4, 16)) return;
  mac256(reply, 36, tag);
  if (!same(tag, reply + 36, 32)) return;
  offered = false;
  lastReply = millis();
  if (listening && source == pc && same(reply + 20, peerNonce, 16)) return;
  stopAudio();
  pc = source;
  memcpy(peerNonce, reply + 20, 16);
  memcpy(wire, "HSA1", 4);
  memcpy(wire + 4, reply + 4, 16);
  memcpy(reply, "HSK1", 4);
  mac256(reply, 36, tag);
  br_aes_ct_ctr_init(&aes, tag, 16);
  br_gcm_init(&gcm, &aes.vtable, &br_ghash_ctmul32);
  wipe(tag, sizeof(tag));
  startAudio();
}
static void wireless() {
  uint32_t now = millis();
  if (WiFi.status() != WL_CONNECTED || !WiFi.localIP().isSet()) {
    if (bound) { unbind(); lastJoin = now; }
    if (mode == 'P' && now - lastJoin > 21000) {
      stopAll();
      Serial.println("HS_ERROR wifi");
    } else if (mode == 'W' && now - lastJoin > 12000) {
      WiFi.reconnect();
      lastJoin = now;
    }
    return;
  }
  if (mode == 'P') {
    if (WiFi.SSID() != pending.ssid) {
      if (now - lastJoin > 21000) { stopAll(); Serial.println("HS_ERROR wifi"); }
      return;
    }
    if (!writeProfile(pending)) { stopAll(); Serial.println("HS_ERROR flash"); return; }
    wipe(&pending, sizeof(pending));
    mode = 'W';
    Serial.print("HS_SAVED ");
    Serial.println(WiFi.localIP());
  }
  if (bound && localAddr != WiFi.localIP()) unbind();
  if (!bound) {
    if (!udp.begin(BOARD_PORT)) { delay(100); return; }
    br_hmac_key_init(&master, &br_sha256_vtable, saved.secret, sizeof(saved.secret));
    localAddr = WiFi.localIP();
    bound = true;
    lastBeacon = millis() - 1000;
  }
  if (listening && millis() - lastReply >= 4000) {
    stopAudio();
    lastBeacon = millis() - 1000;
  }
  checkReply();
  if (millis() - lastBeacon >= 1000) challenge();
}
static int16_t scalePcm(int32_t x) {
  dc += (x - dc) >> 8;
  int32_t y = ((x - dc) * gain) >> 8;
  return (int16_t)constrain(y, -32768L, 32767L);
}
static void sendFrame() {
  frame.tick = millis();
  if (frame.tick - lastFrame > 35) frame.flags |= 4;
  lastFrame = frame.tick;
  if (mode == 'U') {
    Serial.write((const uint8_t *)&frame, sizeof(frame));
  } else if (mode == 'W') {
    if (frame.seq == UINT32_MAX || frame.tick - lastReply >= 4000) {
      stopAudio();
      return;
    }
    uint8_t iv[12];
    memcpy(wire + 20, &frame.seq, 4);
    memcpy(iv, wire + 4, 8);
    memcpy(iv + 8, wire + 20, 4);
    memcpy(wire + 24, &frame, sizeof(frame));
    br_gcm_reset(&gcm, iv, sizeof(iv));
    br_gcm_aad_inject(&gcm, wire, 24);
    br_gcm_flip(&gcm);
    br_gcm_run(&gcm, 1, wire + 24, sizeof(frame));
    br_gcm_get_tag(&gcm, wire + 24 + sizeof(frame));
    sendData(pc, wire, sizeof(wire));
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

void setup() {
  Serial.begin(921600);
  Serial.setRxBufferSize(512);
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  readProfile();
  if (paired) joinNetwork(false);
  else Serial.println("HS_IDLE");
}
void loop() {
  readCommands();
  if (mode == 'W' || mode == 'P') wireless();
  if (listening) nativeInput();
  else delay(3);
}
