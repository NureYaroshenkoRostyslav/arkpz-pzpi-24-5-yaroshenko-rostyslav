#include "NetworkLink.h"

#include <WiFi.h>
#include <esp_random.h>

#include <ctime>

#include "Constants.h"

namespace likolens {

namespace {

constexpr std::size_t CLOCK_TEXT = 6;

float randomUnit() {
    return static_cast<float>(esp_random()) / static_cast<float>(UINT32_MAX);
}

}

NetworkLink::NetworkLink()
    : backoff_(network::BACKOFF_BASE_MS, network::BACKOFF_MAX_MS, network::BACKOFF_JITTER),
      retryAt_(0),
      timeSyncStarted_(false) {}

void NetworkLink::configure(const DeviceSettings& settings) {
    const bool changed = settings.wifiSsid != ssid_ || settings.wifiPassword != password_;
    ssid_ = settings.wifiSsid;
    password_ = settings.wifiPassword;
    if (settings.timezone != timezone_) {
        timezone_ = settings.timezone;
        timeSyncStarted_ = false;
    }
    if (changed) {
        WiFi.disconnect(true);
        backoff_.reset();
        retryAt_ = 0;
    }
}

bool NetworkLink::ensureConnected(std::uint32_t nowMs) {
    if (WiFi.status() == WL_CONNECTED) {
        backoff_.reset();
        if (!timeSyncStarted_) {
            startTimeSync();
        }
        return true;
    }
    if (ssid_.empty() || static_cast<std::int32_t>(nowMs - retryAt_) < 0) {
        return false;
    }
    WiFi.mode(WIFI_STA);
    WiFi.begin(ssid_.c_str(), password_.c_str());
    const std::uint32_t started = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - started < network::WIFI_CONNECT_TIMEOUT_MS) {
        delay(100);
    }
    if (WiFi.status() != WL_CONNECTED) {
        retryAt_ = nowMs + backoff_.nextDelayMs(randomUnit());
        return false;
    }
    backoff_.reset();
    startTimeSync();
    return true;
}

void NetworkLink::startTimeSync() {
    configTzTime(timezone_.c_str(), network::NTP_PRIMARY, network::NTP_SECONDARY);
    timeSyncStarted_ = true;
}

void NetworkLink::sleep() {
    WiFi.disconnect(true);
    WiFi.mode(WIFI_OFF);
}

bool NetworkLink::connected() const {
    return WiFi.status() == WL_CONNECTED;
}

std::int32_t NetworkLink::rssi() const {
    return connected() ? WiFi.RSSI() : 0;
}

bool NetworkLink::timeKnown() const {
    return std::time(nullptr) > static_cast<std::time_t>(network::VALID_TIME_AFTER);
}

std::uint32_t NetworkLink::now() const {
    return static_cast<std::uint32_t>(std::time(nullptr));
}

std::string NetworkLink::localClock() const {
    if (!timeKnown()) {
        return "--:--";
    }
    const std::time_t moment = std::time(nullptr);
    std::tm local{};
    localtime_r(&moment, &local);
    char text[CLOCK_TEXT];
    std::strftime(text, sizeof(text), "%H:%M", &local);
    return text;
}

}
