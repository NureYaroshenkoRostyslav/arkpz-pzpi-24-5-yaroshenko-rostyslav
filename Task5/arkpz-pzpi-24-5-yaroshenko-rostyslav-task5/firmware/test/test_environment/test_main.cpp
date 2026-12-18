#include <unity.h>

#include "Constants.h"
#include "Environment.h"

using namespace likolens;

void setUp() {}

void tearDown() {}

void test_dew_point_matches_magnus_formula() {
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 16.69F, dewPointC(25.0F, 60.0F));
    TEST_ASSERT_FLOAT_WITHIN(0.01F, -5.12F, dewPointC(5.0F, 48.0F));
}

void test_dew_point_equals_temperature_at_saturation() {
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 20.0F, dewPointC(20.0F, 100.0F));
}

void test_absolute_humidity_in_grams_per_cubic_metre() {
    TEST_ASSERT_FLOAT_WITHIN(0.05F, 13.78F, absoluteHumidity(25.0F, 60.0F));
}

void test_condensation_risk_uses_margin() {
    TEST_ASSERT_TRUE(condensationRisk(5.0F, 3.5F, 2.0F));
    TEST_ASSERT_FALSE(condensationRisk(5.0F, -5.0F, 2.0F));
}

void test_lux_from_divider_voltage() {
    TEST_ASSERT_FLOAT_WITHIN(0.5F, 99.66F, luxFromAdc(2048, 4096, 3.3F));
}

void test_lux_extremes_are_clamped() {
    TEST_ASSERT_EQUAL_FLOAT(limits::LIGHT_MAX_LUX, luxFromAdc(0, adc::MAX_VALUE, adc::REFERENCE_V));
    TEST_ASSERT_EQUAL_FLOAT(0.0F, luxFromAdc(adc::MAX_VALUE, adc::MAX_VALUE, adc::REFERENCE_V));
}

void test_battery_voltage_uses_divider() {
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 6.6F, batteryVoltageFromAdc(4095, 4095, 3.3F, 2.0F));
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 3.3F, batteryVoltageFromAdc(9000, 4095, 3.3F, 1.0F));
}

void test_battery_percent_interpolates_discharge_curve() {
    TEST_ASSERT_EQUAL_UINT8(0, batteryPercent(2.9F));
    TEST_ASSERT_EQUAL_UINT8(35, batteryPercent(3.7F));
    TEST_ASSERT_EQUAL_UINT8(28, batteryPercent(3.65F));
    TEST_ASSERT_EQUAL_UINT8(100, batteryPercent(4.3F));
}

void test_battery_gauge_smooths_and_flags_low_level() {
    BatteryGauge gauge(0.5F);
    TEST_ASSERT_FALSE(gauge.isLow(15));
    TEST_ASSERT_EQUAL_UINT8(80, gauge.update(4.0F));
    gauge.update(3.4F);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 3.7F, gauge.voltage());
    gauge.update(3.0F);
    gauge.update(3.0F);
    TEST_ASSERT_TRUE(gauge.isLow(15));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_dew_point_matches_magnus_formula);
    RUN_TEST(test_dew_point_equals_temperature_at_saturation);
    RUN_TEST(test_absolute_humidity_in_grams_per_cubic_metre);
    RUN_TEST(test_condensation_risk_uses_margin);
    RUN_TEST(test_lux_from_divider_voltage);
    RUN_TEST(test_lux_extremes_are_clamped);
    RUN_TEST(test_battery_voltage_uses_divider);
    RUN_TEST(test_battery_percent_interpolates_discharge_curve);
    RUN_TEST(test_battery_gauge_smooths_and_flags_low_level);
    return UNITY_END();
}
