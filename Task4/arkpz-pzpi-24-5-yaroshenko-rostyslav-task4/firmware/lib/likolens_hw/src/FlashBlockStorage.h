#pragma once

#include <FS.h>

#include "ReadingLog.h"

namespace likolens {

class FlashBlockStorage : public BlockStorage {
public:
    bool begin(const char* path);
    bool read(std::uint32_t offset, std::uint8_t* data, std::size_t size) override;
    bool write(std::uint32_t offset, const std::uint8_t* data, std::size_t size) override;
    bool flush() override;

private:
    File file_;
};

}
