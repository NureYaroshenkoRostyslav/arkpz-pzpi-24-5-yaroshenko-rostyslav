#pragma once

#include <PubSubClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>

#include "Crypto.h"
#include "Settings.h"
#include "Uplink.h"

namespace likolens {

class MqttUplink : public Uplink {
public:
    MqttUplink(const DeviceSettings& settings, ConfigSink& sink);

    bool connect() override;
    bool connected() override;
    void poll() override;
    bool sendTelemetry(const std::string& body) override;
    bool sendStatus(const std::string& body) override;
    void disconnect() override;
    const char* name() const override;

private:
    bool publish(const std::string& topic, const std::string& body);

    const DeviceSettings& settings_;
    ConfigSink& sink_;
    WiFiClientSecure secure_;
    WiFiClient plain_;
    PubSubClient client_;
};

}
