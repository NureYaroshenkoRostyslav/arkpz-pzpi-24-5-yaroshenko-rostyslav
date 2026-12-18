#include "Indicators.h"

#include <Arduino.h>

#include "Constants.h"

namespace likolens {

namespace {
constexpr unsigned int BUZZER_TONE_HZ = 2000;
}

void Indicators::begin() {
    pinMode(pins::LED_ALARM, OUTPUT);
    pinMode(pins::LED_STATUS, OUTPUT);
    pinMode(pins::BUZZER, OUTPUT);
    digitalWrite(pins::LED_ALARM, LOW);
    digitalWrite(pins::LED_STATUS, LOW);
}

void Indicators::show(const IndicatorState& state, bool online) {
    digitalWrite(pins::LED_ALARM, state.alarmLed ? HIGH : LOW);
    digitalWrite(pins::LED_STATUS, online ? HIGH : LOW);
    if (state.buzzer != buzzing_) {
        buzzing_ = state.buzzer;
        if (buzzing_) {
            tone(pins::BUZZER, BUZZER_TONE_HZ);
        } else {
            noTone(pins::BUZZER);
        }
    }
}

}
