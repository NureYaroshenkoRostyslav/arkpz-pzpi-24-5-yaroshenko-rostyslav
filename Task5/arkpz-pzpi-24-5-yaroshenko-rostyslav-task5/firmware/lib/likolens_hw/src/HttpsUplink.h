#pragma once

#include "Settings.h"
#include "Uplink.h"

namespace likolens {

class HttpsUplink : public Uplink {
public:
    HttpsUplink(const DeviceSettings& settings, ConfigSink& sink);

    bool connect() override;
    bool connected() override;
    void poll() override;
    bool sendTelemetry(const std::string& body) override;
    bool sendStatus(const std::string& body) override;
    void disconnect() override;
    const char* name() const override;

private:
    const DeviceSettings& settings_;
    ConfigSink& sink_;
};

}
