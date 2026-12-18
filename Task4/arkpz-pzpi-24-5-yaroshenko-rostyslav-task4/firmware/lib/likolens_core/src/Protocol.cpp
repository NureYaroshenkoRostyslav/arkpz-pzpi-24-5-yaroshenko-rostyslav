#include "Protocol.h"

#include <ArduinoJson.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <utility>

#include "Constants.h"

namespace likolens {

namespace {

constexpr std::uint32_t SECONDS_PER_DAY = 86400;
constexpr std::int64_t DAYS_PER_ERA = 146097;
constexpr std::int64_t UNIX_EPOCH_DAYS = 719468;
constexpr std::size_t ISO_BUFFER = 40;
constexpr float DECIMAL_SCALE = 100.0F;

struct CivilDate {
    std::int64_t year;
    unsigned month;
    unsigned day;
};

CivilDate civilFromDays(std::int64_t days) {
    days += UNIX_EPOCH_DAYS;
    const std::int64_t era = (days >= 0 ? days : days - (DAYS_PER_ERA - 1)) / DAYS_PER_ERA;
    const auto dayOfEra = static_cast<unsigned>(days - era * DAYS_PER_ERA);
    const unsigned yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365;
    const unsigned dayOfYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100);
    const unsigned shiftedMonth = (5 * dayOfYear + 2) / 153;
    const unsigned day = dayOfYear - (153 * shiftedMonth + 2) / 5 + 1;
    const unsigned month = shiftedMonth < 10 ? shiftedMonth + 3 : shiftedMonth - 9;
    const std::int64_t year = static_cast<std::int64_t>(yearOfEra) + era * 400 + (month <= 2 ? 1 : 0);
    return {year, month, day};
}

float rounded(float value) {
    return std::round(value * DECIMAL_SCALE) / DECIMAL_SCALE;
}

void putMeasurement(JsonObject target, const char* key, float value) {
    if (std::isfinite(value)) {
        target[key] = rounded(value);
    } else {
        target[key] = nullptr;
    }
}

std::string serialize(const JsonDocument& document) {
    std::string text;
    serializeJson(document, text);
    return text;
}

bool readOptionalNumber(JsonVariantConst value, std::optional<float>& target) {
    if (value.isNull()) {
        target.reset();
        return true;
    }
    if (!value.is<float>()) {
        return false;
    }
    target = value.as<float>();
    return true;
}

struct ThresholdChange {
    const char* name;
    bool present;
    const std::optional<float>& incoming;
    std::optional<float>& current;
};

ConfigResult rejectedConfig(const std::string& reason) {
    return {ConfigOutcome::Rejected, reason, {}};
}

bool sameOptional(const std::optional<float>& left, const std::optional<float>& right) {
    if (left.has_value() != right.has_value()) {
        return false;
    }
    return !left || std::fabs(*left - *right) < 1.0F / DECIMAL_SCALE;
}

}

std::string formatIso8601(std::uint32_t unixTime) {
    const CivilDate date = civilFromDays(unixTime / SECONDS_PER_DAY);
    const std::uint32_t seconds = unixTime % SECONDS_PER_DAY;
    char text[ISO_BUFFER];
    std::snprintf(text, sizeof(text), "%04lld-%02u-%02uT%02lu:%02lu:%02luZ", static_cast<long long>(date.year),
                  date.month, date.day, static_cast<unsigned long>(seconds / 3600),
                  static_cast<unsigned long>(seconds / 60 % 60), static_cast<unsigned long>(seconds % 60));
    return text;
}

std::string topicFor(const std::string& serialNumber, const char* suffix) {
    return std::string(protocol::TOPIC_ROOT) + serialNumber + suffix;
}

std::string encodeTelemetry(const Reading* readings, std::size_t count, std::uint8_t batteryLevel,
                            std::uint32_t sentAt) {
    JsonDocument document;
    document["sent_at"] = sentAt;
    document["battery_level"] = batteryLevel;
    document["firmware_version"] = firmware::VERSION;
    JsonArray items = document["readings"].to<JsonArray>();
    for (std::size_t index = 0; index < count; ++index) {
        JsonObject item = items.add<JsonObject>();
        item["measured_at"] = formatIso8601(readings[index].measuredAt);
        putMeasurement(item, "temperature_c", readings[index].temperatureC);
        putMeasurement(item, "humidity", readings[index].humidity);
        putMeasurement(item, "light_lux", readings[index].lightLux);
    }
    return serialize(document);
}

std::string encodeStatus(const DeviceStatus& status, std::uint32_t sentAt) {
    JsonDocument document;
    document["sent_at"] = sentAt;
    document["firmware_version"] = firmware::VERSION;
    document["battery_level"] = status.batteryLevel;
    document["rssi_dbm"] = status.rssiDbm;
    document["uptime_s"] = status.uptimeS;
    document["buffered"] = status.buffered;
    document["alarm"] = severityName(status.alarm);
    if (status.meanKineticC) {
        document["mkt_24h_c"] = rounded(*status.meanKineticC);
    } else {
        document["mkt_24h_c"] = nullptr;
    }
    return serialize(document);
}

std::string seal(const MessageSigner& signer, const std::string& topic, const std::string& body) {
    return body + protocol::SIGNATURE_SEPARATOR + signer.sign(topic, body);
}

std::optional<SignedMessage> unseal(const std::string& payload) {
    const std::size_t separator = payload.rfind(protocol::SIGNATURE_SEPARATOR);
    if (separator == std::string::npos) {
        return std::nullopt;
    }
    std::string signature = payload.substr(separator + 1);
    if (signature.size() != protocol::SIGNATURE_HEX_LENGTH) {
        return std::nullopt;
    }
    return SignedMessage{payload.substr(0, separator), std::move(signature)};
}

std::optional<ConfigUpdate> decodeConfig(const std::string& body) {
    JsonDocument document;
    if (deserializeJson(document, body) != DeserializationError::Ok || !document.is<JsonObjectConst>()) {
        return std::nullopt;
    }
    const JsonObjectConst object = document.as<JsonObjectConst>();
    ConfigUpdate update{};
    const JsonVariantConst issuedAt = object["issued_at"];
    if (!issuedAt.isNull()) {
        if (!issuedAt.is<std::uint32_t>()) {
            return std::nullopt;
        }
        update.issuedAt = issuedAt.as<std::uint32_t>();
    }
    const JsonVariantConst interval = object["measure_interval_s"];
    if (!interval.isNull()) {
        if (!interval.is<std::uint32_t>()) {
            return std::nullopt;
        }
        update.measureIntervalS = interval.as<std::uint32_t>();
    }
    update.hasTemperatureMin = !object["temperature_min_c"].isUnbound();
    update.hasTemperatureMax = !object["temperature_max_c"].isUnbound();
    update.hasHumidityMax = !object["humidity_max"].isUnbound();
    const bool numbersValid = readOptionalNumber(object["temperature_min_c"], update.temperatureMinC) &&
                              readOptionalNumber(object["temperature_max_c"], update.temperatureMaxC) &&
                              readOptionalNumber(object["humidity_max"], update.humidityMax);
    if (!numbersValid) {
        return std::nullopt;
    }
    return update;
}

ConfigResult applyConfig(DeviceSettings& settings, const ConfigUpdate& update) {
    DeviceSettings candidate = settings;
    std::vector<std::string> changed;
    if (update.measureIntervalS) {
        const std::uint32_t interval = *update.measureIntervalS;
        if (interval < limits::MEASURE_INTERVAL_MIN_S || interval > limits::MEASURE_INTERVAL_MAX_S) {
            return rejectedConfig("measure_interval_s out of range");
        }
        if (interval != candidate.measureIntervalS) {
            candidate.measureIntervalS = interval;
            changed.emplace_back("interval");
        }
    }
    const ThresholdChange thresholds[] = {
        {"t_min", update.hasTemperatureMin, update.temperatureMinC, candidate.temperatureMinC},
        {"t_max", update.hasTemperatureMax, update.temperatureMaxC, candidate.temperatureMaxC},
        {"rh_max", update.hasHumidityMax, update.humidityMax, candidate.humidityMax},
    };
    for (const ThresholdChange& threshold : thresholds) {
        if (threshold.present && !sameOptional(threshold.incoming, threshold.current)) {
            threshold.current = threshold.incoming;
            changed.emplace_back(threshold.name);
        }
    }
    const bool temperatureValid =
        (!candidate.temperatureMinC || (*candidate.temperatureMinC >= limits::TEMPERATURE_MIN_C &&
                                        *candidate.temperatureMinC <= limits::TEMPERATURE_MAX_C)) &&
        (!candidate.temperatureMaxC || (*candidate.temperatureMaxC >= limits::TEMPERATURE_MIN_C &&
                                        *candidate.temperatureMaxC <= limits::TEMPERATURE_MAX_C));
    const bool humidityValid =
        !candidate.humidityMax ||
        (*candidate.humidityMax >= limits::HUMIDITY_MIN && *candidate.humidityMax <= limits::HUMIDITY_MAX);
    if (!temperatureValid || !humidityValid) {
        return rejectedConfig("threshold out of range");
    }
    const SettingResult consistent = validateSettings(candidate);
    if (!consistent.ok) {
        return rejectedConfig(consistent.message);
    }
    candidate.configIssuedAt = std::max(candidate.configIssuedAt, update.issuedAt);
    settings = candidate;
    if (changed.empty()) {
        return {ConfigOutcome::Unchanged, "", {}};
    }
    return {ConfigOutcome::Applied, "", changed};
}

ConfigReceiver::ConfigReceiver(const MessageSigner& signer, std::string topic)
    : signer_(signer), topic_(std::move(topic)) {}

ConfigResult ConfigReceiver::receive(DeviceSettings& settings, const std::string& payload, std::uint32_t now) const {
    const auto message = unseal(payload);
    if (!message || !signer_.verify(topic_, message->body, message->signature)) {
        return rejectedConfig("bad signature");
    }
    const auto update = decodeConfig(message->body);
    if (!update || update->issuedAt == 0) {
        return rejectedConfig("malformed configuration");
    }
    if (update->issuedAt < settings.configIssuedAt) {
        return rejectedConfig("stale configuration");
    }
    if (update->issuedAt > now + protocol::MAX_CLOCK_SKEW_S) {
        return rejectedConfig("configuration from the future");
    }
    return applyConfig(settings, *update);
}

}
