#include <unity.h>

#include <array>

#include "../support/Fakes.h"
#include "ReadingLog.h"

using namespace likolens;
using likolens::testing::MemoryBlockStorage;

namespace {

Reading sample(std::uint32_t index) {
    return {1766000000 + index * 60, 5.0F + static_cast<float>(index), 40.0F, 10.0F};
}

}

void setUp() {}

void tearDown() {}

void test_new_log_is_empty() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 4);
    TEST_ASSERT_TRUE(log.open());
    TEST_ASSERT_EQUAL_UINT32(0, log.size());
    TEST_ASSERT_EQUAL_UINT32(4, log.capacity());
}

void test_push_peek_and_drop_keep_order() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 4);
    log.open();
    log.push(sample(0));
    log.push(sample(1));
    log.push(sample(2));
    std::array<Reading, 4> out{};
    const LogSlice slice = log.peek(out.data(), 2);
    TEST_ASSERT_EQUAL_UINT32(2, slice.readings);
    TEST_ASSERT_EQUAL_UINT32(sample(0).measuredAt, out[0].measuredAt);
    TEST_ASSERT_EQUAL_FLOAT(6.0F, out[1].temperatureC);
    log.drop(slice.slots);
    TEST_ASSERT_EQUAL_UINT32(1, log.size());
    log.peek(out.data(), 4);
    TEST_ASSERT_EQUAL_UINT32(sample(2).measuredAt, out[0].measuredAt);
}

void test_full_log_overwrites_oldest() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 3);
    log.open();
    for (std::uint32_t index = 0; index < 5; ++index) {
        log.push(sample(index));
    }
    std::array<Reading, 3> out{};
    log.peek(out.data(), 3);
    TEST_ASSERT_EQUAL_UINT32(3, log.size());
    TEST_ASSERT_EQUAL_UINT32(2, log.overwritten());
    TEST_ASSERT_EQUAL_UINT32(sample(2).measuredAt, out[0].measuredAt);
    TEST_ASSERT_EQUAL_UINT32(sample(4).measuredAt, out[2].measuredAt);
}

void test_contents_survive_reopen() {
    MemoryBlockStorage storage;
    {
        ReadingLog log(storage, 8);
        log.open();
        log.push(sample(0));
        log.push(sample(1));
        log.drop(1);
    }
    ReadingLog reopened(storage, 8);
    TEST_ASSERT_TRUE(reopened.open());
    TEST_ASSERT_EQUAL_UINT32(1, reopened.size());
    std::array<Reading, 1> out{};
    reopened.peek(out.data(), 1);
    TEST_ASSERT_EQUAL_UINT32(sample(1).measuredAt, out[0].measuredAt);
}

void test_damaged_header_resets_log() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 8);
    log.open();
    log.push(sample(0));
    storage.bytes[6] ^= 0xFF;
    ReadingLog reopened(storage, 8);
    reopened.open();
    TEST_ASSERT_EQUAL_UINT32(0, reopened.size());
}

void test_changed_capacity_resets_log() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 8);
    log.open();
    log.push(sample(0));
    ReadingLog resized(storage, 16);
    resized.open();
    TEST_ASSERT_EQUAL_UINT32(0, resized.size());
}

void test_damaged_record_is_skipped_but_consumed() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 8);
    log.open();
    log.push(sample(0));
    log.push(sample(1));
    storage.bytes[24 + 4] ^= 0xFF;
    std::array<Reading, 2> out{};
    const LogSlice slice = log.peek(out.data(), 2);
    TEST_ASSERT_EQUAL_UINT32(1, slice.readings);
    TEST_ASSERT_EQUAL_UINT32(2, slice.slots);
    TEST_ASSERT_EQUAL_UINT32(1, log.corrupted());
    TEST_ASSERT_EQUAL_UINT32(sample(1).measuredAt, out[0].measuredAt);
}

void test_write_failure_is_reported() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 8);
    log.open();
    storage.failWrites = true;
    TEST_ASSERT_FALSE(log.push(sample(0)));
    TEST_ASSERT_EQUAL_UINT32(0, log.size());
}

void test_clear_empties_log() {
    MemoryBlockStorage storage;
    ReadingLog log(storage, 8);
    log.open();
    log.push(sample(0));
    TEST_ASSERT_TRUE(log.clear());
    TEST_ASSERT_EQUAL_UINT32(0, log.size());
}

void test_crc16_reference_value() {
    const std::uint8_t text[] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
    TEST_ASSERT_EQUAL_HEX16(0x29B1, crc16(text, sizeof(text)));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_new_log_is_empty);
    RUN_TEST(test_push_peek_and_drop_keep_order);
    RUN_TEST(test_full_log_overwrites_oldest);
    RUN_TEST(test_contents_survive_reopen);
    RUN_TEST(test_damaged_header_resets_log);
    RUN_TEST(test_changed_capacity_resets_log);
    RUN_TEST(test_damaged_record_is_skipped_but_consumed);
    RUN_TEST(test_write_failure_is_reported);
    RUN_TEST(test_clear_empties_log);
    RUN_TEST(test_crc16_reference_value);
    return UNITY_END();
}
