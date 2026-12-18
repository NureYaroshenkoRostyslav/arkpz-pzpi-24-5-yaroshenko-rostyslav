#include "NvsStore.h"

namespace likolens {

NvsStore::NvsStore(const char* space) : space_(space) {}

bool NvsStore::begin() {
    return preferences_.begin(space_, false);
}

std::optional<std::string> NvsStore::get(const std::string& key) const {
    if (!preferences_.isKey(key.c_str())) {
        return std::nullopt;
    }
    return std::string(preferences_.getString(key.c_str()).c_str());
}

bool NvsStore::put(const std::string& key, const std::string& value) {
    const auto current = get(key);
    if (current && *current == value) {
        return true;
    }
    return preferences_.putString(key.c_str(), value.c_str()) == value.size();
}

bool NvsStore::clear() {
    return preferences_.clear();
}

}
