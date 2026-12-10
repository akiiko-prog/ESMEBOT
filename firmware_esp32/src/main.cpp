// Firmware ESP32 - base du robot guide
// Pilote 2 BTS7960 (moteurs du fauteuil) + 2 servos (bras), commande par USB serie depuis le Pi.
// Lit aussi 3 capteurs a ultrasons HC-SR04 places en bas, a l'avant (gauche, centre, droite).
//
// Protocole (115200 bauds, une commande par ligne terminee par \n) :
//   M <g> <d>    consigne moteurs gauche / droite en pour-mille (-1000..1000)
//   X            arret immediat (sans rampe)
//   B <0|1>      balancement des bras off / on
//   S <i> <deg>  angle du servo i (0 ou 1), 0..180 deg (coupe le balancement)
//   U <0|1>      filet de securite ultrasons off / on (on au demarrage)
//   P            ping -> repond "PONG robot-esp32 v2"
// L'ESP32 envoie de lui-meme, ~11 fois par seconde :
//   U <g> <c> <d>  distances des ultrasons gauche / centre / droite en mm (0 = rien vu)
// Securite : sans commande M pendant WATCHDOG_MS, les moteurs s'arretent (avec rampe).
// Filet de securite : obstacle a moins de US_STOP_MM devant -> plus d'avance (tourner reste
// possible). C'est Nav2, sur le Pi, qui contourne ; ceci ne sert que s'il n'a pas reagi.

#include <Arduino.h>
#include <esp_arduino_version.h>
#include "soc/gpio_reg.h"
#include "soc/soc.h"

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

// Ultrasons HC-SR04 (alimentes en 5 V), dans l'ordre gauche, centre, droite.
// Trig : sorties 3,3 V, le HC-SR04 les accepte.
// Echo : sort du 5 V -> PONT DIVISEUR 1 kOhm / 2 kOhm OBLIGATOIRE avant l'ESP32 (3,3 V max).
// Les echos sont sur 34, 35, 36 : broches "entree seule", parfaites pour ca.
struct Sonar {
  uint8_t trig, echo;
  volatile uint32_t rise;   // instant du front montant de Echo (us), 0 = pas commence
  volatile uint32_t width;  // duree de l'impulsion Echo (us) = aller-retour du son
  volatile bool done;
};
Sonar sonars[3] = {
  {21, 34, 0, 0, false},  // gauche
  {22, 35, 0, 0, false},  // centre
  {23, 36, 0, 0, false},  // droite (36 = "VP" sur la carte)
};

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

// Ultrasons : un seul capteur a la fois (sinon ils entendent l'echo des autres)
const uint32_t US_SLOT_MS   = 30;     // 30 ms par capteur -> les 3 en 90 ms (~11 mesures/s)
const uint32_t US_MAX_US    = 17500;  // echo plus long que ~3 m -> "rien vu"
const int      US_STOP_MM   = 300;    // filet de securite : obstacle a moins de 30 cm
const uint8_t  US_CONFIRM   = 2;      // ... vu 2 fois de suite (ignore les mesures parasites)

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
int usMm[3] = {0, 0, 0};       // derniere distance de chaque capteur (mm), 0 = rien vu
uint8_t usNear[3] = {0, 0, 0}; // nombre de mesures "trop pres" d'affilee
uint8_t usIdx = 0;             // capteur en train de mesurer
uint32_t usSlotStart = 0;
bool usSafety = true;          // filet de securite actif
bool usBlocking = false;       // le filet bloque l'avance en ce moment

// Appelee a chaque changement de la broche Echo d'un capteur.
// On lit le registre des GPIO 32-39 directement : sur et rapide dans une interruption.
void IRAM_ATTR sonarIsr(void *arg) {
  Sonar *s = (Sonar *)arg;
  uint32_t t = micros();
  if ((REG_READ(GPIO_IN1_REG) >> (s->echo - 32)) & 1) {
    s->rise = t;
  } else if (s->rise) {
    s->width = t - s->rise;
    s->rise = 0;
    s->done = true;
  }
}

void sonarTrigger(Sonar &s) {
  s.done = false;
  s.rise = 0;
  digitalWrite(s.trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(s.trig, LOW);
}

// Appelee toutes les 10 ms : quand le creneau du capteur en cours est fini,
// on lit sa mesure et on declenche le suivant.
void sonarTick(uint32_t now) {
  if (now - usSlotStart < US_SLOT_MS) return;
  Sonar &s = sonars[usIdx];
  int mm = 0;
  if (s.done && s.width <= US_MAX_US) mm = s.width * 343 / 2000;  // son : 343 m/s, aller-retour
  usMm[usIdx] = mm;
  if (mm > 0 && mm < US_STOP_MM) {
    if (usNear[usIdx] < US_CONFIRM) usNear[usIdx]++;
  } else {
    usNear[usIdx] = 0;
  }
  usIdx = (usIdx + 1) % 3;
  if (usIdx == 0) Serial.printf("U %d %d %d\n", usMm[0], usMm[1], usMm[2]);
  sonarTrigger(sonars[usIdx]);
  usSlotStart = now;
}

bool obstacleTooClose() {
  for (int i = 0; i < 3; i++)
    if (usNear[i] >= US_CONFIRM) return true;
  return false;
}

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
    case 'U':
      if (sscanf(s + 1, "%d", &a) == 1) {
        usSafety = (a != 0);
        Serial.println(usSafety ? "US SAFETY ON" : "US SAFETY OFF");
      } else {
        Serial.println("ERR U");
      }
      break;
    case 'P':
      Serial.println("PONG robot-esp32 v2");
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
  for (auto &s : sonars) {
    pinMode(s.trig, OUTPUT);
    digitalWrite(s.trig, LOW);
    pinMode(s.echo, INPUT);  // 34-39 : pas de resistance interne, le pont diviseur tire a la masse
    attachInterruptArg(digitalPinToInterrupt(s.echo), sonarIsr, &s, CHANGE);
  }
  usSlotStart = millis();
  sonarTrigger(sonars[0]);
  Serial.println("READY robot-esp32 v2");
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

  sonarTick(now);

  // Filet de securite : obstacle tout pres devant -> on retire la part "avance" de la
  // consigne et on garde la part "rotation", pour que le robot puisse se tourner et repartir.
  int goal[2] = {target[0], target[1]};
  bool block = usSafety && obstacleTooClose() && (goal[0] + goal[1]) > 0;
  if (block) {
    int forward = (goal[0] + goal[1]) / 2;
    goal[0] -= forward;
    goal[1] -= forward;
  }
  if (block != usBlocking) {
    usBlocking = block;
    Serial.println(block ? "US BLOCK" : "US FREE");
  }

  for (int i = 0; i < 2; i++) {
    current[i] += constrain(goal[i] - current[i], -RAMP_STEP, RAMP_STEP);
    applyMotor(i, current[i]);
  }

  if (swing) {
    uint32_t periodMs = (uint32_t)(SWING_PERIOD_S * 1000);
    float o = SWING_AMPLITUDE * sinf(2.0f * PI * (now % periodMs) / periodMs);
    writeServo(0, SWING_CENTER[0] + o);
    writeServo(1, SWING_CENTER[1] - o);  // bras en opposition
  }
}
