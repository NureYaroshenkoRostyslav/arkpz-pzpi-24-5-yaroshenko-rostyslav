#pragma once

#include <cstddef>
#include <cstdint>

namespace likolens {

struct Reading {
    std::uint32_t measuredAt;
    float temperatureC;
    float humidity;
    float lightLux;
};

class BlockStorage {
public:
    virtual ~BlockStorage() = default;

    virtual bool read(std::uint32_t offset, std::uint8_t* data, std::size_t size) = 0;
    virtual bool write(std::uint32_t offset, const std::uint8_t* data, std::size_t size) = 0;
    virtual bool flush() = 0;
};

struct LogSlice {
    std::size_t readings;
    std::size_t slots;
};

std::uint16_t crc16(const std::uint8_t* data, std::size_t size);

class ReadingLog {
public:
    ReadingLog(BlockStorage& storage, std::uint32_t capacity);

    bool open();
    bool push(const Reading& reading);
    LogSlice peek(Reading* out, std::size_t maxCount) const;
    bool drop(std::size_t count);
    bool clear();

    std::uint32_t size() const;
    std::uint32_t capacity() const;
    std::uint32_t overwritten() const;
    std::uint32_t corrupted() const;

private:
    struct Header {
        std::uint32_t magic;
        std::uint16_t version;
        std::uint32_t capacity;
        std::uint32_t head;
        std::uint32_t count;
        std::uint32_t overwritten;
    };

    bool saveHeader();
    bool writeRecord(std::uint32_t slot, const Reading& reading);
    bool readRecord(std::uint32_t slot, Reading& reading) const;
    std::uint32_t recordOffset(std::uint32_t slot) const;

    BlockStorage& storage_;
    Header header_;
    mutable std::uint32_t corrupted_;
};

}
