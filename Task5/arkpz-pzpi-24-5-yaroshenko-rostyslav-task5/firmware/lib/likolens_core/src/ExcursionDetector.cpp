#include "ExcursionDetector.h"

#include <algorithm>

#include "Constants.h"

namespace likolens {

namespace {

constexpr ExcursionState IDLE{Severity::None, 0, 0, 0.0F};

}

ExcursionDetector::ExcursionDetector(const ExcursionRules& rules)
    : rules_(rules), state_(IDLE), outsideStreak_(0), firstOutsideAt_(0), pendingDeviation_(0.0F),
      pendingFrozen_(false) {}

void ExcursionDetector::reconfigure(const ExcursionRules& rules) {
    rules_ = rules;
}

const ExcursionState& ExcursionDetector::state() const {
    return state_;
}

bool ExcursionDetector::active() const {
    return state_.severity != Severity::None;
}

float ExcursionDetector::deviation(float value) const {
    if (rules_.max && value > *rules_.max) {
        return value - *rules_.max;
    }
    if (rules_.min && value < *rules_.min) {
        return *rules_.min - value;
    }
    return 0.0F;
}

bool ExcursionDetector::insideRecoveryBand(float value) const {
    const bool belowMax = !rules_.max || value <= *rules_.max - rules_.hysteresis;
    const bool aboveMin = !rules_.min || value >= *rules_.min + rules_.hysteresis;
    return belowMax && aboveMin;
}

bool ExcursionDetector::isFrozen(float value) const {
    return rules_.freezeBelow && value <= *rules_.freezeBelow;
}

Severity ExcursionDetector::classify(float maxDeviation, std::uint32_t durationS, bool frozen) const {
    if (frozen || maxDeviation > rules_.criticalDeviation || durationS > rules_.criticalDurationS) {
        return Severity::Critical;
    }
    return Severity::Warning;
}

ExcursionEvent ExcursionDetector::update(float value, std::uint32_t now) {
    if (active()) {
        return track(value, now);
    }
    const float current = deviation(value);
    if (current <= 0.0F) {
        outsideStreak_ = 0;
        pendingDeviation_ = 0.0F;
        pendingFrozen_ = false;
        return ExcursionEvent::None;
    }
    if (outsideStreak_ == 0) {
        firstOutsideAt_ = now;
    }
    ++outsideStreak_;
    pendingDeviation_ = std::max(pendingDeviation_, current);
    pendingFrozen_ = pendingFrozen_ || isFrozen(value);
    if (outsideStreak_ < rules_.confirmReadings) {
        return ExcursionEvent::None;
    }
    const std::uint32_t duration = now - firstOutsideAt_;
    state_ = {classify(pendingDeviation_, duration, pendingFrozen_), firstOutsideAt_, duration, pendingDeviation_};
    outsideStreak_ = 0;
    return ExcursionEvent::Started;
}

ExcursionEvent ExcursionDetector::track(float value, std::uint32_t now) {
    if (insideRecoveryBand(value)) {
        state_ = IDLE;
        pendingDeviation_ = 0.0F;
        pendingFrozen_ = false;
        return ExcursionEvent::Cleared;
    }
    pendingFrozen_ = pendingFrozen_ || isFrozen(value);
    state_.maxDeviation = std::max(state_.maxDeviation, deviation(value));
    state_.durationS = now - state_.startedAt;
    const Severity previous = state_.severity;
    state_.severity = std::max(previous, classify(state_.maxDeviation, state_.durationS, pendingFrozen_));
    return state_.severity != previous ? ExcursionEvent::Escalated : ExcursionEvent::None;
}

ExcursionRules temperatureRules(std::optional<float> min, std::optional<float> max) {
    using namespace monitoring;
    std::optional<float> freezeBelow;
    if (min && *min >= COLD_CHAIN_MIN_C) {
        freezeBelow = FREEZE_POINT_C;
    }
    return {min, max, CONFIRM_READINGS, HYSTERESIS_C, CRITICAL_DEVIATION_C, CRITICAL_DURATION_S, freezeBelow};
}

ExcursionRules humidityRules(std::optional<float> max) {
    using namespace monitoring;
    return {std::nullopt, max, CONFIRM_READINGS, HYSTERESIS_RH, CRITICAL_DEVIATION_RH, CRITICAL_DURATION_S,
            std::nullopt};
}

const char* severityName(Severity severity) {
    switch (severity) {
        case Severity::Warning:
            return "warning";
        case Severity::Critical:
            return "critical";
        case Severity::None:
            break;
    }
    return "normal";
}

}
