#include <Servo.h>

int incomingByte = 0;
String inputString = "";
boolean newLineReceived = false;
boolean startBit  = false;

String received_DATA = "";

Servo servoX;
Servo servoY;

String motor;
int angle;

void setup(){
  Serial.begin(9600);
  servoX.attach(9);
  servoY.attach(10);
}

void loop(){
  readSerial();
}

void readSerial() {
  while (Serial.available())
  {
    incomingByte = Serial.read();

    if (incomingByte == '%') {
      startBit = true;
      inputString = "";
    }

    if (startBit == true) {
      inputString += (char) incomingByte;
    }

    if (startBit == true && incomingByte == '#') {
      newLineReceived = true;
      startBit = false;
    }

    if (newLineReceived) {

      String received_DATA = inputString.substring(1, inputString.length()-1);

      motor = received_DATA.substring(0,1);
      angle = received_DATA.substring(1).toInt();

      if (motor == "X"){
        servoX.write(angle);
      }

      if (motor == "Y"){
        servoY.write(angle);
      }

      newLineReceived = false;
    }
  }
}