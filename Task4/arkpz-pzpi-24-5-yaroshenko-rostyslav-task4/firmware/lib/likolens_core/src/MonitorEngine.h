#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

#include "ExcursionDetector.h"
#include "KineticTemperature.h"
#include "ReadingLog.h"
#include "SampleFilter.h"
#include "Settings.h"

namespace likolens {

struct RawSamples {
    const float* temperatureC;
    const float* humidity;
    const float* lightLux;
    std::size_t count;
};

struct CycleReport {
    bool valid;
    Reading reading;
    float dewPointC;
    float absoluteHumidity;
    bool condensation;
    ExcursionEvent temperatureEvent;
    ExcursionEvent humidityEvent;
    Severity severity;
    bool severityChanged;
    std::optional<float> meanKineticC;
    std::uint32_t nextIntervalS;
};

class MonitorEngine {
public:
    explicit MonitorEngine(const DeviceSettings& settings);

    void reconfigure(const DeviceSettings& settings);
    CycleReport process(const RawSamples& samples, std::uint32_t now);
    Severity severity() const;
    const ExcursionState& temperatureState() const;
    const ExcursionState& humidityState() const;
    std::optional<float> meanKineticC(std::uint32_t now) const;

private:
    std::uint32_t intervalFor(Severity severity) const;

    DeviceSettings settings_;
    SampleFilter temperatureFilter_;
    SampleFilter humidityFilter_;
    RelativeSampleFilter lightFilter_;
    ExcursionDetector temperature_;
    ExcursionDetector humidity_;
    KineticTemperature kinetic_;
    Severity severity_;
};

struct IndicatorState {
    bool alarmLed;
    bool buzzer;
};

class AlarmPolicy {
public:
    AlarmPolicy();

    void mute(std::uint32_t now);
    bool muted(std::uint32_t now) const;
    IndicatorState evaluate(Severity severity, bool batteryLow, bool buzzerEnabled, std::uint32_t nowS,
                            std::uint32_t uptimeMs);

private:
    std::uint32_t mutedUntil_;
};

class UploadScheduler {
public:
    UploadScheduler();

    bool due(std::uint32_t now, std::uint32_t buffered, const CycleReport& report, std::uint32_t uploadIntervalS) const;
    void uploaded(std::uint32_t now);

private:
    std::uint32_t lastUpload_;
};

class Backoff {
public:
    Backoff(std::uint32_t baseMs, std::uint32_t maxMs, float jitter);

    std::uint32_t nextDelayMs(float random01);
    void reset();
    std::uint32_t attempts() const;

private:
    std::uint32_t baseMs_;
    std::uint32_t maxMs_;
    float jitter_;
    std::uint32_t attempts_;
};

}
