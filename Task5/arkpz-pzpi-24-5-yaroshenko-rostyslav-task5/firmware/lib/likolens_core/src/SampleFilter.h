#pragma once

#include <cstddef>

namespace likolens {

struct FilterResult {
    bool valid;
    float value;
    std::size_t used;
};

class SampleFilter {
public:
    SampleFilter(float maxSpread, std::size_t minValid);

    FilterResult reduce(const float* samples, std::size_t count) const;

private:
    float maxSpread_;
    std::size_t minValid_;
};

class RelativeSampleFilter {
public:
    RelativeSampleFilter(float maxSpreadRatio, std::size_t minValid);

    FilterResult reduce(const float* samples, std::size_t count) const;

private:
    float maxSpreadRatio_;
    std::size_t minValid_;
};

float median(float* values, std::size_t count);

}
