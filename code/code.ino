/*
  ESP32 + RC522: read a card's UID and send it to a webhook
  (GET <WEBHOOK_URL><uid>).

  Based on Rui Santos & Sara Santos - Random Nerd Tutorials
  https://RandomNerdTutorials.com/esp8266-nodemcu-mfrc522-rfid-reader-arduino/
  Permission is hereby granted, free of charge, to any person obtaining a copy
  of this software and associated documentation files. The above copyright
  notice and this permission notice shall be included in all copies or
  substantial portions of the Software.

  WiFi credentials and the webhook URL live in secrets.h (not in git),
  see secrets.h.example.
*/

#include <ArduinoOTA.h>
#include <HTTPClient.h>
#include <MFRC522DriverPinSimple.h>
#include <MFRC522DriverSPI.h>
#include <MFRC522v2.h>
#include <WiFi.h>

#include "secrets.h"

// device name: DHCP hostname, shown in the router's client list.
// Set it per device in secrets.h.
#ifndef HOSTNAME
#define HOSTNAME "rfid-reader"
#endif

const uint8_t RC522_SS_PIN = 5; // SS = Slave Select / CE = Chip Enable
const unsigned long WEBHOOK_DEBOUNCE_MS = 2000;

WiFiClient client;
HTTPClient http;

MFRC522DriverPinSimple ss_pin(RC522_SS_PIN);
MFRC522DriverSPI driver{ss_pin};
MFRC522 mfrc522{driver};

unsigned long prev_webhook_ms = 0;
bool wifi_was_connected = false;
bool ota_started = false;

void setup() {
  // same baud rate as the ESP32 boot ROM, so boot/crash messages are readable
  Serial.begin(115200);
  Serial.println();
  // 1 = power-on, 3 = software, 4 = panic, 6/7 = watchdog, 9 = brownout
  Serial.printf("[SETUP] reset reason: %d\n", esp_reset_reason());

  // start connecting, don't wait for it: the ESP32 connects in the background
  // and reconnects on its own (auto-reconnect is on by default)
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(HOSTNAME);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  mfrc522.PCD_Init();

  // OTA updates pushed from the PC (./ota.sh <ip>), see on_wifi_change()
  ArduinoOTA.setHostname(HOSTNAME);
#ifdef OTA_PASSWORD
  ArduinoOTA.setPassword(OTA_PASSWORD);
#endif
  ArduinoOTA.onStart([]() { Serial.println("[OTA] update started"); });
  ArduinoOTA.onEnd([]() { Serial.println("[OTA] done, rebooting"); });
  ArduinoOTA.onError(
      [](ota_error_t error) { Serial.printf("[OTA] error %u\n", error); });
}

void loop() {
  bool connected = WiFi.status() == WL_CONNECTED;
  if (connected != wifi_was_connected) {
    wifi_was_connected = connected;
    on_wifi_change(connected);
  }
  if (!connected) {
    return;
  }
  ArduinoOTA.handle();
  // nothing to do unless a new card is on the reader
  if (!mfrc522.PICC_IsNewCardPresent() || !mfrc522.PICC_ReadCardSerial()) {
    return;
  }

  unsigned long now = millis();
  if (now - prev_webhook_ms < WEBHOOK_DEBOUNCE_MS) {
    return;
  }
  prev_webhook_ms = now;

  String uid = uid_to_hex();
  Serial.println(uid);
  make_webhook_request(uid);
}

// called once per connect / disconnect (also after every reconnect)
void on_wifi_change(bool connected) {
  if (!connected) {
    Serial.println("[WIFI] disconnected, reconnecting...");
    return;
  }
  Serial.printf("[WIFI] connected, IP %s\n",
                WiFi.localIP().toString().c_str());
  if (!ota_started) {
    ArduinoOTA.begin(); // listens on UDP port 3232
    ota_started = true;
  }
}

String uid_to_hex() {
  String s;
  for (byte i = 0; i < mfrc522.uid.size; i++) {
    if (mfrc522.uid.uidByte[i] < 0x10) {
      s += "0";
    }
    s += String(mfrc522.uid.uidByte[i], HEX);
  }
  return s;
}

void make_webhook_request(const String &uid) {
  String url = String(WEBHOOK_URL) + uid;
  if (!http.begin(client, url)) {
    Serial.println("[HTTP] Unable to connect");
    return;
  }

  Serial.printf("[HTTP] GET %s\n", url.c_str());
  int httpCode = http.GET(); // negative on error
  if (httpCode > 0) {
    Serial.printf("  ok, code %d\n", httpCode);
  } else {
    Serial.printf("  failed, error: %s\n",
                  http.errorToString(httpCode).c_str());
  }
  http.end();
}
