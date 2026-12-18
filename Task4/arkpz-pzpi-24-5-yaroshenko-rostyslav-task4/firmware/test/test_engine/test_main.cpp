#include <unity.h>

#include <cmath>
#include <limits>

#include "Constants.h"
#include "MonitorEngine.h"

using namespace likolens;

namespace {

constexpr std::uint32_t START = 1766000000;
constexpr float NAN_VALUE = std::numeric_limits<float>::quiet_NaN();

DeviceSettings fridgeSettings() {
    DeviceSettings settings = defaultSettings("LL-ESP32-0001");
    settings.temperatureMinC = 2.0F;
    settings.temperatureMaxC = 8.0F;
    settings.humidityMax = 60.0F;
    return settings;
}

CycleReport measure(MonitorEngine& engine, float temperature, float humidity, std::uint32_t now) {
    const float temperatures[] = {temperature, temperature, temperature};
    const float humidities[] = {humidity, humidity, humidity};
    const float light[] = {0.0F, 0.0F, 0.0F};
    return engine.process({temperatures, humidities, light, 3}, now);
}

CycleReport quiet() {
    CycleReport report{};
    report.severity = Severity::None;
    return report;
}

}

void setUp() {}

void tearDown() {}

void test_normal_cycle_builds_reading() {
    DeviceSettings settings = fridgeSettings();
    settings.temperatureOffsetC = -0.5F;
    settings.humidityOffset = 2.0F;
    MonitorEngine engine(settings);
    const CycleReport report = measure(engine, 5.5F, 48.0F, START);
    TEST_ASSERT_TRUE(report.valid);
    TEST_ASSERT_EQUAL_FLOAT(5.0F, report.reading.temperatureC);
    TEST_ASSERT_EQUAL_FLOAT(50.0F, report.reading.humidity);
    TEST_ASSERT_EQUAL_UINT32(START, report.reading.measuredAt);
    TEST_ASSERT_FLOAT_WITHIN(0.05F, -4.6F, report.dewPointC);
    TEST_ASSERT_FALSE(report.condensation);
    TEST_ASSERT_EQUAL(Severity::None, report.severity);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, report.nextIntervalS);
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 5.0F, *report.meanKineticC);
}

void test_excursion_shortens_interval() {
    MonitorEngine engine(fridgeSettings());
    measure(engine, 11.0F, 50.0F, START);
    measure(engine, 11.0F, 50.0F, START + 60);
    const CycleReport report = measure(engine, 12.0F, 50.0F, START + 120);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, report.temperatureEvent);
    TEST_ASSERT_EQUAL(Severity::Critical, report.severity);
    TEST_ASSERT_TRUE(report.severityChanged);
    TEST_ASSERT_EQUAL_UINT32(monitoring::EXCURSION_INTERVAL_S, report.nextIntervalS);
    const CycleReport recovered = measure(engine, 5.0F, 50.0F, START + 135);
    TEST_ASSERT_EQUAL(ExcursionEvent::Cleared, recovered.temperatureEvent);
    TEST_ASSERT_EQUAL(Severity::None, recovered.severity);
    TEST_ASSERT_TRUE(recovered.severityChanged);
}

void test_humidity_excursion_counts_towards_severity() {
    MonitorEngine engine(fridgeSettings());
    measure(engine, 5.0F, 90.0F, START);
    measure(engine, 5.0F, 90.0F, START + 60);
    const CycleReport report = measure(engine, 5.0F, 90.0F, START + 120);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, report.humidityEvent);
    TEST_ASSERT_EQUAL(Severity::Critical, report.severity);
    TEST_ASSERT_TRUE(report.condensation);
}

void test_failed_sensor_gives_invalid_report() {
    MonitorEngine engine(fridgeSettings());
    const float bad[] = {NAN_VALUE, NAN_VALUE, NAN_VALUE};
    const CycleReport report = engine.process({bad, bad, bad, 3}, START);
    TEST_ASSERT_FALSE(report.valid);
    TEST_ASSERT_EQUAL_UINT32(defaults::MEASURE_INTERVAL_S, report.nextIntervalS);
}

void test_missing_humidity_keeps_temperature() {
    MonitorEngine engine(fridgeSettings());
    const float temperatures[] = {5.0F, 5.0F, 5.0F};
    const float bad[] = {NAN_VALUE, NAN_VALUE, NAN_VALUE};
    const CycleReport report = engine.process({temperatures, bad, bad, 3}, START);
    TEST_ASSERT_TRUE(report.valid);
    TEST_ASSERT_TRUE(std::isnan(report.reading.humidity));
    TEST_ASSERT_TRUE(std::isnan(report.dewPointC));
}

void test_reconfigure_applies_new_limits() {
    MonitorEngine engine(fridgeSettings());
    DeviceSettings room = fridgeSettings();
    room.temperatureMinC = 15.0F;
    room.temperatureMaxC = 25.0F;
    room.measureIntervalS = 300;
    engine.reconfigure(room);
    for (std::uint32_t index = 0; index < 3; ++index) {
        measure(engine, 20.0F, 40.0F, START + index * 300);
    }
    TEST_ASSERT_EQUAL(Severity::None, engine.severity());
    TEST_ASSERT_EQUAL_UINT32(300, measure(engine, 20.0F, 40.0F, START + 900).nextIntervalS);
}

void test_alarm_policy_patterns() {
    AlarmPolicy policy;
    TEST_ASSERT_FALSE(policy.evaluate(Severity::None, false, true, START, 0).alarmLed);
    TEST_ASSERT_TRUE(policy.evaluate(Severity::None, true, true, START, 0).alarmLed);
    const IndicatorState warning = policy.evaluate(Severity::Warning, false, true, START, 0);
    TEST_ASSERT_TRUE(warning.alarmLed);
    TEST_ASSERT_FALSE(warning.buzzer);
    TEST_ASSERT_TRUE(policy.evaluate(Severity::Critical, false, true, START, 0).buzzer);
    TEST_ASSERT_FALSE(policy.evaluate(Severity::Critical, false, true, START, alarm::CRITICAL_BLINK_MS / 2 + 1).buzzer);
    TEST_ASSERT_FALSE(policy.evaluate(Severity::Critical, false, false, START, 0).buzzer);
}

void test_mute_lasts_until_timeout_or_recovery() {
    AlarmPolicy policy;
    policy.mute(START);
    TEST_ASSERT_FALSE(policy.evaluate(Severity::Critical, false, true, START + 60, 0).buzzer);
    TEST_ASSERT_TRUE(policy.evaluate(Severity::Critical, false, true, START + alarm::MUTE_DURATION_S, 0).buzzer);
    policy.mute(START);
    policy.evaluate(Severity::None, false, true, START + 60, 0);
    TEST_ASSERT_FALSE(policy.muted(START + 61));
}

void test_upload_scheduler_rules() {
    UploadScheduler scheduler;
    TEST_ASSERT_FALSE(scheduler.due(START, 0, quiet(), 300));
    TEST_ASSERT_TRUE(scheduler.due(START, 1, quiet(), 300));
    scheduler.uploaded(START);
    TEST_ASSERT_FALSE(scheduler.due(START + 60, 1, quiet(), 300));
    TEST_ASSERT_TRUE(scheduler.due(START + 300, 5, quiet(), 300));
    TEST_ASSERT_TRUE(scheduler.due(START + 60, buffering::UPLOAD_BATCH_MAX, quiet(), 300));
    CycleReport alarm = quiet();
    alarm.severity = Severity::Warning;
    TEST_ASSERT_TRUE(scheduler.due(START + 60, 1, alarm, 300));
}

void test_backoff_grows_and_caps() {
    Backoff backoff(1000, 8000, 0.2F);
    TEST_ASSERT_EQUAL_UINT32(1000, backoff.nextDelayMs(0.0F));
    TEST_ASSERT_EQUAL_UINT32(2000, backoff.nextDelayMs(0.0F));
    TEST_ASSERT_EQUAL_UINT32(3200, backoff.nextDelayMs(1.0F));
    TEST_ASSERT_EQUAL_UINT32(8000, backoff.nextDelayMs(0.0F));
    for (int index = 0; index < 40; ++index) {
        backoff.nextDelayMs(0.0F);
    }
    TEST_ASSERT_EQUAL_UINT32(8000, backoff.nextDelayMs(0.0F));
    backoff.reset();
    TEST_ASSERT_EQUAL_UINT32(0, backoff.attempts());
    TEST_ASSERT_EQUAL_UINT32(1000, backoff.nextDelayMs(0.0F));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_normal_cycle_builds_reading);
    RUN_TEST(test_excursion_shortens_interval);
    RUN_TEST(test_humidity_excursion_counts_towards_severity);
    RUN_TEST(test_failed_sensor_gives_invalid_report);
    RUN_TEST(test_missing_humidity_keeps_temperature);
    RUN_TEST(test_reconfigure_applies_new_limits);
    RUN_TEST(test_alarm_policy_patterns);
    RUN_TEST(test_mute_lasts_until_timeout_or_recovery);
    RUN_TEST(test_upload_scheduler_rules);
    RUN_TEST(test_backoff_grows_and_caps);
    return UNITY_END();
}
