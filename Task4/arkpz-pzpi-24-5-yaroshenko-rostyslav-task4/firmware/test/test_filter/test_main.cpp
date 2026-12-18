#include <unity.h>

#include <cmath>
#include <limits>

#include "SampleFilter.h"

using namespace likolens;

namespace {
constexpr float NAN_VALUE = std::numeric_limits<float>::quiet_NaN();
}

void setUp() {}

void tearDown() {}

void test_median_of_odd_and_even_sets() {
    float odd[] = {3.0F, 1.0F, 2.0F};
    float even[] = {4.0F, 1.0F, 3.0F, 2.0F};
    TEST_ASSERT_EQUAL_FLOAT(2.0F, median(odd, 3));
    TEST_ASSERT_EQUAL_FLOAT(2.5F, median(even, 4));
}

void test_average_of_consistent_samples() {
    const float samples[] = {5.0F, 5.2F, 5.4F, 5.2F, 5.2F};
    const FilterResult result = SampleFilter(1.0F, 2).reduce(samples, 5);
    TEST_ASSERT_TRUE(result.valid);
    TEST_ASSERT_EQUAL_UINT32(5, result.used);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 5.2F, result.value);
}

void test_outlier_is_rejected() {
    const float samples[] = {5.0F, 5.2F, 42.0F, 5.4F, 5.2F};
    const FilterResult result = SampleFilter(1.0F, 2).reduce(samples, 5);
    TEST_ASSERT_TRUE(result.valid);
    TEST_ASSERT_EQUAL_UINT32(4, result.used);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 5.2F, result.value);
}

void test_failed_reads_are_skipped() {
    const float samples[] = {NAN_VALUE, 21.0F, NAN_VALUE, 21.4F, INFINITY};
    const FilterResult result = SampleFilter(1.0F, 2).reduce(samples, 5);
    TEST_ASSERT_TRUE(result.valid);
    TEST_ASSERT_FLOAT_WITHIN(0.001F, 21.2F, result.value);
}

void test_too_few_valid_samples_is_invalid() {
    const float samples[] = {NAN_VALUE, 21.0F, NAN_VALUE};
    TEST_ASSERT_FALSE(SampleFilter(1.0F, 2).reduce(samples, 3).valid);
    TEST_ASSERT_FALSE(SampleFilter(1.0F, 2).reduce(samples, 0).valid);
}

void test_relative_filter_scales_with_level() {
    const float bright[] = {1000.0F, 1100.0F, 900.0F, 3000.0F};
    const FilterResult result = RelativeSampleFilter(0.25F, 2).reduce(bright, 4);
    TEST_ASSERT_TRUE(result.valid);
    TEST_ASSERT_EQUAL_UINT32(3, result.used);
    TEST_ASSERT_FLOAT_WITHIN(0.01F, 1000.0F, result.value);
}

void test_relative_filter_handles_darkness() {
    const float dark[] = {0.0F, 0.1F, 0.0F};
    const FilterResult result = RelativeSampleFilter(0.25F, 2).reduce(dark, 3);
    TEST_ASSERT_TRUE(result.valid);
    TEST_ASSERT_FLOAT_WITHIN(0.05F, 0.03F, result.value);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_median_of_odd_and_even_sets);
    RUN_TEST(test_average_of_consistent_samples);
    RUN_TEST(test_outlier_is_rejected);
    RUN_TEST(test_failed_reads_are_skipped);
    RUN_TEST(test_too_few_valid_samples_is_invalid);
    RUN_TEST(test_relative_filter_scales_with_level);
    RUN_TEST(test_relative_filter_handles_darkness);
    return UNITY_END();
}
