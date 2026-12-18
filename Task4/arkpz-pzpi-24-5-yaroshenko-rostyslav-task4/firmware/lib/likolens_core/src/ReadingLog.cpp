#include "ReadingLog.h"

#include <array>
#include <cstring>

#include "Constants.h"

namespace likolens {

namespace {

constexpr std::size_t HEADER_BYTES = 22;
constexpr std::size_t HEADER_WITH_CRC = HEADER_BYTES + sizeof(std::uint16_t);
constexpr std::size_t PAYLOAD_BYTES = 16;
constexpr std::size_t RECORD_BYTES = PAYLOAD_BYTES + sizeof(std::uint16_t);
constexpr std::uint16_t CRC_SEED = 0xFFFF;
constexpr std::uint16_t CRC_POLYNOMIAL = 0x1021;

template <typename T>
void put(std::uint8_t*& cursor, T value) {
    std::memcpy(cursor, &value, sizeof(T));
    cursor += sizeof(T);
}

template <typename T>
T take(const std::uint8_t*& cursor) {
    T value;
    std::memcpy(&value, cursor, sizeof(T));
    cursor += sizeof(T);
    return value;
}

}

std::uint16_t crc16(const std::uint8_t* data, std::size_t size) {
    std::uint16_t crc = CRC_SEED;
    for (std::size_t index = 0; index < size; ++index) {
        crc ^= static_cast<std::uint16_t>(data[index] << 8);
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x8000) != 0 ? static_cast<std::uint16_t>((crc << 1) ^ CRC_POLYNOMIAL)
                                      : static_cast<std::uint16_t>(crc << 1);
        }
    }
    return crc;
}

ReadingLog::ReadingLog(BlockStorage& storage, std::uint32_t capacity)
    : storage_(storage),
      header_{buffering::FILE_MAGIC, buffering::FILE_VERSION, capacity, 0, 0, 0},
      corrupted_(0) {}

bool ReadingLog::open() {
    std::array<std::uint8_t, HEADER_WITH_CRC> raw{};
    if (storage_.read(0, raw.data(), raw.size())) {
        const std::uint8_t* cursor = raw.data();
        Header stored{};
        stored.magic = take<std::uint32_t>(cursor);
        stored.version = take<std::uint16_t>(cursor);
        stored.capacity = take<std::uint32_t>(cursor);
        stored.head = take<std::uint32_t>(cursor);
        stored.count = take<std::uint32_t>(cursor);
        stored.overwritten = take<std::uint32_t>(cursor);
        const std::uint16_t checksum = take<std::uint16_t>(cursor);
        const bool valid = checksum == crc16(raw.data(), HEADER_BYTES) && stored.magic == header_.magic &&
                           stored.version == header_.version && stored.capacity == header_.capacity &&
                           stored.head < stored.capacity && stored.count <= stored.capacity;
        if (valid) {
            header_ = stored;
            return true;
        }
    }
    header_.head = 0;
    header_.count = 0;
    header_.overwritten = 0;
    return saveHeader();
}

bool ReadingLog::saveHeader() {
    std::array<std::uint8_t, HEADER_WITH_CRC> raw{};
    std::uint8_t* cursor = raw.data();
    put(cursor, header_.magic);
    put(cursor, header_.version);
    put(cursor, header_.capacity);
    put(cursor, header_.head);
    put(cursor, header_.count);
    put(cursor, header_.overwritten);
    put(cursor, crc16(raw.data(), HEADER_BYTES));
    return storage_.write(0, raw.data(), raw.size()) && storage_.flush();
}

std::uint32_t ReadingLog::recordOffset(std::uint32_t slot) const {
    return static_cast<std::uint32_t>(HEADER_WITH_CRC + static_cast<std::size_t>(slot) * RECORD_BYTES);
}

bool ReadingLog::writeRecord(std::uint32_t slot, const Reading& reading) {
    std::array<std::uint8_t, RECORD_BYTES> raw{};
    std::uint8_t* cursor = raw.data();
    put(cursor, reading.measuredAt);
    put(cursor, reading.temperatureC);
    put(cursor, reading.humidity);
    put(cursor, reading.lightLux);
    put(cursor, crc16(raw.data(), PAYLOAD_BYTES));
    return storage_.write(recordOffset(slot), raw.data(), raw.size());
}

bool ReadingLog::readRecord(std::uint32_t slot, Reading& reading) const {
    std::array<std::uint8_t, RECORD_BYTES> raw{};
    if (!storage_.read(recordOffset(slot), raw.data(), raw.size())) {
        return false;
    }
    const std::uint8_t* cursor = raw.data();
    reading.measuredAt = take<std::uint32_t>(cursor);
    reading.temperatureC = take<float>(cursor);
    reading.humidity = take<float>(cursor);
    reading.lightLux = take<float>(cursor);
    return take<std::uint16_t>(cursor) == crc16(raw.data(), PAYLOAD_BYTES);
}

bool ReadingLog::push(const Reading& reading) {
    const std::uint32_t slot = (header_.head + header_.count) % header_.capacity;
    if (!writeRecord(slot, reading)) {
        return false;
    }
    if (header_.count == header_.capacity) {
        header_.head = (header_.head + 1) % header_.capacity;
        ++header_.overwritten;
    } else {
        ++header_.count;
    }
    return saveHeader();
}

LogSlice ReadingLog::peek(Reading* out, std::size_t maxCount) const {
    LogSlice slice{0, 0};
    while (slice.slots < header_.count && slice.readings < maxCount) {
        Reading reading{};
        if (readRecord((header_.head + static_cast<std::uint32_t>(slice.slots)) % header_.capacity, reading)) {
            out[slice.readings++] = reading;
        } else {
            ++corrupted_;
        }
        ++slice.slots;
    }
    return slice;
}

bool ReadingLog::drop(std::size_t count) {
    const std::uint32_t removed = count < header_.count ? static_cast<std::uint32_t>(count) : header_.count;
    header_.head = (header_.head + removed) % header_.capacity;
    header_.count -= removed;
    return saveHeader();
}

bool ReadingLog::clear() {
    return drop(header_.count);
}

std::uint32_t ReadingLog::size() const {
    return header_.count;
}

std::uint32_t ReadingLog::capacity() const {
    return header_.capacity;
}

std::uint32_t ReadingLog::overwritten() const {
    return header_.overwritten;
}

std::uint32_t ReadingLog::corrupted() const {
    return corrupted_;
}

}
