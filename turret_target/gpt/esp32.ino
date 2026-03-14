#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESP32Servo.h>

/* ================= WIFI ================= */

const char* ssid = "HomeSweetHome";
const char* password = "IshanNivaan@2712";

/* ================= UDP ================= */

#define UDP_PORT 5005
WiFiUDP udp;

/* ================= PINS ================= */

#define PAN_PIN   12
#define TILT_PIN  13
#define BUZZ_PIN  27

/* ================= SERVO LIMITS ================= */

#define PAN_MIN   20
#define PAN_MAX   160

#define TILT_MIN  40
#define TILT_MAX  140

#define PAN_HOME  90
#define TILT_HOME 90

/* ================= OBJECTS ================= */

Servo panServo;
Servo tiltServo;

/* ================= SETUP ================= */

void setup()
{
  Serial.begin(115200);

  pinMode(BUZZ_PIN, OUTPUT);

  panServo.attach(PAN_PIN);
  tiltServo.attach(TILT_PIN);

  panServo.write(PAN_HOME);
  tiltServo.write(TILT_HOME);

  WiFi.begin(ssid, password);

  Serial.print("Connecting WiFi");

  while (WiFi.status() != WL_CONNECTED)
  {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.println("WiFi connected");

  Serial.print("ESP32 IP: ");
  Serial.println(WiFi.localIP());

  udp.begin(UDP_PORT);
}

/* ================= LOOP ================= */

void loop()
{
  int packetSize = udp.parsePacket();

  if (packetSize == 9)
  {
    uint8_t buf[9];

    udp.read(buf, 9);

    float pan;
    float tilt;
    uint8_t beep;

    memcpy(&pan,  buf,   4);
    memcpy(&tilt, buf+4, 4);
    beep = buf[8];

    pan  = constrain(pan,  PAN_MIN,  PAN_MAX);
    tilt = constrain(tilt, TILT_MIN, TILT_MAX);

    panServo.write((int)pan);
    tiltServo.write((int)tilt);

    digitalWrite(BUZZ_PIN, beep ? HIGH : LOW);

    Serial.printf("PAN %.1f  TILT %.1f  BEEP %d\n", pan, tilt, beep);
  }
}