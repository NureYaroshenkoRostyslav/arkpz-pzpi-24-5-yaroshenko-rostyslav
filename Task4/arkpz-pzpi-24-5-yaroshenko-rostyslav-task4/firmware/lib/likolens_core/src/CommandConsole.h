#pragma once

#include <string>
#include <vector>

#include "Settings.h"

namespace likolens {

class ConsoleActions {
public:
    virtual ~ConsoleActions() = default;

    virtual std::string status() = 0;
    virtual std::string measureNow() = 0;
    virtual std::string uploadNow() = 0;
    virtual void settingChanged(const std::string& name) = 0;
    virtual void reboot() = 0;
    virtual void factoryReset() = 0;
};

class CommandConsole {
public:
    CommandConsole(SettingsEditor& editor, ConsoleActions& actions);

    std::string execute(const std::string& line);

private:
    std::string help() const;
    std::string show() const;
    std::string set(const std::vector<std::string>& words);
    std::string wifi(const std::vector<std::string>& words);

    SettingsEditor& editor_;
    ConsoleActions& actions_;
};

std::vector<std::string> splitWords(const std::string& line);

}
