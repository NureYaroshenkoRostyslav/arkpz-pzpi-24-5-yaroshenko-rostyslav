#include <unity.h>

#include <ArduinoJson.h>

#include <cmath>
#include <limits>
#include <string>

#include "Constants.h"
#include "Protocol.h"

using namespace likolens;

namespace {

constexpr std::uint32_t NOW = 1766000000;
const std::string SERIAL = "LL-ESP32-0001";

std::string configTopic() {
    return topicFor(SERIAL, protocol::CONFIG_TOPIC);
}

std::string signedConfig(const MessageSigner& signer, const std::string& body) {
    return seal(signer, configTopic(), body);
}

DeviceSettings settings() {
    DeviceSettings value = defaultSettings(SERIAL);
    value.configIssuedAt = NOW - 100;
    return value;
}

}

void setUp() {}

void tearDown() {}

void test_iso8601_formatting() {
    TEST_ASSERT_EQUAL_STRING("1970-01-01T00:00:00Z", formatIso8601(0).c_str());
    TEST_ASSERT_EQUAL_STRING("2025-12-17T19:33:20Z", formatIso8601(NOW).c_str());
    TEST_ASSERT_EQUAL_STRING("2028-02-29T23:59:59Z", formatIso8601(1835481599).c_str());
}

void test_topics() {
    TEST_ASSERT_EQUAL_STRING("likolens/v1/devices/LL-ESP32-0001/telemetry",
                             topicFor(SERIAL, protocol::TELEMETRY_TOPIC).c_str());
}

void test_telemetry_matches_server_schema() {
    const Reading readings[] = {
        {NOW, 5.236F, 48.0F, std::numeric_limits<float>::quiet_NaN()},
        {NOW + 60, 5.4F, std::numeric_limits<float>::quiet_NaN(), 12.0F},
    };
    JsonDocument document;
    deserializeJson(document, encodeTelemetry(readings, 2, 87, NOW + 61));
    TEST_ASSERT_EQUAL_UINT32(NOW + 61, document["sent_at"].as<std::uint32_t>());
    TEST_ASSERT_EQUAL_UINT8(87, document["battery_level"].as<std::uint8_t>());
    TEST_ASSERT_EQUAL_STRING(firmware::VERSION, document["firmware_version"].as<const char*>());
    TEST_ASSERT_EQUAL_UINT32(2, document["readings"].size());
    TEST_ASSERT_EQUAL_STRING("2025-12-17T19:33:20Z", document["readings"][0]["measured_at"].as<const char*>());
    TEST_ASSERT_FLOAT_WITHIN(0.0001F, 5.24F, document["readings"][0]["temperature_c"].as<float>());
    TEST_ASSERT_TRUE(document["readings"][0]["light_lux"].isNull());
    TEST_ASSERT_TRUE(document["readings"][1]["humidity"].isNull());
}

void test_status_message() {
    const DeviceStatus status{12, -61, 3600, 4, Severity::Critical, 6.5F};
    JsonDocument document;
    deserializeJson(document, encodeStatus(status, NOW));
    TEST_ASSERT_EQUAL_STRING("critical", document["alarm"].as<const char*>());
    TEST_ASSERT_EQUAL_INT32(-61, document["rssi_dbm"].as<std::int32_t>());
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 6.5F, document["mkt_24h_c"].as<float>());
}

void test_seal_and_unseal_round_trip() {
    const MessageSigner signer("token");
    const std::string payload = seal(signer, "topic", "{\"x\":1}");
    const auto message = unseal(payload);
    TEST_ASSERT_TRUE(message.has_value());
    TEST_ASSERT_EQUAL_STRING("{\"x\":1}", message->body.c_str());
    TEST_ASSERT_TRUE(signer.verify("topic", message->body, message->signature));
    TEST_ASSERT_FALSE(unseal("{\"x\":1}").has_value());
    TEST_ASSERT_FALSE(unseal("{}\nshort").has_value());
}

void test_signed_config_is_applied() {
    const MessageSigner signer("token");
    DeviceSettings target = settings();
    const std::string body =
        "{\"issued_at\":1766000000,\"measure_interval_s\":30,\"temperature_min_c\":2.0,"
        "\"temperature_max_c\":8.0,\"humidity_max\":null}";
    const ConfigResult result = ConfigReceiver(signer, configTopic()).receive(target, signedConfig(signer, body), NOW);
    TEST_ASSERT_EQUAL(ConfigOutcome::Applied, result.outcome);
    TEST_ASSERT_EQUAL_UINT32(4, result.changed.size());
    TEST_ASSERT_EQUAL_UINT32(30, target.measureIntervalS);
    TEST_ASSERT_EQUAL_FLOAT(2.0F, *target.temperatureMinC);
    TEST_ASSERT_FALSE(target.humidityMax.has_value());
    TEST_ASSERT_EQUAL_UINT32(NOW, target.configIssuedAt);
}

void test_older_config_is_stale() {
    const MessageSigner signer("token");
    DeviceSettings target = settings();
    const ConfigReceiver receiver(signer, configTopic());
    receiver.receive(target, signedConfig(signer, "{\"issued_at\":1766000000,\"measure_interval_s\":30}"), NOW);
    const ConfigResult replay =
        receiver.receive(target, signedConfig(signer, "{\"issued_at\":1765999999,\"measure_interval_s\":90}"), NOW);
    TEST_ASSERT_EQUAL(ConfigOutcome::Rejected, replay.outcome);
    TEST_ASSERT_EQUAL_STRING("stale configuration", replay.reason.c_str());
    TEST_ASSERT_EQUAL_UINT32(30, target.measureIntervalS);
}

void test_config_from_same_second_is_applied() {
    const MessageSigner signer("token");
    DeviceSettings target = settings();
    const ConfigReceiver receiver(signer, configTopic());
    receiver.receive(target, signedConfig(signer, "{\"issued_at\":1766000000,\"measure_interval_s\":30}"), NOW);
    const ConfigResult repeated =
        receiver.receive(target, signedConfig(signer, "{\"issued_at\":1766000000,\"measure_interval_s\":30}"), NOW);
    const ConfigResult newer =
        receiver.receive(target, signedConfig(signer, "{\"issued_at\":1766000000,\"measure_interval_s\":45}"), NOW);
    TEST_ASSERT_EQUAL(ConfigOutcome::Unchanged, repeated.outcome);
    TEST_ASSERT_EQUAL(ConfigOutcome::Applied, newer.outcome);
    TEST_ASSERT_EQUAL_UINT32(45, target.measureIntervalS);
}

void test_foreign_signature_is_rejected() {
    DeviceSettings target = settings();
    const std::string payload = signedConfig(MessageSigner("attacker"), "{\"issued_at\":1766000000}");
    const ConfigResult result = ConfigReceiver(MessageSigner("token"), configTopic()).receive(target, payload, NOW);
    TEST_ASSERT_EQUAL(ConfigOutcome::Rejected, result.outcome);
    TEST_ASSERT_EQUAL_STRING("bad signature", result.reason.c_str());
}

void test_config_from_future_is_rejected() {
    const MessageSigner signer("token");
    DeviceSettings target = settings();
    const std::string payload = signedConfig(signer, "{\"issued_at\":1766009999}");
    const ConfigResult result = ConfigReceiver(signer, configTopic()).receive(target, payload, NOW);
    TEST_ASSERT_EQUAL_STRING("configuration from the future", result.reason.c_str());
}

void test_invalid_values_leave_settings_untouched() {
    const MessageSigner signer("token");
    DeviceSettings target = settings();
    const ConfigReceiver receiver(signer, configTopic());
    const std::string tooFast = signedConfig(signer, "{\"issued_at\":1766000000,\"measure_interval_s\":1}");
    TEST_ASSERT_EQUAL(ConfigOutcome::Rejected, receiver.receive(target, tooFast, NOW).outcome);
    const std::string inverted = signedConfig(
        signer, "{\"issued_at\":1766000000,\"temperature_min_c\":9,\"temperature_max_c\":3}");
    TEST_ASSERT_EQUAL(ConfigOutcome::Rejected, receiver.receive(target, inverted, NOW).outcome);
    const std::string text = signedConfig(signer, "{\"issued_at\":1766000000,\"temperature_min_c\":\"cold\"}");
    TEST_ASSERT_EQUAL(ConfigOutcome::Rejected, receiver.receive(target, text, NOW).outcome);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, target.measureIntervalS);
    TEST_ASSERT_EQUAL_UINT32(NOW - 100, target.configIssuedAt);
}

void test_same_values_are_unchanged() {
    DeviceSettings target = settings();
    ConfigUpdate update{};
    update.issuedAt = NOW;
    update.measureIntervalS = target.measureIntervalS;
    TEST_ASSERT_EQUAL(ConfigOutcome::Unchanged, applyConfig(target, update).outcome);
    TEST_ASSERT_EQUAL_UINT32(NOW, target.configIssuedAt);
}

void test_https_config_without_issue_time_is_decoded() {
    const auto update = decodeConfig("{\"measure_interval_s\":120,\"temperature_max_c\":25.0}");
    TEST_ASSERT_TRUE(update.has_value());
    TEST_ASSERT_EQUAL_UINT32(0, update->issuedAt);
    TEST_ASSERT_TRUE(update->hasTemperatureMax);
    TEST_ASSERT_FALSE(update->hasTemperatureMin);
    TEST_ASSERT_FALSE(decodeConfig("[1,2]").has_value());
    TEST_ASSERT_FALSE(decodeConfig("not json").has_value());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_iso8601_formatting);
    RUN_TEST(test_topics);
    RUN_TEST(test_telemetry_matches_server_schema);
    RUN_TEST(test_status_message);
    RUN_TEST(test_seal_and_unseal_round_trip);
    RUN_TEST(test_signed_config_is_applied);
    RUN_TEST(test_older_config_is_stale);
    RUN_TEST(test_config_from_same_second_is_applied);
    RUN_TEST(test_foreign_signature_is_rejected);
    RUN_TEST(test_config_from_future_is_rejected);
    RUN_TEST(test_invalid_values_leave_settings_untouched);
    RUN_TEST(test_same_values_are_unchanged);
    RUN_TEST(test_https_config_without_issue_time_is_decoded);
    return UNITY_END();
}
