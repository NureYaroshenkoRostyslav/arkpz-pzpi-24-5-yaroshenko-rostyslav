#include "MonitorEngine.h"

#include <algorithm>
#include <cmath>
#include <limits>

#include "Constants.h"
#include "Environment.h"

namespace likolens {

namespace {

constexpr float NOT_MEASURED = std::numeric_limits<float>::quiet_NaN();

bool blinkPhase(std::uint32_t uptimeMs, std::uint32_t periodMs) {
    return uptimeMs % periodMs < periodMs / 2;
}

bool shortFlash(std::uint32_t uptimeMs, std::uint32_t periodMs) {
    return uptimeMs % periodMs < alarm::CRITICAL_BLINK_MS;
}

}

MonitorEngine::MonitorEngine(const DeviceSettings& settings)
    : settings_(settings),
      temperatureFilter_(sampling::TEMPERATURE_MAX_SPREAD_C, sampling::MIN_VALID_SAMPLES),
      humidityFilter_(sampling::HUMIDITY_MAX_SPREAD, sampling::MIN_VALID_SAMPLES),
      lightFilter_(sampling::LIGHT_MAX_SPREAD_RATIO, sampling::MIN_VALID_SAMPLES),
      temperature_(temperatureRules(settings.temperatureMinC, settings.temperatureMaxC)),
      humidity_(humidityRules(settings.humidityMax)),
      kinetic_(),
      severity_(Severity::None) {}

void MonitorEngine::reconfigure(const DeviceSettings& settings) {
    settings_ = settings;
    temperature_.reconfigure(temperatureRules(settings.temperatureMinC, settings.temperatureMaxC));
    humidity_.reconfigure(humidityRules(settings.humidityMax));
}

Severity MonitorEngine::severity() const {
    return severity_;
}

const ExcursionState& MonitorEngine::temperatureState() const {
    return temperature_.state();
}

const ExcursionState& MonitorEngine::humidityState() const {
    return humidity_.state();
}

std::optional<float> MonitorEngine::meanKineticC(std::uint32_t now) const {
    return kinetic_.value(now);
}

std::uint32_t MonitorEngine::intervalFor(Severity severity) const {
    if (severity == Severity::None) {
        return settings_.measureIntervalS;
    }
    return std::min(settings_.measureIntervalS, monitoring::EXCURSION_INTERVAL_S);
}

CycleReport MonitorEngine::process(const RawSamples& samples, std::uint32_t now) {
    CycleReport report{};
    report.severity = severity_;
    report.nextIntervalS = intervalFor(severity_);
    report.meanKineticC = kinetic_.value(now);
    const FilterResult temperature = temperatureFilter_.reduce(samples.temperatureC, samples.count);
    if (!temperature.valid) {
        return report;
    }
    const FilterResult humidity = humidityFilter_.reduce(samples.humidity, samples.count);
    const FilterResult light = lightFilter_.reduce(samples.lightLux, samples.count);
    const float temperatureC = temperature.value + settings_.temperatureOffsetC;
    const float relativeHumidity =
        humidity.valid ? std::clamp(humidity.value + settings_.humidityOffset, limits::HUMIDITY_MIN, limits::HUMIDITY_MAX)
                       : NOT_MEASURED;
    report.valid = true;
    report.reading = {now, temperatureC, relativeHumidity, light.valid ? light.value : NOT_MEASURED};
    report.temperatureEvent = temperature_.update(temperatureC, now);
    if (humidity.valid) {
        report.dewPointC = dewPointC(temperatureC, relativeHumidity);
        report.absoluteHumidity = absoluteHumidity(temperatureC, relativeHumidity);
        report.condensation = condensationRisk(temperatureC, report.dewPointC, monitoring::CONDENSATION_MARGIN_C);
        report.humidityEvent = humidity_.update(relativeHumidity, now);
    } else {
        report.dewPointC = NOT_MEASURED;
        report.absoluteHumidity = NOT_MEASURED;
    }
    kinetic_.add(temperatureC, now);
    const Severity current = std::max(temperature_.state().severity, humidity_.state().severity);
    report.severityChanged = current != severity_;
    severity_ = current;
    report.severity = current;
    report.meanKineticC = kinetic_.value(now);
    report.nextIntervalS = intervalFor(current);
    return report;
}

AlarmPolicy::AlarmPolicy() : mutedUntil_(0) {}

void AlarmPolicy::mute(std::uint32_t now) {
    mutedUntil_ = now + alarm::MUTE_DURATION_S;
}

bool AlarmPolicy::muted(std::uint32_t now) const {
    return now < mutedUntil_;
}

IndicatorState AlarmPolicy::evaluate(Severity severity, bool batteryLow, bool buzzerEnabled, std::uint32_t nowS,
                                     std::uint32_t uptimeMs) {
    if (severity == Severity::None) {
        mutedUntil_ = 0;
        return {batteryLow && shortFlash(uptimeMs, alarm::LOW_BATTERY_BLINK_MS), false};
    }
    if (severity == Severity::Warning) {
        return {blinkPhase(uptimeMs, alarm::WARNING_BLINK_MS), false};
    }
    const bool led = blinkPhase(uptimeMs, alarm::CRITICAL_BLINK_MS);
    return {led, led && buzzerEnabled && !muted(nowS)};
}

UploadScheduler::UploadScheduler() : lastUpload_(0) {}

bool UploadScheduler::due(std::uint32_t now, std::uint32_t buffered, const CycleReport& report,
                          std::uint32_t uploadIntervalS) const {
    if (buffered == 0) {
        return false;
    }
    if (report.severity != Severity::None || report.severityChanged) {
        return true;
    }
    return buffered >= buffering::UPLOAD_BATCH_MAX || lastUpload_ == 0 || now - lastUpload_ >= uploadIntervalS;
}

void UploadScheduler::uploaded(std::uint32_t now) {
    lastUpload_ = now;
}

Backoff::Backoff(std::uint32_t baseMs, std::uint32_t maxMs, float jitter)
    : baseMs_(baseMs), maxMs_(maxMs), jitter_(jitter), attempts_(0) {}

std::uint32_t Backoff::nextDelayMs(float random01) {
    const std::uint32_t shift = std::min(attempts_, network::BACKOFF_MAX_SHIFT);
    const std::uint64_t exponential = static_cast<std::uint64_t>(baseMs_) << shift;
    const auto capped = static_cast<float>(std::min<std::uint64_t>(exponential, maxMs_));
    ++attempts_;
    const float factor = 1.0F - jitter_ * std::clamp(random01, 0.0F, 1.0F);
    return static_cast<std::uint32_t>(std::lround(capped * factor));
}

void Backoff::reset() {
    attempts_ = 0;
}

std::uint32_t Backoff::attempts() const {
    return attempts_;
}

}
