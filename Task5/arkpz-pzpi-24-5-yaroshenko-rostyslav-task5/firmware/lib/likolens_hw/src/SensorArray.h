#pragma once

#include <DHT.h>

namespace likolens {

class SensorArray {
public:
    SensorArray();

    void begin();
    float temperatureC();
    float humidity();
    float lightLux() const;
    float batteryVoltage() const;

private:
    DHT dht_;
};

}
