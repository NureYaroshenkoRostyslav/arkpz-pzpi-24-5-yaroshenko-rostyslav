#include "KineticTemperature.h"

#include <cmath>

namespace likolens {

namespace {

constexpr double ACTIVATION_RATIO = kinetics::ACTIVATION_ENERGY_J_PER_MOL / kinetics::GAS_CONSTANT_J_PER_MOL_K;

}

double arrheniusTerm(double temperatureC) {
    return std::exp(-ACTIVATION_RATIO / (temperatureC + kinetics::KELVIN_OFFSET));
}

double meanKineticTemperatureC(double termSum, std::uint32_t count) {
    return ACTIVATION_RATIO / -std::log(termSum / static_cast<double>(count)) - kinetics::KELVIN_OFFSET;
}

KineticTemperature::KineticTemperature() : buckets_{} {}

bool KineticTemperature::inWindow(const Bucket& bucket, std::uint32_t currentHour) const {
    return bucket.count > 0 && bucket.hour <= currentHour && currentHour - bucket.hour < kinetics::WINDOW_HOURS;
}

void KineticTemperature::add(float temperatureC, std::uint32_t unixTime) {
    const std::uint32_t hour = unixTime / kinetics::SECONDS_PER_HOUR;
    Bucket& bucket = buckets_[hour % kinetics::WINDOW_HOURS];
    if (bucket.hour != hour || bucket.count == 0) {
        bucket = {hour, 0.0, 0};
    }
    bucket.termSum += arrheniusTerm(temperatureC);
    ++bucket.count;
}

std::uint32_t KineticTemperature::samples(std::uint32_t now) const {
    const std::uint32_t currentHour = now / kinetics::SECONDS_PER_HOUR;
    std::uint32_t count = 0;
    for (const Bucket& bucket : buckets_) {
        if (inWindow(bucket, currentHour)) {
            count += bucket.count;
        }
    }
    return count;
}

std::optional<float> KineticTemperature::value(std::uint32_t now) const {
    const std::uint32_t currentHour = now / kinetics::SECONDS_PER_HOUR;
    double termSum = 0.0;
    std::uint32_t count = 0;
    for (const Bucket& bucket : buckets_) {
        if (inWindow(bucket, currentHour)) {
            termSum += bucket.termSum;
            count += bucket.count;
        }
    }
    if (count == 0) {
        return std::nullopt;
    }
    return static_cast<float>(meanKineticTemperatureC(termSum, count));
}

}
