#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace likolens {

enum class Transport : std::uint8_t { Mqtt, Https };

struct DeviceSettings {
    std::string wifiSsid;
    std::string wifiPassword;
    Transport transport;
    std::string brokerHost;
    std::uint32_t brokerPort;
    bool brokerTls;
    std::string apiUrl;
    std::string serialNumber;
    std::string deviceToken;
    std::uint32_t measureIntervalS;
    std::uint32_t uploadIntervalS;
    std::optional<float> temperatureMinC;
    std::optional<float> temperatureMaxC;
    std::optional<float> humidityMax;
    float temperatureOffsetC;
    float humidityOffset;
    bool buzzerEnabled;
    bool powerSave;
    std::string timezone;
    std::uint32_t configIssuedAt;
};

DeviceSettings defaultSettings(const std::string& serialNumber);

bool isProvisioned(const DeviceSettings& settings);

class KeyValueStore {
public:
    virtual ~KeyValueStore() = default;

    virtual std::optional<std::string> get(const std::string& key) const = 0;
    virtual bool put(const std::string& key, const std::string& value) = 0;
    virtual bool clear() = 0;
};

struct SettingResult {
    bool ok;
    std::string message;
};

struct SettingField {
    const char* name;
    const char* description;
    bool secret;
    SettingResult (*assign)(DeviceSettings& settings, const std::string& value);
    std::string (*format)(const DeviceSettings& settings);
};

const std::vector<SettingField>& settingFields();

const SettingField* findSettingField(const std::string& name);

SettingResult validateSettings(const DeviceSettings& settings);

class SettingsRepository {
public:
    explicit SettingsRepository(KeyValueStore& store);

    DeviceSettings load(const std::string& serialNumber) const;
    bool save(const DeviceSettings& settings);
    bool erase();

private:
    KeyValueStore& store_;
};

class SettingsEditor {
public:
    SettingsEditor(DeviceSettings& settings, SettingsRepository& repository);

    SettingResult set(const std::string& name, const std::string& value);
    std::string describe(const std::string& name) const;
    std::vector<std::pair<std::string, std::string>> snapshot() const;

private:
    DeviceSettings& settings_;
    SettingsRepository& repository_;
};

}
