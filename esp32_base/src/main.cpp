// Firmware ESP32 - base du robot guide
// Pilote 2 BTS7960 (moteurs du fauteuil) + 2 servos (bras), commande par USB serie depuis le Pi.
//
// Protocole (115200 bauds, une commande par ligne terminee par \n) :
//   M <g> <d>    consigne moteurs gauche / droite en pour-mille (-1000..1000)
//   X            arret immediat (sans rampe)
//   B <0|1>      balancement des bras off / on
//   S <i> <deg>  angle du servo i (0 ou 1), 0..180 deg (coupe le balancement)
//   P            ping -> repond "PONG robot-esp32 v1"
// Securite : sans commande M pendant WATCHDOG_MS, les moteurs s'arretent (avec rampe).

#include <Arduino.h>
#include <esp_arduino_version.h>

// ---------- Brochage (a adapter au cablage reel) ----------
// BTS7960 : RPWM = sens avant, LPWM = sens arriere, R_EN et L_EN relies ensemble sur "en".
// GPIO evites : 0, 2, 12, 15 (demarrage), 6-11 (flash), 34-39 (entrees seules), 14 (PWM au boot).
struct Motor { uint8_t rpwm, lpwm, en, chR, chL; bool invert; };
Motor motors[2] = {
  {25, 26, 27, 0, 1, false},  // gauche
  {32, 33, 13, 2, 3, false},  // droite (sens corrige apres l'essai du 03/12)
};
const uint8_t SERVO_PIN[2] = {18, 19};
const uint8_t SERVO_CH[2]  = {4, 5};

// ---------- Reglages ----------
const uint32_t MOTOR_FREQ   = 20000;  // 20 kHz : pas de sifflement des moteurs
const uint8_t  MOTOR_BITS   = 10;     // duty 0..1023
const uint32_t SERVO_FREQ   = 50;
const uint8_t  SERVO_BITS   = 14;     // 0..16383 sur 20 ms
const uint32_t WATCHDOG_MS  = 300;
const uint32_t TICK_MS      = 10;
const int      RAMP_STEP    = 15;     // pour-mille par tick -> 0 a 100 % en ~0,7 s

// Balancement des bras : 120 deg de course (30 -> 150), bras en opposition
const float SWING_CENTER[2] = {90, 90};
const float SWING_AMPLITUDE = 60;     // degres de part et d'autre du centre
const float SWING_PERIOD_S  = 1.6;    // aller-retour complet

// ---------- PWM, compatible coeur Arduino-ESP32 2.x et 3.x ----------
void pwmAttach(uint8_t pin, uint8_t ch, uint32_t freq, uint8_t bits) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttachChannel(pin, freq, bits, ch);
#else
  ledcSetup(ch, freq, bits);
  ledcAttachPin(pin, ch);
#endif
}

void pwmWrite(uint8_t pin, uint8_t ch, uint32_t duty) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  (void)ch;
  ledcWrite(pin, duty);
#else
  (void)pin;
  ledcWrite(ch, duty);
#endif
}

// ---------- Etat ----------
int target[2]  = {0, 0};
int current[2] = {0, 0};
uint32_t lastCmdMs = 0;
bool watchdogTripped = true;
bool swing = false;
char line[64];
uint8_t lineLen = 0;

void applyMotor(int i, int permille) {
  Motor &m = motors[i];
  int v = m.invert ? -permille : permille;
  uint32_t duty = (uint32_t)abs(v) * ((1u << MOTOR_BITS) - 1) / 1000;
  pwmWrite(m.rpwm, m.chR, v > 0 ? duty : 0);
  pwmWrite(m.lpwm, m.chL, v < 0 ? duty : 0);
}

void writeServo(int i, float deg) {
  deg = constrain(deg, 0.0f, 180.0f);
  float us = 500.0f + deg * (2000.0f / 180.0f);  // 500..2500 us
  pwmWrite(SERVO_PIN[i], SERVO_CH[i], (uint32_t)(us * ((1u << SERVO_BITS) - 1) / 20000.0f));
}

void centerArms() {
  writeServo(0, SWING_CENTER[0]);
  writeServo(1, SWING_CENTER[1]);
}

void handleLine(char *s) {
  int a, b;
  switch (s[0]) {
    case 'M':
      if (sscanf(s + 1, "%d %d", &a, &b) == 2) {
        target[0] = constrain(a, -1000, 1000);
        target[1] = constrain(b, -1000, 1000);
        lastCmdMs = millis();
        if (watchdogTripped) { watchdogTripped = false; Serial.println("WD OK"); }
      } else {
        Serial.println("ERR M");
      }
      break;
    case 'X':
      target[0] = target[1] = current[0] = current[1] = 0;
      applyMotor(0, 0);
      applyMotor(1, 0);
      Serial.println("STOP");
      break;
    case 'B':
      if (sscanf(s + 1, "%d", &a) == 1) {
        swing = (a != 0);
        if (!swing) centerArms();
        Serial.println(swing ? "SWING ON" : "SWING OFF");
      }
      break;
    case 'S':
      if (sscanf(s + 1, "%d %d", &a, &b) == 2 && (a == 0 || a == 1)) {
        swing = false;
        writeServo(a, b);
        Serial.printf("SERVO %d %d\n", a, b);
      } else {
        Serial.println("ERR S");
      }
      break;
    case 'P':
      Serial.println("PONG robot-esp32 v1");
      break;
    default:
      Serial.println("ERR ?");
  }
}

void setup() {
  // Ponts desactives tant que les PWM ne sont pas a 0
  for (auto &m : motors) { pinMode(m.en, OUTPUT); digitalWrite(m.en, LOW); }
  Serial.begin(115200);
  for (auto &m : motors) {
    pwmAttach(m.rpwm, m.chR, MOTOR_FREQ, MOTOR_BITS);
    pwmAttach(m.lpwm, m.chL, MOTOR_FREQ, MOTOR_BITS);
  }
  for (int i = 0; i < 2; i++) pwmAttach(SERVO_PIN[i], SERVO_CH[i], SERVO_FREQ, SERVO_BITS);
  applyMotor(0, 0);
  applyMotor(1, 0);
  centerArms();
  for (auto &m : motors) digitalWrite(m.en, HIGH);
  Serial.println("READY robot-esp32 v1");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (lineLen) { line[lineLen] = 0; handleLine(line); lineLen = 0; }
    } else if (lineLen < sizeof(line) - 1) {
      line[lineLen++] = c;
    }
  }

  static uint32_t lastTick = 0;
  uint32_t now = millis();
  if (now - lastTick < TICK_MS) return;
  lastTick = now;

  if (!watchdogTripped && now - lastCmdMs > WATCHDOG_MS) {
    watchdogTripped = true;
    target[0] = target[1] = 0;
    Serial.println("WD STOP");
  }

  for (int i = 0; i < 2; i++) {
    current[i] += constrain(target[i] - current[i], -RAMP_STEP, RAMP_STEP);
    applyMotor(i, current[i]);
  }

  if (swing) {
    uint32_t periodMs = (uint32_t)(SWING_PERIOD_S * 1000);
    float o = SWING_AMPLITUDE * sinf(2.0f * PI * (now % periodMs) / periodMs);
    writeServo(0, SWING_CENTER[0] + o);
    writeServo(1, SWING_CENTER[1] - o);  // bras en opposition
  }
}
