#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

#include "Constants.h"

namespace likolens {

double arrheniusTerm(double temperatureC);

double meanKineticTemperatureC(double termSum, std::uint32_t count);

class KineticTemperature {
public:
    KineticTemperature();

    void add(float temperatureC, std::uint32_t unixTime);
    std::optional<float> value(std::uint32_t now) const;
    std::uint32_t samples(std::uint32_t now) const;

private:
    struct Bucket {
        std::uint32_t hour;
        double termSum;
        std::uint32_t count;
    };

    bool inWindow(const Bucket& bucket, std::uint32_t currentHour) const;

    std::array<Bucket, kinetics::WINDOW_HOURS> buckets_;
};

}
