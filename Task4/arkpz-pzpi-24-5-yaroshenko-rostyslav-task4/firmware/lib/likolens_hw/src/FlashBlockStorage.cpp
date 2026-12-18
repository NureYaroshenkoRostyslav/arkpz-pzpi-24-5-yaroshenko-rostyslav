#include "FlashBlockStorage.h"

#include <LittleFS.h>

namespace likolens {

bool FlashBlockStorage::begin(const char* path) {
    if (!LittleFS.exists(path)) {
        File created = LittleFS.open(path, FILE_WRITE);
        if (!created) {
            return false;
        }
        created.close();
    }
    file_ = LittleFS.open(path, "r+");
    return static_cast<bool>(file_);
}

bool FlashBlockStorage::read(std::uint32_t offset, std::uint8_t* data, std::size_t size) {
    if (!file_ || offset + size > file_.size() || !file_.seek(offset)) {
        return false;
    }
    return file_.read(data, size) == size;
}

bool FlashBlockStorage::write(std::uint32_t offset, const std::uint8_t* data, std::size_t size) {
    if (!file_) {
        return false;
    }
    const std::size_t length = file_.size();
    if (offset > length) {
        file_.seek(length);
        for (std::size_t index = length; index < offset; ++index) {
            file_.write(static_cast<std::uint8_t>(0));
        }
    }
    return file_.seek(offset) && file_.write(data, size) == size;
}

bool FlashBlockStorage::flush() {
    if (!file_) {
        return false;
    }
    file_.flush();
    return true;
}

}
