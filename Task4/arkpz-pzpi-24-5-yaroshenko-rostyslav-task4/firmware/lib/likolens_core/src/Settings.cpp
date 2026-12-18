#include "Settings.h"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#include "Constants.h"

namespace likolens {

namespace {

constexpr const char* NONE = "none";
constexpr const char* ON = "on";
constexpr const char* OFF = "off";
constexpr const char* MQTT = "mqtt";
constexpr const char* HTTPS = "https";
constexpr std::size_t NUMBER_TEXT_MAX = 24;

SettingResult accepted() {
    return {true, "ok"};
}

SettingResult rejected(const std::string& reason) {
    return {false, reason};
}

std::optional<std::uint32_t> parseUnsigned(const std::string& text) {
    if (text.empty() || text.size() > NUMBER_TEXT_MAX || text.front() == '-') {
        return std::nullopt;
    }
    errno = 0;
    char* end = nullptr;
    const unsigned long value = std::strtoul(text.c_str(), &end, 10);
    if (errno != 0 || end == nullptr || *end != '\0' || value > UINT32_MAX) {
        return std::nullopt;
    }
    return static_cast<std::uint32_t>(value);
}

std::optional<float> parseFloat(const std::string& text) {
    if (text.empty() || text.size() > NUMBER_TEXT_MAX) {
        return std::nullopt;
    }
    errno = 0;
    char* end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (errno != 0 || end == nullptr || *end != '\0' || !std::isfinite(value)) {
        return std::nullopt;
    }
    return value;
}

std::optional<bool> parseSwitch(const std::string& text) {
    if (text == ON || text == "true" || text == "1") {
        return true;
    }
    if (text == OFF || text == "false" || text == "0") {
        return false;
    }
    return std::nullopt;
}

std::string formatFloat(float value) {
    char text[NUMBER_TEXT_MAX];
    std::snprintf(text, sizeof(text), "%.2f", static_cast<double>(value));
    return text;
}

std::string formatOptional(const std::optional<float>& value) {
    return value ? formatFloat(*value) : NONE;
}

std::string formatSwitch(bool value) {
    return value ? ON : OFF;
}

SettingResult assignRange(std::uint32_t& target, const std::string& text, std::uint32_t min, std::uint32_t max) {
    const auto value = parseUnsigned(text);
    if (!value || *value < min || *value > max) {
        return rejected("expected integer " + std::to_string(min) + ".." + std::to_string(max));
    }
    target = *value;
    return accepted();
}

SettingResult assignFloat(float& target, const std::string& text, float limit) {
    const auto value = parseFloat(text);
    if (!value || std::fabs(*value) > limit) {
        return rejected("expected number -" + formatFloat(limit) + ".." + formatFloat(limit));
    }
    target = *value;
    return accepted();
}

SettingResult assignOptional(std::optional<float>& target, const std::string& text, float min, float max) {
    if (text == NONE) {
        target.reset();
        return accepted();
    }
    const auto value = parseFloat(text);
    if (!value || *value < min || *value > max) {
        return rejected("expected number " + formatFloat(min) + ".." + formatFloat(max) + " or none");
    }
    target = *value;
    return accepted();
}

SettingResult assignSwitch(bool& target, const std::string& text) {
    const auto value = parseSwitch(text);
    if (!value) {
        return rejected("expected on or off");
    }
    target = *value;
    return accepted();
}

SettingResult assignText(std::string& target, const std::string& text, std::size_t maxLength, bool allowEmpty) {
    if ((!allowEmpty && text.empty()) || text.size() > maxLength) {
        return rejected("expected text up to " + std::to_string(maxLength) + " characters");
    }
    target = text;
    return accepted();
}

const std::vector<SettingField> FIELDS{
    {"ssid", "Wi-Fi network name", false,
     [](DeviceSettings& s, const std::string& v) { return assignText(s.wifiSsid, v, limits::SSID_MAX_LENGTH, false); },
     [](const DeviceSettings& s) { return s.wifiSsid; }},
    {"wifi_pass", "Wi-Fi password", true,
     [](DeviceSettings& s, const std::string& v) {
         return assignText(s.wifiPassword, v, limits::PASSWORD_MAX_LENGTH, true);
     },
     [](const DeviceSettings& s) { return s.wifiPassword; }},
    {"transport", "uplink protocol: mqtt or https", false,
     [](DeviceSettings& s, const std::string& v) {
         if (v != MQTT && v != HTTPS) {
             return rejected("expected mqtt or https");
         }
         s.transport = v == MQTT ? Transport::Mqtt : Transport::Https;
         return accepted();
     },
     [](const DeviceSettings& s) { return std::string(s.transport == Transport::Mqtt ? MQTT : HTTPS); }},
    {"broker", "MQTT broker host", false,
     [](DeviceSettings& s, const std::string& v) { return assignText(s.brokerHost, v, limits::HOST_MAX_LENGTH, false); },
     [](const DeviceSettings& s) { return s.brokerHost; }},
    {"port", "MQTT broker port", false,
     [](DeviceSettings& s, const std::string& v) { return assignRange(s.brokerPort, v, 1, limits::BROKER_PORT_MAX); },
     [](const DeviceSettings& s) { return std::to_string(s.brokerPort); }},
    {"tls", "TLS for the MQTT connection: on or off", false,
     [](DeviceSettings& s, const std::string& v) { return assignSwitch(s.brokerTls, v); },
     [](const DeviceSettings& s) { return formatSwitch(s.brokerTls); }},
    {"api_url", "HTTPS telemetry endpoint", false,
     [](DeviceSettings& s, const std::string& v) { return assignText(s.apiUrl, v, limits::HOST_MAX_LENGTH * 2, false); },
     [](const DeviceSettings& s) { return s.apiUrl; }},
    {"serial", "device serial number", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignText(s.serialNumber, v, limits::SERIAL_MAX_LENGTH, false);
     },
     [](const DeviceSettings& s) { return s.serialNumber; }},
    {"token", "device token issued by the server", true,
     [](DeviceSettings& s, const std::string& v) { return assignText(s.deviceToken, v, limits::TOKEN_MAX_LENGTH, true); },
     [](const DeviceSettings& s) { return s.deviceToken; }},
    {"interval", "measurement interval, s", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignRange(s.measureIntervalS, v, limits::MEASURE_INTERVAL_MIN_S, limits::MEASURE_INTERVAL_MAX_S);
     },
     [](const DeviceSettings& s) { return std::to_string(s.measureIntervalS); }},
    {"upload", "upload interval, s", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignRange(s.uploadIntervalS, v, limits::MEASURE_INTERVAL_MIN_S, limits::UPLOAD_INTERVAL_MAX_S);
     },
     [](const DeviceSettings& s) { return std::to_string(s.uploadIntervalS); }},
    {"t_min", "lowest allowed temperature, C", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignOptional(s.temperatureMinC, v, limits::TEMPERATURE_MIN_C, limits::TEMPERATURE_MAX_C);
     },
     [](const DeviceSettings& s) { return formatOptional(s.temperatureMinC); }},
    {"t_max", "highest allowed temperature, C", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignOptional(s.temperatureMaxC, v, limits::TEMPERATURE_MIN_C, limits::TEMPERATURE_MAX_C);
     },
     [](const DeviceSettings& s) { return formatOptional(s.temperatureMaxC); }},
    {"rh_max", "highest allowed relative humidity, %", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignOptional(s.humidityMax, v, limits::HUMIDITY_MIN, limits::HUMIDITY_MAX);
     },
     [](const DeviceSettings& s) { return formatOptional(s.humidityMax); }},
    {"t_offset", "temperature calibration offset, C", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignFloat(s.temperatureOffsetC, v, limits::CALIBRATION_OFFSET_MAX_C);
     },
     [](const DeviceSettings& s) { return formatFloat(s.temperatureOffsetC); }},
    {"rh_offset", "humidity calibration offset, %", false,
     [](DeviceSettings& s, const std::string& v) {
         return assignFloat(s.humidityOffset, v, limits::CALIBRATION_OFFSET_MAX_RH);
     },
     [](const DeviceSettings& s) { return formatFloat(s.humidityOffset); }},
    {"buzzer", "sound alarm: on or off", false,
     [](DeviceSettings& s, const std::string& v) { return assignSwitch(s.buzzerEnabled, v); },
     [](const DeviceSettings& s) { return formatSwitch(s.buzzerEnabled); }},
    {"power_save", "turn Wi-Fi off between uploads: on or off", false,
     [](DeviceSettings& s, const std::string& v) { return assignSwitch(s.powerSave, v); },
     [](const DeviceSettings& s) { return formatSwitch(s.powerSave); }},
    {"tz", "POSIX time zone for the display", false,
     [](DeviceSettings& s, const std::string& v) { return assignText(s.timezone, v, limits::HOST_MAX_LENGTH, false); },
     [](const DeviceSettings& s) { return s.timezone; }},
    {"cfg_at", "issue time of the last server configuration", false,
     [](DeviceSettings& s, const std::string& v) { return assignRange(s.configIssuedAt, v, 0, UINT32_MAX); },
     [](const DeviceSettings& s) { return std::to_string(s.configIssuedAt); }},
};

}

DeviceSettings defaultSettings(const std::string& serialNumber) {
    return {
        defaults::WIFI_SSID,
        "",
        Transport::Mqtt,
        defaults::BROKER_HOST,
        defaults::BROKER_PORT,
        true,
        defaults::API_URL,
        serialNumber,
        "",
        defaults::MEASURE_INTERVAL_S,
        defaults::UPLOAD_INTERVAL_S,
        defaults::TEMPERATURE_MIN_C,
        defaults::TEMPERATURE_MAX_C,
        defaults::HUMIDITY_MAX,
        0.0F,
        0.0F,
        true,
        false,
        defaults::TIMEZONE,
        0,
    };
}

bool isProvisioned(const DeviceSettings& settings) {
    return !settings.wifiSsid.empty() && !settings.serialNumber.empty() && !settings.deviceToken.empty();
}

const std::vector<SettingField>& settingFields() {
    return FIELDS;
}

const SettingField* findSettingField(const std::string& name) {
    for (const SettingField& field : FIELDS) {
        if (name == field.name) {
            return &field;
        }
    }
    return nullptr;
}

SettingResult validateSettings(const DeviceSettings& settings) {
    if (settings.temperatureMinC && settings.temperatureMaxC && *settings.temperatureMinC >= *settings.temperatureMaxC) {
        return rejected("t_min must be lower than t_max");
    }
    return accepted();
}

SettingsRepository::SettingsRepository(KeyValueStore& store) : store_(store) {}

DeviceSettings SettingsRepository::load(const std::string& serialNumber) const {
    const DeviceSettings fallback = defaultSettings(serialNumber);
    DeviceSettings settings = fallback;
    for (const SettingField& field : FIELDS) {
        const auto stored = store_.get(field.name);
        if (stored) {
            DeviceSettings candidate = settings;
            if (field.assign(candidate, *stored).ok) {
                settings = candidate;
            }
        }
    }
    if (!validateSettings(settings).ok) {
        settings.temperatureMinC = fallback.temperatureMinC;
        settings.temperatureMaxC = fallback.temperatureMaxC;
    }
    return settings;
}

bool SettingsRepository::save(const DeviceSettings& settings) {
    bool saved = true;
    for (const SettingField& field : FIELDS) {
        saved = store_.put(field.name, field.format(settings)) && saved;
    }
    return saved;
}

bool SettingsRepository::erase() {
    return store_.clear();
}

SettingsEditor::SettingsEditor(DeviceSettings& settings, SettingsRepository& repository)
    : settings_(settings), repository_(repository) {}

SettingResult SettingsEditor::set(const std::string& name, const std::string& value) {
    const SettingField* field = findSettingField(name);
    if (field == nullptr) {
        return rejected("unknown setting " + name);
    }
    DeviceSettings candidate = settings_;
    const SettingResult assigned = field->assign(candidate, value);
    if (!assigned.ok) {
        return assigned;
    }
    const SettingResult consistent = validateSettings(candidate);
    if (!consistent.ok) {
        return consistent;
    }
    settings_ = candidate;
    if (!repository_.save(settings_)) {
        return rejected("changed in memory but not saved to flash");
    }
    return accepted();
}

std::string SettingsEditor::describe(const std::string& name) const {
    const SettingField* field = findSettingField(name);
    if (field == nullptr) {
        return "";
    }
    return field->secret && !field->format(settings_).empty() ? console::MASK : field->format(settings_);
}

std::vector<std::pair<std::string, std::string>> SettingsEditor::snapshot() const {
    std::vector<std::pair<std::string, std::string>> values;
    values.reserve(FIELDS.size());
    for (const SettingField& field : FIELDS) {
        values.emplace_back(field.name, describe(field.name));
    }
    return values;
}

}
