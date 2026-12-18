#include <unity.h>

#include "KineticTemperature.h"

using namespace likolens;

namespace {

constexpr std::uint32_t START = 1766000400;
constexpr std::uint32_t HOUR = 3600;

}

void setUp() {}

void tearDown() {}

void test_constant_temperature_gives_same_mkt() {
    KineticTemperature kinetic;
    for (std::uint32_t index = 0; index < 10; ++index) {
        kinetic.add(5.0F, START + index * 60);
    }
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 5.0F, *kinetic.value(START + 600));
}

void test_mkt_weights_high_temperatures() {
    KineticTemperature kinetic;
    kinetic.add(20.0F, START);
    kinetic.add(30.0F, START + 60);
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 26.26F, *kinetic.value(START + 120));
}

void test_short_heat_spike_raises_mkt_above_mean() {
    KineticTemperature kinetic;
    for (std::uint32_t index = 0; index < 3; ++index) {
        kinetic.add(4.0F, START + index * HOUR);
    }
    kinetic.add(25.0F, START + 3 * HOUR);
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 14.92F, *kinetic.value(START + 3 * HOUR));
    TEST_ASSERT_EQUAL_UINT32(4, kinetic.samples(START + 3 * HOUR));
}

void test_old_hours_leave_the_window() {
    KineticTemperature kinetic;
    kinetic.add(30.0F, START);
    kinetic.add(5.0F, START + 24 * HOUR);
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 5.0F, *kinetic.value(START + 24 * HOUR));
    TEST_ASSERT_EQUAL_UINT32(1, kinetic.samples(START + 24 * HOUR));
}

void test_empty_window_has_no_value() {
    KineticTemperature kinetic;
    TEST_ASSERT_FALSE(kinetic.value(START).has_value());
    kinetic.add(5.0F, START);
    TEST_ASSERT_FALSE(kinetic.value(START + 48 * HOUR).has_value());
}

void test_formula_helpers_are_consistent() {
    const double term = arrheniusTerm(25.0);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 25.0F, static_cast<float>(meanKineticTemperatureC(term * 3, 3)));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_constant_temperature_gives_same_mkt);
    RUN_TEST(test_mkt_weights_high_temperatures);
    RUN_TEST(test_short_heat_spike_raises_mkt_above_mean);
    RUN_TEST(test_old_hours_leave_the_window);
    RUN_TEST(test_empty_window_has_no_value);
    RUN_TEST(test_formula_helpers_are_consistent);
    return UNITY_END();
}
