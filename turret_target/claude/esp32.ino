/*
 * DEFENDER ESP32  —  SERVO + LED + BUZZER FIRMWARE
 * ==================================================
 * Chip   : ESP32-D0WD-V3  (your bare dev module, NO camera)
 * Board  : "ESP32 Dev Module" in Arduino IDE
 *
 * Wiring
 * ------
 *   Pan  servo  signal  →  GPIO 12
 *   Tilt servo  signal  →  GPIO 13
 *   LED  (via NPN or MOSFET gate)  →  GPIO 15
 *   Passive buzzer (+)  →  GPIO 14
 *
 *   Servo VCC → external 5 V supply (NOT ESP32 3.3 V — will brown-out)
 *   Servo GND → common GND with ESP32
 *   LED   VCC → separate 5-12 V supply (depend on your LED)
 *   Buzzer GND → common GND
 *
 * UDP Protocol (all packets from laptop bridge, WiFi only — no USB)
 * -----------------------------------------------------------------
 *   Port 5005  —  8 bytes  [float32 pan_deg][float32 tilt_deg]  little-endian
 *   Port 5006  —  1 byte   0x01 = beep trigger
 *                2 bytes   0x02 0x01 = LED on
 *                2 bytes   0x02 0x00 = LED off
 *
 * Libraries needed (Arduino Library Manager)
 * -------------------------------------------
 *   ESP32Servo  by Kevin Harrington
 *
 * Smooth movement explanation
 * ---------------------------
 *   The ESP32 never snaps directly to the commanded angle.
 *   The servo task runs every SERVO_PERIOD_MS and moves the servo
 *   SMOOTH_STEP_DEG closer to the commanded target each tick.
 *
 *   The laptop bridge ALSO smooth-steps before sending, so movement is
 *   doubly smooth.  To rely only on the laptop bridge for smoothing,
 *   set SMOOTH_STEP_DEG = 180 here (instant follow on ESP32 side).
 *
 * SG90 physical notes
 * -------------------
 *   SG90 stall torque ~1.8 kg·cm, operating at 4.8-6 V.
 *   Physical travel 0-180° but usable range depends on bracket.
 *   Signal: 50 Hz PWM, 1 ms = 0°, 2 ms = 180°.
 *   ESP32Servo handles this automatically via write(angle).
 */

#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESP32Servo.h>

/* ══════════════════════════════════════════════════════════════
   WiFi credentials
   ══════════════════════════════════════════════════════════════ */

const char* WIFI_SSID     = "HomeSweetHome";
const char* WIFI_PASSWORD = "IshanNivaan@2712";

/* ══════════════════════════════════════════════════════════════
   Pin assignments
   ══════════════════════════════════════════════════════════════ */

#define PAN_PIN     12
#define TILT_PIN    13
#define BUZZER_PIN  14
#define LED_PIN     15

/* ══════════════════════════════════════════════════════════════
   UDP ports  (must match defender_bridge.py)
   ══════════════════════════════════════════════════════════════ */

#define UDP_SERVO_PORT  5005
#define UDP_BEEP_PORT   5006

WiFiUDP udpServo;
WiFiUDP udpBeep;

/* ══════════════════════════════════════════════════════════════
   Servo limits  (must match defender_bridge.py)
   ══════════════════════════════════════════════════════════════ */

#define PAN_HOME    90.0f
#define TILT_HOME   90.0f
#define PAN_MIN     10.0f
#define PAN_MAX    170.0f
#define TILT_MIN    30.0f
#define TILT_MAX   150.0f

Servo panServo;
Servo tiltServo;

/* ══════════════════════════════════════════════════════════════
   Smooth movement  ← TUNE THESE
   ══════════════════════════════════════════════════════════════

   SMOOTH_STEP_DEG  : degrees the servo physically moves per task tick
     1.0 = very slow glide       5.0 = fast, still smooth
     2.0 = recommended default  180.0 = instant (disable ESP32 smoothing)

   SERVO_PERIOD_MS  : servo task period in milliseconds
     10 ms = 100 Hz  (most responsive)
     20 ms =  50 Hz  ← recommended (matches SG90 physical update rate)
     33 ms =  30 Hz
   ══════════════════════════════════════════════════════════════ */

#define SMOOTH_STEP_DEG   2.0f
#define SERVO_PERIOD_MS   20

/* ══════════════════════════════════════════════════════════════
   Buzzer
   ══════════════════════════════════════════════════════════════ */

#define BEEP_FREQ_HZ      2200
#define BEEP_DURATION_MS  160
#define LEDC_CHANNEL      0
#define LEDC_RESOLUTION   8

/* ══════════════════════════════════════════════════════════════
   Shared state  (written by UDP task, read by servo task)
   volatile: prevent compiler optimising away cross-core reads
   ══════════════════════════════════════════════════════════════ */

volatile float targetPan  = PAN_HOME;
volatile float targetTilt = TILT_HOME;

float currentPan  = PAN_HOME;
float currentTilt = TILT_HOME;

volatile bool  beepRequested = false;
volatile bool  ledOn         = false;

/* ══════════════════════════════════════════════════════════════
   Helper: advance value one step toward target
   ══════════════════════════════════════════════════════════════ */

float stepToward(float current, float target, float step)
{
    float diff = target - current;
    if (fabsf(diff) <= step) return target;
    return current + (diff > 0.0f ? step : -step);
}

/* ══════════════════════════════════════════════════════════════
   SERVO TASK  —  Core 0  (priority 2)
   Runs every SERVO_PERIOD_MS.  Steps servos, handles buzzer.
   ══════════════════════════════════════════════════════════════ */

void servoTask(void* pv)
{
    TickType_t lastWake = xTaskGetTickCount();

    while (true)
    {
        // Step toward commanded target
        currentPan  = stepToward(currentPan,  (float)targetPan,  SMOOTH_STEP_DEG);
        currentTilt = stepToward(currentTilt, (float)targetTilt, SMOOTH_STEP_DEG);

        // Safety clamp (belt-and-suspenders — bridge also clamps)
        currentPan  = constrain(currentPan,  PAN_MIN,  PAN_MAX);
        currentTilt = constrain(currentTilt, TILT_MIN, TILT_MAX);

        panServo.write((int)roundf(currentPan));
        tiltServo.write((int)roundf(currentTilt));

        // LED follows ledOn flag
        digitalWrite(LED_PIN, ledOn ? HIGH : LOW);

        // Buzzer beep (blocking here is fine — only ~160 ms, servo task
        // is highest priority so it just pauses servo updates briefly)
        if (beepRequested)
        {
            beepRequested = false;
            ledcWriteTone(LEDC_CHANNEL, BEEP_FREQ_HZ);
            vTaskDelay(pdMS_TO_TICKS(BEEP_DURATION_MS));
            ledcWriteTone(LEDC_CHANNEL, 0);
        }

        vTaskDelayUntil(&lastWake, pdMS_TO_TICKS(SERVO_PERIOD_MS));
    }
}

/* ══════════════════════════════════════════════════════════════
   UDP TASK  —  Core 1  (priority 1)
   Polls both UDP sockets every 5 ms.
   ══════════════════════════════════════════════════════════════ */

void udpTask(void* pv)
{
    uint8_t buf[8];

    while (true)
    {
        // ── Servo angles (port 5005) — 8-byte float32 pair ────────────────
        int pktSize = udpServo.parsePacket();
        if (pktSize == 8)
        {
            udpServo.read(buf, 8);

            float pan, tilt;
            memcpy(&pan,  buf,   4);
            memcpy(&tilt, buf+4, 4);

            // Clamp before storing — protect hardware from bad values
            targetPan  = constrain(pan,  PAN_MIN,  PAN_MAX);
            targetTilt = constrain(tilt, TILT_MIN, TILT_MAX);
        }

        // ── Control packet (port 5006) — beep and LED ─────────────────────
        int ctrlSize = udpBeep.parsePacket();
        if (ctrlSize >= 1)
        {
            uint8_t cbuf[4] = {0};
            udpBeep.read(cbuf, min((int)sizeof(cbuf), ctrlSize));

            if (ctrlSize == 1 && cbuf[0] == 0x01)
            {
                // Beep trigger
                beepRequested = true;
            }
            else if (ctrlSize >= 2 && cbuf[0] == 0x02)
            {
                // LED control
                ledOn = (cbuf[1] == 0x01);
            }
        }

        vTaskDelay(pdMS_TO_TICKS(5));
    }
}

/* ══════════════════════════════════════════════════════════════
   WiFi reconnect  (runs in loop())
   ══════════════════════════════════════════════════════════════ */

void ensureWiFi()
{
    if (WiFi.status() == WL_CONNECTED) return;

    Serial.println("[WiFi] Reconnecting...");
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    for (int i = 0; i < 20 && WiFi.status() != WL_CONNECTED; i++)
    {
        delay(500);
        Serial.print(".");
    }

    if (WiFi.status() == WL_CONNECTED)
        Serial.println("\n[WiFi] Back: " + WiFi.localIP().toString());
    else
        Serial.println("\n[WiFi] Failed — will retry next cycle");
}

/* ══════════════════════════════════════════════════════════════
   SETUP
   ══════════════════════════════════════════════════════════════ */

void setup()
{
    Serial.begin(115200);
    Serial.println("\n[DEFENDER] ESP32 Servo+LED+Buzzer booting...");

    // ── GPIO ──────────────────────────────────────────────────
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    // ── Servos ────────────────────────────────────────────────
    // ESP32Servo: allocate timers before attach to avoid conflicts
    ESP32PWM::allocateTimer(0);
    ESP32PWM::allocateTimer(1);
    ESP32PWM::allocateTimer(2);
    ESP32PWM::allocateTimer(3);

    panServo.setPeriodHertz(50);              // SG90 standard 50 Hz
    tiltServo.setPeriodHertz(50);
    panServo.attach(PAN_PIN,  500, 2500);     // 500-2500 µs pulse range
    tiltServo.attach(TILT_PIN, 500, 2500);

    panServo.write((int)PAN_HOME);
    tiltServo.write((int)TILT_HOME);
    Serial.printf("[SERVO] Homed  pan=%.0f  tilt=%.0f\n", PAN_HOME, TILT_HOME);

    // ── Buzzer (LEDC) ─────────────────────────────────────────
    ledcSetup(LEDC_CHANNEL, BEEP_FREQ_HZ, LEDC_RESOLUTION);
    ledcAttachPin(BUZZER_PIN, LEDC_CHANNEL);
    ledcWriteTone(LEDC_CHANNEL, 0);   // silent

    // ── WiFi ──────────────────────────────────────────────────
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.print("[WiFi] Connecting");
    while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
    Serial.println("\n[WiFi] Connected: " + WiFi.localIP().toString());
    Serial.println("[INFO] Servo UDP : " + WiFi.localIP().toString()
                   + ":" + String(UDP_SERVO_PORT));
    Serial.println("[INFO] Ctrl  UDP : " + WiFi.localIP().toString()
                   + ":" + String(UDP_BEEP_PORT));

    // ── UDP listeners ─────────────────────────────────────────
    udpServo.begin(UDP_SERVO_PORT);
    udpBeep.begin(UDP_BEEP_PORT);

    // Boot confirmation: two short beeps + LED flash
    for (int i = 0; i < 2; i++)
    {
        ledcWriteTone(LEDC_CHANNEL, BEEP_FREQ_HZ);
        digitalWrite(LED_PIN, HIGH);
        delay(100);
        ledcWriteTone(LEDC_CHANNEL, 0);
        digitalWrite(LED_PIN, LOW);
        delay(100);
    }
    Serial.println("[DEFENDER] Boot complete — waiting for UDP commands");

    // ── FreeRTOS tasks ────────────────────────────────────────
    //   Servo task on Core 0, priority 2 (movement never starved)
    xTaskCreatePinnedToCore(
        servoTask, "servoTask",
        4096, NULL, 2, NULL, 0
    );

    //   UDP task on Core 1, priority 1
    xTaskCreatePinnedToCore(
        udpTask, "udpTask",
        4096, NULL, 1, NULL, 1
    );
}

/* ══════════════════════════════════════════════════════════════
   LOOP  —  WiFi watchdog only
   All real work is in FreeRTOS tasks above.
   ══════════════════════════════════════════════════════════════ */

void loop()
{
    ensureWiFi();
    delay(3000);
}