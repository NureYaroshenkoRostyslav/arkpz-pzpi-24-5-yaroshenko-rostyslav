#pragma once

#include <Adafruit_SSD1306.h>

#include <optional>
#include <string>

#include "ExcursionDetector.h"

namespace likolens {

struct Screen {
    bool measured;
    float temperatureC;
    float humidity;
    float lightLux;
    float dewPointC;
    std::optional<float> meanKineticC;
    Severity severity;
    bool online;
    bool timeKnown;
    std::uint32_t buffered;
    std::uint8_t batteryPercent;
    bool muted;
    std::string clock;
};

class StatusDisplay {
public:
    StatusDisplay();

    bool begin();
    void show(const Screen& screen);
    void message(const char* title, const char* text);

private:
    Adafruit_SSD1306 oled_;
    bool ready_;
};

}
