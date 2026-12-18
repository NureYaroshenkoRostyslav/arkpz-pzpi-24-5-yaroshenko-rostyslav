#pragma once

#include "MonitorEngine.h"

namespace likolens {

class Indicators {
public:
    void begin();
    void show(const IndicatorState& state, bool online);

private:
    bool buzzing_ = false;
};

}
