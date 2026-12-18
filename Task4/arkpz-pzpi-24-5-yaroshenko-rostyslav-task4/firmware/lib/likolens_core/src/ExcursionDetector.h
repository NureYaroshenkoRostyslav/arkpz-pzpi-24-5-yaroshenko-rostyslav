#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

namespace likolens {

enum class Severity : std::uint8_t { None, Warning, Critical };

enum class ExcursionEvent : std::uint8_t { None, Started, Escalated, Cleared };

struct ExcursionRules {
    std::optional<float> min;
    std::optional<float> max;
    std::size_t confirmReadings;
    float hysteresis;
    float criticalDeviation;
    std::uint32_t criticalDurationS;
    std::optional<float> freezeBelow;
};

struct ExcursionState {
    Severity severity;
    std::uint32_t startedAt;
    std::uint32_t durationS;
    float maxDeviation;
};

class ExcursionDetector {
public:
    explicit ExcursionDetector(const ExcursionRules& rules);

    ExcursionEvent update(float value, std::uint32_t now);
    void reconfigure(const ExcursionRules& rules);
    const ExcursionState& state() const;
    bool active() const;

private:
    float deviation(float value) const;
    bool insideRecoveryBand(float value) const;
    bool isFrozen(float value) const;
    Severity classify(float maxDeviation, std::uint32_t durationS, bool frozen) const;
    ExcursionEvent track(float value, std::uint32_t now);

    ExcursionRules rules_;
    ExcursionState state_;
    std::size_t outsideStreak_;
    std::uint32_t firstOutsideAt_;
    float pendingDeviation_;
    bool pendingFrozen_;
};

ExcursionRules temperatureRules(std::optional<float> min, std::optional<float> max);

ExcursionRules humidityRules(std::optional<float> max);

const char* severityName(Severity severity);

}
