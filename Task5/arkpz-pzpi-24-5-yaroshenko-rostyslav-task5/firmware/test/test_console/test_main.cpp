#include <unity.h>

#include "../support/Fakes.h"
#include "CommandConsole.h"

using namespace likolens;
using likolens::testing::MemoryStore;
using likolens::testing::RecordingActions;

namespace {

struct Fixture {
    MemoryStore store;
    SettingsRepository repository{store};
    DeviceSettings settings = defaultSettings("LL-ESP32-0001");
    SettingsEditor editor{settings, repository};
    RecordingActions actions;
    CommandConsole console{editor, actions};
};

bool contains(const std::string& text, const std::string& part) {
    return text.find(part) != std::string::npos;
}

}

void setUp() {}

void tearDown() {}

void test_help_lists_commands_and_settings() {
    Fixture fixture;
    const std::string text = fixture.console.execute("help");
    TEST_ASSERT_TRUE(contains(text, "set <name> <value>"));
    TEST_ASSERT_TRUE(contains(text, "interval - measurement interval, s"));
}

void test_set_changes_setting_and_notifies() {
    Fixture fixture;
    TEST_ASSERT_EQUAL_STRING("saved interval", fixture.console.execute("  SET interval   30 ").c_str());
    TEST_ASSERT_EQUAL_UINT32(30, fixture.settings.measureIntervalS);
    TEST_ASSERT_EQUAL_UINT32(1, fixture.actions.changed.size());
    TEST_ASSERT_EQUAL_STRING("interval", fixture.actions.changed[0].c_str());
}

void test_set_reports_validation_error() {
    Fixture fixture;
    const std::string text = fixture.console.execute("set interval 2");
    TEST_ASSERT_TRUE(contains(text, "error: expected integer 10..3600"));
    TEST_ASSERT_TRUE(fixture.actions.changed.empty());
}

void test_set_keeps_spaces_in_value() {
    Fixture fixture;
    fixture.console.execute("set ssid Home Network");
    TEST_ASSERT_EQUAL_STRING("Home Network", fixture.settings.wifiSsid.c_str());
}

void test_get_and_show_mask_secrets() {
    Fixture fixture;
    fixture.console.execute("set token very-secret");
    TEST_ASSERT_EQUAL_STRING("token = ********", fixture.console.execute("get token").c_str());
    const std::string text = fixture.console.execute("show");
    TEST_ASSERT_TRUE(contains(text, "interval = 60"));
    TEST_ASSERT_FALSE(contains(text, "very-secret"));
    TEST_ASSERT_TRUE(contains(fixture.console.execute("get nothing"), "error"));
}

void test_wifi_command_sets_both_fields() {
    Fixture fixture;
    TEST_ASSERT_EQUAL_STRING("saved wifi", fixture.console.execute("wifi Lab pass123").c_str());
    TEST_ASSERT_EQUAL_STRING("Lab", fixture.settings.wifiSsid.c_str());
    TEST_ASSERT_EQUAL_STRING("pass123", fixture.settings.wifiPassword.c_str());
    fixture.console.execute("wifi Wokwi-GUEST");
    TEST_ASSERT_EQUAL_STRING("", fixture.settings.wifiPassword.c_str());
    TEST_ASSERT_TRUE(contains(fixture.console.execute("wifi"), "usage"));
}

void test_actions_are_delegated() {
    Fixture fixture;
    TEST_ASSERT_EQUAL_STRING("status ok", fixture.console.execute("status").c_str());
    TEST_ASSERT_EQUAL_STRING("measured", fixture.console.execute("measure").c_str());
    TEST_ASSERT_EQUAL_STRING("uploaded", fixture.console.execute("upload").c_str());
    fixture.console.execute("reboot");
    TEST_ASSERT_EQUAL_INT(1, fixture.actions.reboots);
}

void test_factory_reset_needs_confirmation() {
    Fixture fixture;
    TEST_ASSERT_TRUE(contains(fixture.console.execute("factory-reset"), "factory-reset yes"));
    TEST_ASSERT_EQUAL_INT(0, fixture.actions.resets);
    fixture.console.execute("factory-reset yes");
    TEST_ASSERT_EQUAL_INT(1, fixture.actions.resets);
}

void test_unknown_and_empty_input() {
    Fixture fixture;
    TEST_ASSERT_TRUE(contains(fixture.console.execute("launch"), "unknown command"));
    TEST_ASSERT_EQUAL_STRING("", fixture.console.execute("   ").c_str());
    TEST_ASSERT_EQUAL_STRING("error: line too long", fixture.console.execute(std::string(300, 'x')).c_str());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_help_lists_commands_and_settings);
    RUN_TEST(test_set_changes_setting_and_notifies);
    RUN_TEST(test_set_reports_validation_error);
    RUN_TEST(test_set_keeps_spaces_in_value);
    RUN_TEST(test_get_and_show_mask_secrets);
    RUN_TEST(test_wifi_command_sets_both_fields);
    RUN_TEST(test_actions_are_delegated);
    RUN_TEST(test_factory_reset_needs_confirmation);
    RUN_TEST(test_unknown_and_empty_input);
    return UNITY_END();
}
