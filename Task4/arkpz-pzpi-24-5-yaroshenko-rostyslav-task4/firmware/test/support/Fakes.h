#pragma once

#include <cstring>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "CommandConsole.h"
#include "ReadingLog.h"
#include "Settings.h"

namespace likolens::testing {

class MemoryBlockStorage : public BlockStorage {
public:
    bool read(std::uint32_t offset, std::uint8_t* data, std::size_t size) override {
        if (offset + size > bytes.size()) {
            return false;
        }
        std::memcpy(data, bytes.data() + offset, size);
        return true;
    }

    bool write(std::uint32_t offset, const std::uint8_t* data, std::size_t size) override {
        if (failWrites) {
            return false;
        }
        if (offset + size > bytes.size()) {
            bytes.resize(offset + size, 0);
        }
        std::memcpy(bytes.data() + offset, data, size);
        return true;
    }

    bool flush() override {
        return !failWrites;
    }

    std::vector<std::uint8_t> bytes;
    bool failWrites = false;
};

class MemoryStore : public KeyValueStore {
public:
    std::optional<std::string> get(const std::string& key) const override {
        const auto found = values.find(key);
        if (found == values.end()) {
            return std::nullopt;
        }
        return found->second;
    }

    bool put(const std::string& key, const std::string& value) override {
        values[key] = value;
        return true;
    }

    bool clear() override {
        values.clear();
        return true;
    }

    std::map<std::string, std::string> values;
};

class RecordingActions : public ConsoleActions {
public:
    std::string status() override {
        return "status ok";
    }

    std::string measureNow() override {
        ++measurements;
        return "measured";
    }

    std::string uploadNow() override {
        ++uploads;
        return "uploaded";
    }

    void settingChanged(const std::string& name) override {
        changed.push_back(name);
    }

    void reboot() override {
        ++reboots;
    }

    void factoryReset() override {
        ++resets;
    }

    std::vector<std::string> changed;
    int measurements = 0;
    int uploads = 0;
    int reboots = 0;
    int resets = 0;
};

}
