#include "CommandConsole.h"

#include <cctype>

#include "Constants.h"

namespace likolens {

namespace {

constexpr const char* CONFIRM_WORD = "yes";

std::string lowercase(std::string text) {
    for (char& symbol : text) {
        symbol = static_cast<char>(std::tolower(static_cast<unsigned char>(symbol)));
    }
    return text;
}

std::string joinFrom(const std::vector<std::string>& words, std::size_t first) {
    std::string text;
    for (std::size_t index = first; index < words.size(); ++index) {
        if (!text.empty()) {
            text.push_back(' ');
        }
        text += words[index];
    }
    return text;
}

std::string report(const SettingResult& result, const std::string& name) {
    return result.ok ? "saved " + name : "error: " + result.message;
}

}

std::vector<std::string> splitWords(const std::string& line) {
    std::vector<std::string> words;
    std::string current;
    for (const char symbol : line) {
        if (std::isspace(static_cast<unsigned char>(symbol)) != 0) {
            if (!current.empty()) {
                words.push_back(current);
                current.clear();
            }
        } else {
            current.push_back(symbol);
        }
    }
    if (!current.empty()) {
        words.push_back(current);
    }
    return words;
}

CommandConsole::CommandConsole(SettingsEditor& editor, ConsoleActions& actions) : editor_(editor), actions_(actions) {}

std::string CommandConsole::execute(const std::string& line) {
    if (line.size() > console::MAX_LINE_LENGTH) {
        return "error: line too long";
    }
    const std::vector<std::string> words = splitWords(line);
    if (words.empty()) {
        return "";
    }
    const std::string command = lowercase(words.front());
    if (command == "help") {
        return help();
    }
    if (command == "show") {
        return show();
    }
    if (command == "get" && words.size() == 2) {
        const std::string name = lowercase(words[1]);
        return findSettingField(name) == nullptr ? "error: unknown setting " + name : name + " = " + editor_.describe(name);
    }
    if (command == "set") {
        return set(words);
    }
    if (command == "wifi") {
        return wifi(words);
    }
    if (command == "status") {
        return actions_.status();
    }
    if (command == "measure") {
        return actions_.measureNow();
    }
    if (command == "upload") {
        return actions_.uploadNow();
    }
    if (command == "reboot") {
        actions_.reboot();
        return "rebooting";
    }
    if (command == "factory-reset") {
        if (words.size() != 2 || words[1] != CONFIRM_WORD) {
            return "type: factory-reset yes";
        }
        actions_.factoryReset();
        return "settings erased";
    }
    return "error: unknown command " + command + ", type help";
}

std::string CommandConsole::help() const {
    std::string text =
        "commands:\n"
        "  show                      list settings\n"
        "  get <name>                show one setting\n"
        "  set <name> <value>        change and save a setting\n"
        "  wifi <ssid> [password]    set Wi-Fi credentials\n"
        "  status                    sensors, alarm, link and buffer\n"
        "  measure                   take a measurement now\n"
        "  upload                    send buffered readings now\n"
        "  reboot | factory-reset yes\n"
        "settings:";
    for (const SettingField& field : settingFields()) {
        text += "\n  ";
        text += field.name;
        text += " - ";
        text += field.description;
    }
    return text;
}

std::string CommandConsole::show() const {
    std::string text;
    for (const auto& [name, value] : editor_.snapshot()) {
        if (!text.empty()) {
            text.push_back('\n');
        }
        text += name + " = " + value;
    }
    return text;
}

std::string CommandConsole::set(const std::vector<std::string>& words) {
    if (words.size() < 3) {
        return "usage: set <name> <value>";
    }
    const std::string name = lowercase(words[1]);
    const SettingResult result = editor_.set(name, joinFrom(words, 2));
    if (result.ok) {
        actions_.settingChanged(name);
    }
    return report(result, name);
}

std::string CommandConsole::wifi(const std::vector<std::string>& words) {
    if (words.size() < 2 || words.size() > 3) {
        return "usage: wifi <ssid> [password]";
    }
    const SettingResult ssid = editor_.set("ssid", words[1]);
    if (!ssid.ok) {
        return report(ssid, "ssid");
    }
    const SettingResult password = editor_.set("wifi_pass", words.size() == 3 ? words[2] : "");
    if (password.ok) {
        actions_.settingChanged("ssid");
    }
    return report(password, "wifi");
}

}
