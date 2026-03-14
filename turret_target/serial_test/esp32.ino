/*
 * DEFENDER ESP32 — SMOOTH SERVO MOVEMENT
 * ========================================
 * Receives target pan/tilt over Serial (9 bytes).
 * Servo never jumps — it glides to the target at
 * SMOOTH_SPEED degrees per 20ms tick.
 *
 * Tune SMOOTH_SPEED:
 *   1  = very slow glide
 *   3  = smooth, responsive  ← good default
 *   5  = fast but still smooth
 *  180 = instant jump (disable smoothing)
 */

#include <ESP32Servo.h>

/* ================= PINS ================= */
#define PAN_PIN      12
#define TILT_PIN     13
#define BUZZ_PIN     27
#define ONBOARD_LED   2

/* ================= LIMITS ================= */
#define PAN_MIN    20
#define PAN_MAX   160
#define TILT_MIN   40
#define TILT_MAX  140
#define PAN_HOME   90
#define TILT_HOME  90

/* ================= SMOOTH SPEED ================= */
#define SMOOTH_SPEED   3.0f   // degrees per tick (tune this)
#define TICK_MS        20     // ms per tick — 20ms = 50Hz

/* ================= OBJECTS ================= */
Servo panServo;
Servo tiltServo;

/* ================= STATE ================= */
float currentPan  = PAN_HOME;
float currentTilt = TILT_HOME;
float targetPan   = PAN_HOME;
float targetTilt  = TILT_HOME;

unsigned long lastTickMs = 0;

/* ================= HELPER ================= */
float stepToward(float current, float target, float speed)
{
  float diff = target - current;
  if (abs(diff) <= speed) return target;          // close enough — snap
  return current + (diff > 0 ? speed : -speed);   // step toward target
}

/* ================= SETUP ================= */
void setup()
{
  Serial.begin(115200);
  delay(500);
  Serial.println("[BOOT] smooth servo mode");

  pinMode(BUZZ_PIN,    OUTPUT);
  pinMode(ONBOARD_LED, OUTPUT);
  digitalWrite(BUZZ_PIN,    LOW);
  digitalWrite(ONBOARD_LED, HIGH);

  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  panServo.setPeriodHertz(50);
  tiltServo.setPeriodHertz(50);
  panServo.attach(PAN_PIN,  500, 2500);
  tiltServo.attach(TILT_PIN, 500, 2500);

  panServo.write((int)currentPan);
  tiltServo.write((int)currentTilt);

  Serial.println("[SERVO] homed — ready");
  Serial.println("[INFO]  smooth speed = " + String(SMOOTH_SPEED) + " deg/tick");
}

/* ================= LOOP ================= */
void loop()
{
  // ── Read incoming target ────────────────────────────────────
  if (Serial.available() >= 9)
  {
    uint8_t buf[9];
    Serial.readBytes(buf, 9);

    float   pan;
    float   tilt;
    uint8_t beep;

    memcpy(&pan,  buf,   4);
    memcpy(&tilt, buf+4, 4);
    beep = buf[8];

    // Clamp and store as target — do NOT write to servo directly
    targetPan  = constrain(pan,  PAN_MIN,  PAN_MAX);
    targetTilt = constrain(tilt, TILT_MIN, TILT_MAX);

    digitalWrite(BUZZ_PIN, beep ? HIGH : LOW);

    Serial.printf("[TARGET] PAN %.1f  TILT %.1f  BEEP %d\n",
                  targetPan, targetTilt, beep);
  }

  // ── Smooth tick ─────────────────────────────────────────────
  // Runs every TICK_MS regardless of packet rate.
  // Steps current position one SMOOTH_SPEED closer to target.
  unsigned long now = millis();
  if (now - lastTickMs >= TICK_MS)
  {
    lastTickMs = now;

    currentPan  = stepToward(currentPan,  targetPan,  SMOOTH_SPEED);
    currentTilt = stepToward(currentTilt, targetTilt, SMOOTH_SPEED);

    panServo.write((int)currentPan);
    tiltServo.write((int)currentTilt);
  }
}