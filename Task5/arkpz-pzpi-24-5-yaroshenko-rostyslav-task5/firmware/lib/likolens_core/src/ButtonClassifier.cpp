#include "ButtonClassifier.h"

namespace likolens {

ButtonClassifier::ButtonClassifier(std::uint32_t debounceMs, std::uint32_t longPressMs, std::uint32_t factoryResetMs)
    : debounceMs_(debounceMs), longPressMs_(longPressMs), factoryResetMs_(factoryResetMs), rawState_(false),
      stableState_(false), rawChangedAt_(0), pressedAt_(0) {}

ButtonEvent ButtonClassifier::update(bool pressed, std::uint32_t nowMs) {
    if (pressed != rawState_) {
        rawState_ = pressed;
        rawChangedAt_ = nowMs;
        return ButtonEvent::None;
    }
    if (rawState_ == stableState_ || nowMs - rawChangedAt_ < debounceMs_) {
        return ButtonEvent::None;
    }
    stableState_ = rawState_;
    if (stableState_) {
        pressedAt_ = rawChangedAt_;
        return ButtonEvent::None;
    }
    const std::uint32_t heldMs = rawChangedAt_ - pressedAt_;
    if (heldMs >= factoryResetMs_) {
        return ButtonEvent::FactoryReset;
    }
    return heldMs >= longPressMs_ ? ButtonEvent::LongPress : ButtonEvent::ShortPress;
}

}
