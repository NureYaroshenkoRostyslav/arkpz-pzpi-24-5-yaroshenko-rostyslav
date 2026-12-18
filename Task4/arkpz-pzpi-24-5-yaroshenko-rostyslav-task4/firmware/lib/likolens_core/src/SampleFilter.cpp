#include "SampleFilter.h"

#include <algorithm>
#include <array>
#include <cmath>

#include "Constants.h"

namespace likolens {

namespace {

constexpr std::size_t MAX_SAMPLES = 16;

std::size_t collectFinite(const float* samples, std::size_t count, std::array<float, MAX_SAMPLES>& out) {
    std::size_t size = 0;
    for (std::size_t index = 0; index < count && size < out.size(); ++index) {
        if (std::isfinite(samples[index])) {
            out[size++] = samples[index];
        }
    }
    return size;
}

FilterResult averageAround(const float* samples, std::size_t count, float spreadFor(float, float), float spread,
                           std::size_t minValid) {
    std::array<float, MAX_SAMPLES> finite{};
    const std::size_t size = collectFinite(samples, count, finite);
    if (size < minValid || size == 0) {
        return {false, 0.0F, size};
    }
    std::array<float, MAX_SAMPLES> sorted = finite;
    const float centre = median(sorted.data(), size);
    const float allowed = spreadFor(centre, spread);
    float sum = 0.0F;
    std::size_t used = 0;
    for (std::size_t index = 0; index < size; ++index) {
        if (std::fabs(finite[index] - centre) <= allowed) {
            sum += finite[index];
            ++used;
        }
    }
    if (used < minValid) {
        return {false, centre, used};
    }
    return {true, sum / static_cast<float>(used), used};
}

float absoluteSpread(float, float spread) {
    return spread;
}

float relativeSpread(float centre, float ratio) {
    return std::max(std::fabs(centre) * ratio, ratio);
}

}

float median(float* values, std::size_t count) {
    std::sort(values, values + count);
    const std::size_t middle = count / 2;
    if (count % 2 == 1) {
        return values[middle];
    }
    return (values[middle - 1] + values[middle]) / 2.0F;
}

SampleFilter::SampleFilter(float maxSpread, std::size_t minValid) : maxSpread_(maxSpread), minValid_(minValid) {}

FilterResult SampleFilter::reduce(const float* samples, std::size_t count) const {
    return averageAround(samples, count, absoluteSpread, maxSpread_, minValid_);
}

RelativeSampleFilter::RelativeSampleFilter(float maxSpreadRatio, std::size_t minValid)
    : maxSpreadRatio_(maxSpreadRatio), minValid_(minValid) {}

FilterResult RelativeSampleFilter::reduce(const float* samples, std::size_t count) const {
    return averageAround(samples, count, relativeSpread, maxSpreadRatio_, minValid_);
}

}
