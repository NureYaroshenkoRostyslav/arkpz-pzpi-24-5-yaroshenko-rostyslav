#include "StatusDisplay.h"

#include <Wire.h>

#include <cmath>

#include "Constants.h"

namespace likolens {

namespace {

constexpr int LINE_HEIGHT = 11;
constexpr int VALUE_SIZE = 2;

}

StatusDisplay::StatusDisplay() : oled_(display::WIDTH, display::HEIGHT, &Wire, -1), ready_(false) {}

bool StatusDisplay::begin() {
    ready_ = oled_.begin(SSD1306_SWITCHCAPVCC, display::ADDRESS);
    if (ready_) {
        oled_.setTextColor(SSD1306_WHITE);
        oled_.cp437(true);
    }
    return ready_;
}

void StatusDisplay::message(const char* title, const char* text) {
    if (!ready_) {
        return;
    }
    oled_.clearDisplay();
    oled_.setTextSize(1);
    oled_.setCursor(0, 0);
    oled_.println(title);
    oled_.println();
    oled_.println(text);
    oled_.display();
}

void StatusDisplay::show(const Screen& screen) {
    if (!ready_) {
        return;
    }
    oled_.clearDisplay();
    oled_.setTextSize(1);
    oled_.setCursor(0, 0);
    oled_.printf("%s %s %3u%%", screen.online ? "ON " : "OFF", screen.clock.c_str(), screen.batteryPercent);
    oled_.setCursor(0, LINE_HEIGHT);
    oled_.setTextSize(VALUE_SIZE);
    if (screen.measured) {
        oled_.printf("%5.1fC", screen.temperatureC);
    } else {
        oled_.print(screen.timeKnown ? " --.-C" : "sync..");
    }
    oled_.setTextSize(1);
    oled_.setCursor(0, LINE_HEIGHT * 3);
    if (screen.measured && !std::isnan(screen.humidity)) {
        oled_.printf("RH %4.1f%% DP %5.1fC", screen.humidity, screen.dewPointC);
    }
    oled_.setCursor(0, LINE_HEIGHT * 4);
    if (screen.meanKineticC) {
        oled_.printf("MKT %4.1fC  %5.0flx", *screen.meanKineticC, screen.lightLux);
    }
    oled_.setCursor(0, LINE_HEIGHT * 5);
    oled_.printf("%-8s%s buf %lu", severityName(screen.severity), screen.muted ? " M" : "  ",
                 static_cast<unsigned long>(screen.buffered));
    oled_.display();
}

}
