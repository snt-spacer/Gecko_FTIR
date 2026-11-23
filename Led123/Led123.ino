
#include <FastLED.h>

// ==================================
// LED CONFIGURATION
// ==================================

#define LED_PIN 13
#define NUM_LEDS 38

#define FIRST_LED 2
#define LAST_LED 35

CRGB leds[NUM_LEDS];

int brightness = 80;

CRGB currentColor = CRGB::White;


// ==================================
// UPDATE LED STRIP
// ==================================

void updateLEDs() {

  FastLED.clear();

  for (int i = FIRST_LED; i < LAST_LED; i++) {
    leds[i] = currentColor;
  }

  FastLED.show();
}


// ==================================
// SET COLOR
// ==================================

void setColor(String color) {

  if (color == "WHITE") {
    currentColor = CRGB::White;
  }

  else if (color == "RED") {
    currentColor = CRGB::Red;
  }

  else if (color == "GREEN") {
    currentColor = CRGB::Green;
  }

  else if (color == "BLUE") {
    currentColor = CRGB::Blue;
  }

  else {
    Serial.println("UNKNOWN COLOR");
    return;
  }

  updateLEDs();

  Serial.print("COLOR: ");
  Serial.println(color);
}


// ==================================
// SETUP
// ==================================

void setup() {

  Serial.begin(115200);

  pinMode(LED_PIN, OUTPUT);

  FastLED.addLeds<WS2813, LED_PIN, GRB>(
    leds, NUM_LEDS
  );

  FastLED.setBrightness(brightness);

  FastLED.clear();
  FastLED.show();

  Serial.println("ESP32 LED Controller Ready");
}


// ==================================
// MAIN LOOP
// ==================================

void loop() {

  if (Serial.available()) {

    String command = Serial.readStringUntil('\n');
    command.trim();

    // ON
    if (command == "ON") {

      updateLEDs();

      Serial.println("LEDs ON");
    }

    // OFF
    else if (command == "OFF") {

      FastLED.clear();
      FastLED.show();

      Serial.println("LEDs OFF");
    }

    // COLOR
    else if (command.startsWith("COLOR:")) {

      String color = command.substring(6);
      color.trim();
      color.toUpperCase();

      setColor(color);
    }

    // BRIGHTNESS
    else if (command.startsWith("BRIGHTNESS:")) {

      int value = command.substring(11).toInt();

      brightness = constrain(value, 0, 255);

      FastLED.setBrightness(brightness);
      FastLED.show();

      Serial.println("BRIGHTNESS UPDATED");
    }

    else {

      Serial.println("UNKNOWN COMMAND");
    }
  }
}
