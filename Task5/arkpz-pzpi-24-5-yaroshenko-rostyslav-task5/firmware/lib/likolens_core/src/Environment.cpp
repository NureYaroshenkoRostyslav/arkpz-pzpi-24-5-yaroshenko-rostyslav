#include "Environment.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <utility>

#include "Constants.h"

namespace likolens {

namespace {

constexpr std::array<std::pair<float, float>, 11> DISCHARGE_CURVE{{
    {3.00F, 0.0F},
    {3.30F, 5.0F},
    {3.50F, 12.0F},
    {3.60F, 20.0F},
    {3.70F, 35.0F},
    {3.75F, 45.0F},
    {3.80F, 55.0F},
    {3.90F, 68.0F},
    {4.00F, 80.0F},
    {4.10F, 91.0F},
    {4.20F, 100.0F},
}};

float clampHumidity(float relativeHumidity) {
    return std::clamp(relativeHumidity, 1.0F, limits::HUMIDITY_MAX);
}

float saturationVapourPressure(float temperatureC) {
    using namespace psychrometrics;
    return SATURATION_PRESSURE_HPA * std::exp(MAGNUS_A * temperatureC / (MAGNUS_B_C + temperatureC));
}

}

float dewPointC(float temperatureC, float relativeHumidity) {
    using namespace psychrometrics;
    const float gamma =
        std::log(clampHumidity(relativeHumidity) / 100.0F) + MAGNUS_A * temperatureC / (MAGNUS_B_C + temperatureC);
    return MAGNUS_B_C * gamma / (MAGNUS_A - gamma);
}

float absoluteHumidity(float temperatureC, float relativeHumidity) {
    const float vapourPressure = saturationVapourPressure(temperatureC) * clampHumidity(relativeHumidity) / 100.0F;
    return psychrometrics::WATER_VAPOUR_FACTOR * vapourPressure /
           static_cast<float>(temperatureC + kinetics::KELVIN_OFFSET);
}

bool condensationRisk(float surfaceTemperatureC, float dewPoint, float marginC) {
    return surfaceTemperatureC - dewPoint <= marginC;
}

float luxFromAdc(std::uint32_t raw, std::uint32_t adcMax, float referenceV) {
    using namespace light;
    const std::uint32_t bounded = std::min(raw, adcMax);
    if (bounded == 0) {
        return limits::LIGHT_MAX_LUX;
    }
    if (bounded == adcMax) {
        return 0.0F;
    }
    const float voltage = referenceV * static_cast<float>(bounded) / static_cast<float>(adcMax);
    const float resistance = SERIES_RESISTOR_OHM * voltage / (referenceV - voltage);
    const float lux = REFERENCE_LUX * std::pow(RESISTANCE_AT_10_LUX_OHM / resistance, 1.0F / GAMMA);
    return std::clamp(lux, 0.0F, limits::LIGHT_MAX_LUX);
}

float batteryVoltageFromAdc(std::uint32_t raw, std::uint32_t adcMax, float referenceV, float dividerRatio) {
    const float fraction = static_cast<float>(std::min(raw, adcMax)) / static_cast<float>(adcMax);
    return fraction * referenceV * dividerRatio;
}

std::uint8_t batteryPercent(float voltage) {
    if (voltage <= DISCHARGE_CURVE.front().first) {
        return 0;
    }
    if (voltage >= DISCHARGE_CURVE.back().first) {
        return 100;
    }
    for (std::size_t index = 1; index < DISCHARGE_CURVE.size(); ++index) {
        const auto& [upperV, upperPercent] = DISCHARGE_CURVE[index];
        if (voltage <= upperV) {
            const auto& [lowerV, lowerPercent] = DISCHARGE_CURVE[index - 1];
            const float share = (voltage - lowerV) / (upperV - lowerV);
            return static_cast<std::uint8_t>(std::lround(lowerPercent + share * (upperPercent - lowerPercent)));
        }
    }
    return 100;
}

BatteryGauge::BatteryGauge(float smoothing) : smoothing_(smoothing), voltage_(0.0F), primed_(false), percent_(0) {}

std::uint8_t BatteryGauge::update(float voltage) {
    voltage_ = primed_ ? voltage_ + smoothing_ * (voltage - voltage_) : voltage;
    primed_ = true;
    percent_ = batteryPercent(voltage_);
    return percent_;
}

bool BatteryGauge::isLow(std::uint8_t threshold) const {
    return primed_ && percent_ < threshold;
}

float BatteryGauge::voltage() const {
    return voltage_;
}

}
