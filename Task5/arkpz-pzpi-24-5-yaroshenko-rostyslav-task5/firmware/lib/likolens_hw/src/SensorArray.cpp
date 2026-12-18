#include "SensorArray.h"

#include "Constants.h"
#include "Environment.h"

namespace likolens {

SensorArray::SensorArray() : dht_(pins::DHT, DHT22) {}

void SensorArray::begin() {
    dht_.begin();
    analogReadResolution(12);
    analogSetPinAttenuation(pins::LIGHT, ADC_11db);
    analogSetPinAttenuation(pins::BATTERY, ADC_11db);
}

float SensorArray::temperatureC() {
    return dht_.readTemperature();
}

float SensorArray::humidity() {
    return dht_.readHumidity();
}

float SensorArray::lightLux() const {
    return luxFromAdc(analogRead(pins::LIGHT), adc::MAX_VALUE, adc::REFERENCE_V);
}

float SensorArray::batteryVoltage() const {
    return batteryVoltageFromAdc(analogRead(pins::BATTERY), adc::MAX_VALUE, adc::REFERENCE_V, battery::DIVIDER_RATIO);
}

}
