#pragma once

#include <cstdint>

namespace likolens {

float dewPointC(float temperatureC, float relativeHumidity);

float absoluteHumidity(float temperatureC, float relativeHumidity);

bool condensationRisk(float surfaceTemperatureC, float dewPoint, float marginC);

float luxFromAdc(std::uint32_t raw, std::uint32_t adcMax, float referenceV);

float batteryVoltageFromAdc(std::uint32_t raw, std::uint32_t adcMax, float referenceV, float dividerRatio);

std::uint8_t batteryPercent(float voltage);

class BatteryGauge {
public:
    explicit BatteryGauge(float smoothing);

    std::uint8_t update(float voltage);
    bool isLow(std::uint8_t threshold) const;
    float voltage() const;

private:
    float smoothing_;
    float voltage_;
    bool primed_;
    std::uint8_t percent_;
};

}
