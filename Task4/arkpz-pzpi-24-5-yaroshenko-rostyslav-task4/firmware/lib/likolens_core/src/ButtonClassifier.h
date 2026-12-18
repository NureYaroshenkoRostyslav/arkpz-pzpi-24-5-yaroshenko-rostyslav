#pragma once

#include <cstdint>

namespace likolens {

enum class ButtonEvent : std::uint8_t { None, ShortPress, LongPress, FactoryReset };

class ButtonClassifier {
public:
    ButtonClassifier(std::uint32_t debounceMs, std::uint32_t longPressMs, std::uint32_t factoryResetMs);

    ButtonEvent update(bool pressed, std::uint32_t nowMs);

private:
    std::uint32_t debounceMs_;
    std::uint32_t longPressMs_;
    std::uint32_t factoryResetMs_;
    bool rawState_;
    bool stableState_;
    std::uint32_t rawChangedAt_;
    std::uint32_t pressedAt_;
};

}
