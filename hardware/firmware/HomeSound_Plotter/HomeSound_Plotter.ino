// HomeSound | ESP8266 NodeMCU 1.0 (ESP-12E) | Arduino ESP8266 core 3.1.2
// Mikrofon səviyyəsi üçün ayrıca test. Serial Plotter -> 115200 baud.
// Əvvəl USB-ni ayır. INMP441 VDD -> 3V3, GND -> GND, L/R -> GND.
// SCK -> D7 (GPIO13), WS -> D5 (GPIO14), SD -> D6 (GPIO12).
// Yükləmə lövhədəki əvvəlki proqramın yerinə bu testi yazır.
// Testdən sonra HomeSound8266.ino proqramını yenidən yüklə.
// Bu, W4-ün standart I2S sınağıdır. 48 takt / kadr, INMP441 isə
// 64 takt tələb edir. Qrafik səsin keyfiyyətini təsdiqləmir.

#include <Arduino.h>
#include <ESP8266WiFi.h>
#include <core_esp8266_i2s.h>
#include <math.h>
#include <limits.h>

constexpr unsigned WINDOW = 640;  // nominal 40 ms
// Slotların sırası fərqli ola bilər. Yalnız etiketləri dəyişmək üçün true seç.
constexpr bool SWAP_SLOTS = false;

struct Levels {
  int64_t sum = 0;
  int64_t squareSum = 0;
  int32_t low = INT32_MAX;
  int32_t high = INT32_MIN;

  void add(int32_t x) {
    sum += x;
    squareSum += int64_t(x) * x;
    if (x < low) low = x;
    if (x > high) high = x;
  }

  unsigned rms() const {
    const double mean = double(sum) / WINDOW;
    const double variance = double(squareSum) / WINDOW - mean * mean;
    return variance > 0 ? unsigned(sqrt(variance) + 0.5) : 0;
  }

  unsigned peak() const {
    const double mean = double(sum) / WINDOW;
    const double top = high - mean;
    const double bottom = mean - low;
    return unsigned((top > bottom ? top : bottom) + 0.5);
  }
};

Levels levels[2];
unsigned slot = 0, pairs = 0, skipPairs = 6400;
bool ready = false;
uint32_t lastRead = 0;

void setup() {
  Serial.begin(115200);
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  ready = i2s_set_bits(24) && i2s_rxtx_begin(true, false);
  if (ready) i2s_set_rate(16000);
  lastRead = millis();
}

void loop() {
  if (!ready) {
    Serial.println("ERROR I2S init");
    delay(1000);
    return;
  }
  int16_t lo, hi;
  // 24 bit rejimində hər oxunuş bir slotun iki yarısını qaytarır.
  for (unsigned i = 0; i < 256; ++i) {
    if (!i2s_read_sample(&lo, &hi, false)) break;
    lastRead = millis();
    const uint32_t word = (uint32_t(uint16_t(hi)) << 16) | uint16_t(lo);
    const int32_t x = int32_t(word) >> 8;
    if (!skipPairs) levels[slot].add(x);
    slot ^= 1;
    if (slot) continue;
    if (skipPairs) {
      --skipPairs;
      continue;
    }
    if (++pairs == WINDOW) {
      const Levels &left = levels[SWAP_SLOTS ? 1 : 0];
      const Levels &right = levels[SWAP_SLOTS ? 0 : 1];
      Serial.printf("Sol_RMS:%u\tSag_RMS:%u\tSol_Pik:%u\tSag_Pik:%u\n",
                    left.rms(), right.rms(), left.peak(), right.peak());
      levels[0] = Levels{};
      levels[1] = Levels{};
      pairs = 0;
    }
  }
  if (millis() - lastRead >= 1000) {
    Serial.println("ERROR I2S no samples");
    lastRead = millis();
  }
  yield();
}
