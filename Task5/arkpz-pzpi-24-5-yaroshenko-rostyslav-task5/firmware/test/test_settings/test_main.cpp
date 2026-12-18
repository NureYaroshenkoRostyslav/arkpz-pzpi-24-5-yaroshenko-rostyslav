#include <unity.h>

#include "../support/Fakes.h"
#include "Constants.h"
#include "Settings.h"

using namespace likolens;
using likolens::testing::MemoryStore;

namespace {
const std::string SERIAL = "LL-ESP32-0001";
}

void setUp() {}

void tearDown() {}

void test_defaults_are_safe() {
    const DeviceSettings settings = defaultSettings(SERIAL);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, settings.measureIntervalS);
    TEST_ASSERT_TRUE(settings.brokerTls);
    TEST_ASSERT_FALSE(isProvisioned(settings));
    TEST_ASSERT_TRUE(validateSettings(settings).ok);
}

void test_editor_saves_valid_values() {
    MemoryStore store;
    SettingsRepository repository(store);
    DeviceSettings settings = defaultSettings(SERIAL);
    SettingsEditor editor(settings, repository);
    TEST_ASSERT_TRUE(editor.set("interval", "30").ok);
    TEST_ASSERT_TRUE(editor.set("t_min", "2").ok);
    TEST_ASSERT_TRUE(editor.set("transport", "https").ok);
    TEST_ASSERT_TRUE(editor.set("rh_max", "none").ok);
    TEST_ASSERT_EQUAL_UINT32(30, settings.measureIntervalS);
    TEST_ASSERT_EQUAL(Transport::Https, settings.transport);
    TEST_ASSERT_FALSE(settings.humidityMax.has_value());
    TEST_ASSERT_EQUAL_STRING("30", store.values["interval"].c_str());
}

void test_editor_rejects_invalid_values() {
    MemoryStore store;
    SettingsRepository repository(store);
    DeviceSettings settings = defaultSettings(SERIAL);
    SettingsEditor editor(settings, repository);
    TEST_ASSERT_FALSE(editor.set("interval", "5").ok);
    TEST_ASSERT_FALSE(editor.set("interval", "abc").ok);
    TEST_ASSERT_FALSE(editor.set("interval", "-30").ok);
    TEST_ASSERT_FALSE(editor.set("port", "70000").ok);
    TEST_ASSERT_FALSE(editor.set("t_offset", "9").ok);
    TEST_ASSERT_FALSE(editor.set("buzzer", "maybe").ok);
    TEST_ASSERT_FALSE(editor.set("ssid", "").ok);
    TEST_ASSERT_FALSE(editor.set("colour", "red").ok);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, settings.measureIntervalS);
    TEST_ASSERT_TRUE(store.values.empty());
}

void test_cross_field_rule_for_temperature_range() {
    MemoryStore store;
    SettingsRepository repository(store);
    DeviceSettings settings = defaultSettings(SERIAL);
    SettingsEditor editor(settings, repository);
    const SettingResult result = editor.set("t_min", "30");
    TEST_ASSERT_FALSE(result.ok);
    TEST_ASSERT_EQUAL_STRING("t_min must be lower than t_max", result.message.c_str());
}

void test_secrets_are_masked() {
    MemoryStore store;
    SettingsRepository repository(store);
    DeviceSettings settings = defaultSettings(SERIAL);
    SettingsEditor editor(settings, repository);
    TEST_ASSERT_EQUAL_STRING("", editor.describe("token").c_str());
    editor.set("token", "secret-value");
    TEST_ASSERT_EQUAL_STRING(console::MASK, editor.describe("token").c_str());
    for (const auto& [name, value] : editor.snapshot()) {
        TEST_ASSERT_TRUE(value.find("secret-value") == std::string::npos);
    }
}

void test_repository_round_trip() {
    MemoryStore store;
    SettingsRepository repository(store);
    DeviceSettings settings = defaultSettings(SERIAL);
    settings.measureIntervalS = 120;
    settings.temperatureMinC = 2.0F;
    settings.temperatureMaxC = 8.0F;
    settings.humidityMax.reset();
    settings.deviceToken = "abc";
    settings.buzzerEnabled = false;
    TEST_ASSERT_TRUE(repository.save(settings));
    const DeviceSettings loaded = repository.load(SERIAL);
    TEST_ASSERT_EQUAL_UINT32(120, loaded.measureIntervalS);
    TEST_ASSERT_EQUAL_FLOAT(8.0F, *loaded.temperatureMaxC);
    TEST_ASSERT_FALSE(loaded.humidityMax.has_value());
    TEST_ASSERT_EQUAL_STRING("abc", loaded.deviceToken.c_str());
    TEST_ASSERT_FALSE(loaded.buzzerEnabled);
}

void test_range_above_defaults_survives_reload() {
    MemoryStore store;
    store.values["t_min"] = "30.00";
    store.values["t_max"] = "40.00";
    const DeviceSettings loaded = SettingsRepository(store).load(SERIAL);
    TEST_ASSERT_EQUAL_FLOAT(30.0F, *loaded.temperatureMinC);
    TEST_ASSERT_EQUAL_FLOAT(40.0F, *loaded.temperatureMaxC);
}

void test_corrupt_stored_values_fall_back_to_defaults() {
    MemoryStore store;
    store.values["interval"] = "garbage";
    store.values["t_min"] = "30";
    store.values["t_max"] = "10";
    const DeviceSettings loaded = SettingsRepository(store).load(SERIAL);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, loaded.measureIntervalS);
    TEST_ASSERT_EQUAL_FLOAT(defaults::TEMPERATURE_MIN_C, *loaded.temperatureMinC);
    TEST_ASSERT_EQUAL_FLOAT(defaults::TEMPERATURE_MAX_C, *loaded.temperatureMaxC);
}

void test_erase_clears_store() {
    MemoryStore store;
    SettingsRepository repository(store);
    repository.save(defaultSettings(SERIAL));
    TEST_ASSERT_TRUE(repository.erase());
    TEST_ASSERT_TRUE(store.values.empty());
}

void test_setting_names_fit_nvs_keys() {
    for (const SettingField& field : settingFields()) {
        TEST_ASSERT_TRUE(std::string(field.name).size() <= 15);
    }
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_defaults_are_safe);
    RUN_TEST(test_editor_saves_valid_values);
    RUN_TEST(test_editor_rejects_invalid_values);
    RUN_TEST(test_cross_field_rule_for_temperature_range);
    RUN_TEST(test_secrets_are_masked);
    RUN_TEST(test_repository_round_trip);
    RUN_TEST(test_range_above_defaults_survives_reload);
    RUN_TEST(test_corrupt_stored_values_fall_back_to_defaults);
    RUN_TEST(test_erase_clears_store);
    RUN_TEST(test_setting_names_fit_nvs_keys);
    return UNITY_END();
}
