#pragma once

#include <string>

namespace likolens {

class ConfigSink {
public:
    virtual ~ConfigSink() = default;

    virtual void signedConfig(const std::string& payload) = 0;
    virtual void trustedConfig(const std::string& body) = 0;
};

class Uplink {
public:
    virtual ~Uplink() = default;

    virtual bool connect() = 0;
    virtual bool connected() = 0;
    virtual void poll() = 0;
    virtual bool sendTelemetry(const std::string& body) = 0;
    virtual bool sendStatus(const std::string& body) = 0;
    virtual void disconnect() = 0;
    virtual const char* name() const = 0;
};

}
