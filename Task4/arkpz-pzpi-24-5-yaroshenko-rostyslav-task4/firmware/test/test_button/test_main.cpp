#include <unity.h>

#include "ButtonClassifier.h"

using namespace likolens;

namespace {

ButtonEvent press(ButtonClassifier& button, std::uint32_t start, std::uint32_t heldMs) {
    button.update(true, start);
    button.update(true, start + 50);
    button.update(false, start + heldMs);
    return button.update(false, start + heldMs + 50);
}

}

void setUp() {}

void tearDown() {}

void test_short_press() {
    ButtonClassifier button(40, 3000, 10000);
    TEST_ASSERT_EQUAL(ButtonEvent::ShortPress, press(button, 1000, 300));
}

void test_long_press() {
    ButtonClassifier button(40, 3000, 10000);
    TEST_ASSERT_EQUAL(ButtonEvent::LongPress, press(button, 1000, 4000));
}

void test_factory_reset_hold() {
    ButtonClassifier button(40, 3000, 10000);
    TEST_ASSERT_EQUAL(ButtonEvent::FactoryReset, press(button, 1000, 12000));
}

void test_bounce_is_ignored() {
    ButtonClassifier button(40, 3000, 10000);
    TEST_ASSERT_EQUAL(ButtonEvent::None, button.update(true, 1000));
    TEST_ASSERT_EQUAL(ButtonEvent::None, button.update(false, 1010));
    TEST_ASSERT_EQUAL(ButtonEvent::None, button.update(true, 1020));
    TEST_ASSERT_EQUAL(ButtonEvent::None, button.update(false, 1030));
    TEST_ASSERT_EQUAL(ButtonEvent::None, button.update(false, 1200));
}

void test_events_repeat_for_next_press() {
    ButtonClassifier button(40, 3000, 10000);
    press(button, 1000, 300);
    TEST_ASSERT_EQUAL(ButtonEvent::ShortPress, press(button, 5000, 200));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_short_press);
    RUN_TEST(test_long_press);
    RUN_TEST(test_factory_reset_hold);
    RUN_TEST(test_bounce_is_ignored);
    RUN_TEST(test_events_repeat_for_next_press);
    return UNITY_END();
}
