#include <Arduino.h>

#include "Application.h"

namespace {
likolens::Application application;
}

void setup() {
    application.setup();
}

void loop() {
    application.loop();
}
