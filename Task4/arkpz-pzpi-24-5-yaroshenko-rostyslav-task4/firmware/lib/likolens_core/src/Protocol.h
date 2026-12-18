#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "Crypto.h"
#include "ExcursionDetector.h"
#include "ReadingLog.h"
#include "Settings.h"

namespace likolens {

struct DeviceStatus {
    std::uint8_t batteryLevel;
    std::int32_t rssiDbm;
    std::uint32_t uptimeS;
    std::uint32_t buffered;
    Severity alarm;
    std::optional<float> meanKineticC;
};

struct SignedMessage {
    std::string body;
    std::string signature;
};

struct ConfigUpdate {
    std::uint32_t issuedAt;
    std::optional<std::uint32_t> measureIntervalS;
    std::optional<float> temperatureMinC;
    std::optional<float> temperatureMaxC;
    std::optional<float> humidityMax;
    bool hasTemperatureMin;
    bool hasTemperatureMax;
    bool hasHumidityMax;
};

enum class ConfigOutcome : std::uint8_t { Applied, Unchanged, Rejected };

struct ConfigResult {
    ConfigOutcome outcome;
    std::string reason;
    std::vector<std::string> changed;
};

std::string formatIso8601(std::uint32_t unixTime);

std::string topicFor(const std::string& serialNumber, const char* suffix);

std::string encodeTelemetry(const Reading* readings, std::size_t count, std::uint8_t batteryLevel,
                            std::uint32_t sentAt);

std::string encodeStatus(const DeviceStatus& status, std::uint32_t sentAt);

std::string seal(const MessageSigner& signer, const std::string& topic, const std::string& body);

std::optional<SignedMessage> unseal(const std::string& payload);

std::optional<ConfigUpdate> decodeConfig(const std::string& body);

ConfigResult applyConfig(DeviceSettings& settings, const ConfigUpdate& update);

class ConfigReceiver {
public:
    ConfigReceiver(const MessageSigner& signer, std::string topic);

    ConfigResult receive(DeviceSettings& settings, const std::string& payload, std::uint32_t now) const;

private:
    const MessageSigner& signer_;
    std::string topic_;
};

}
