#pragma once

#include <cstdint>
#include <string>

#include "MonitorEngine.h"
#include "Settings.h"

namespace likolens {

class NetworkLink {
public:
    NetworkLink();

    void configure(const DeviceSettings& settings);
    bool ensureConnected(std::uint32_t nowMs);
    void sleep();
    bool connected() const;
    std::int32_t rssi() const;
    bool timeKnown() const;
    std::uint32_t now() const;
    std::string localClock() const;

private:
    void startTimeSync();

    std::string ssid_;
    std::string password_;
    std::string timezone_;
    Backoff backoff_;
    std::uint32_t retryAt_;
    bool timeSyncStarted_;
};

}
