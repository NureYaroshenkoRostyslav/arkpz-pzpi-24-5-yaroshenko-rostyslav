#pragma once

#include <Preferences.h>

#include "Settings.h"

namespace likolens {

class NvsStore : public KeyValueStore {
public:
    explicit NvsStore(const char* space);

    bool begin();
    std::optional<std::string> get(const std::string& key) const override;
    bool put(const std::string& key, const std::string& value) override;
    bool clear() override;

private:
    const char* space_;
    mutable Preferences preferences_;
};

}
