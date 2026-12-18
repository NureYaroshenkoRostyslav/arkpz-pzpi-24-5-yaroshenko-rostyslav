#include <unity.h>

#include "Constants.h"
#include "ExcursionDetector.h"

using namespace likolens;

namespace {

constexpr std::uint32_t START = 1766000000;
constexpr std::uint32_t MINUTE = 60;

ExcursionDetector fridge() {
    return ExcursionDetector(temperatureRules(2.0F, 8.0F));
}

}

void setUp() {}

void tearDown() {}

void test_values_inside_range_do_nothing() {
    ExcursionDetector detector = fridge();
    for (std::uint32_t index = 0; index < 5; ++index) {
        TEST_ASSERT_EQUAL(ExcursionEvent::None, detector.update(5.0F, START + index * MINUTE));
    }
    TEST_ASSERT_FALSE(detector.active());
}

void test_short_spike_is_filtered_out() {
    ExcursionDetector detector = fridge();
    detector.update(9.0F, START);
    detector.update(9.5F, START + MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::None, detector.update(6.0F, START + 2 * MINUTE));
    TEST_ASSERT_EQUAL(ExcursionEvent::None, detector.update(9.0F, START + 3 * MINUTE));
    TEST_ASSERT_FALSE(detector.active());
}

void test_three_readings_open_warning() {
    ExcursionDetector detector = fridge();
    detector.update(9.0F, START);
    detector.update(9.5F, START + MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, detector.update(9.2F, START + 2 * MINUTE));
    TEST_ASSERT_EQUAL(Severity::Warning, detector.state().severity);
    TEST_ASSERT_EQUAL_UINT32(START, detector.state().startedAt);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 1.5F, detector.state().maxDeviation);
}

void test_large_deviation_is_critical() {
    ExcursionDetector detector = fridge();
    detector.update(11.0F, START);
    detector.update(12.0F, START + MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, detector.update(11.5F, START + 2 * MINUTE));
    TEST_ASSERT_EQUAL(Severity::Critical, detector.state().severity);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 4.0F, detector.state().maxDeviation);
}

void test_long_warning_escalates_to_critical() {
    ExcursionDetector detector = fridge();
    detector.update(9.0F, START);
    detector.update(9.0F, START + MINUTE);
    detector.update(9.0F, START + 2 * MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::None, detector.update(9.0F, START + 20 * MINUTE));
    TEST_ASSERT_EQUAL(ExcursionEvent::Escalated, detector.update(9.0F, START + 31 * MINUTE));
    TEST_ASSERT_EQUAL(Severity::Critical, detector.state().severity);
    TEST_ASSERT_EQUAL_UINT32(31 * MINUTE, detector.state().durationS);
}

void test_freezing_cold_chain_drug_is_critical() {
    ExcursionDetector detector = fridge();
    detector.update(1.0F, START);
    detector.update(0.5F, START + MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, detector.update(-0.5F, START + 2 * MINUTE));
    TEST_ASSERT_EQUAL(Severity::Critical, detector.state().severity);
}

void test_room_storage_has_no_freeze_rule() {
    ExcursionDetector detector(temperatureRules(-5.0F, 25.0F));
    detector.update(-5.5F, START);
    detector.update(-5.5F, START + MINUTE);
    detector.update(-5.5F, START + 2 * MINUTE);
    TEST_ASSERT_EQUAL(Severity::Warning, detector.state().severity);
}

void test_clearing_needs_hysteresis() {
    ExcursionDetector detector = fridge();
    detector.update(9.0F, START);
    detector.update(9.0F, START + MINUTE);
    detector.update(9.0F, START + 2 * MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::None, detector.update(7.8F, START + 3 * MINUTE));
    TEST_ASSERT_TRUE(detector.active());
    TEST_ASSERT_EQUAL(ExcursionEvent::Cleared, detector.update(7.4F, START + 4 * MINUTE));
    TEST_ASSERT_FALSE(detector.active());
}

void test_humidity_rules_have_only_upper_limit() {
    ExcursionDetector detector(humidityRules(60.0F));
    detector.update(10.0F, START);
    TEST_ASSERT_FALSE(detector.active());
    detector.update(75.0F, START + MINUTE);
    detector.update(75.0F, START + 2 * MINUTE);
    TEST_ASSERT_EQUAL(ExcursionEvent::Started, detector.update(75.0F, START + 3 * MINUTE));
    TEST_ASSERT_EQUAL(Severity::Critical, detector.state().severity);
}

void test_missing_limits_never_alarm() {
    ExcursionDetector detector(humidityRules(std::nullopt));
    for (std::uint32_t index = 0; index < 4; ++index) {
        detector.update(99.0F, START + index * MINUTE);
    }
    TEST_ASSERT_FALSE(detector.active());
}

void test_severity_names() {
    TEST_ASSERT_EQUAL_STRING("normal", severityName(Severity::None));
    TEST_ASSERT_EQUAL_STRING("warning", severityName(Severity::Warning));
    TEST_ASSERT_EQUAL_STRING("critical", severityName(Severity::Critical));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_values_inside_range_do_nothing);
    RUN_TEST(test_short_spike_is_filtered_out);
    RUN_TEST(test_three_readings_open_warning);
    RUN_TEST(test_large_deviation_is_critical);
    RUN_TEST(test_long_warning_escalates_to_critical);
    RUN_TEST(test_freezing_cold_chain_drug_is_critical);
    RUN_TEST(test_room_storage_has_no_freeze_rule);
    RUN_TEST(test_clearing_needs_hysteresis);
    RUN_TEST(test_humidity_rules_have_only_upper_limit);
    RUN_TEST(test_missing_limits_never_alarm);
    RUN_TEST(test_severity_names);
    return UNITY_END();
}
