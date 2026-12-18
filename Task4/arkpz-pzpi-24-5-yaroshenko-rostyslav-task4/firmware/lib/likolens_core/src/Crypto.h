#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>

namespace likolens {

using Digest = std::array<std::uint8_t, 32>;

class Sha256 {
public:
    Sha256();

    void update(const std::uint8_t* data, std::size_t size);
    void update(const std::string& text);
    Digest finish();

private:
    void transform(const std::uint8_t* block);

    std::array<std::uint32_t, 8> state_;
    std::array<std::uint8_t, 64> buffer_;
    std::size_t buffered_;
    std::uint64_t totalBytes_;
};

Digest sha256(const std::string& text);

Digest hmacSha256(const std::uint8_t* key, std::size_t keySize, const std::string& message);

std::string toHex(const std::uint8_t* data, std::size_t size);

bool equalsConstantTime(const std::string& left, const std::string& right);

class MessageSigner {
public:
    explicit MessageSigner(const std::string& deviceToken);

    std::string sign(const std::string& topic, const std::string& body) const;
    bool verify(const std::string& topic, const std::string& body, const std::string& signature) const;

private:
    Digest key_;
};

}
