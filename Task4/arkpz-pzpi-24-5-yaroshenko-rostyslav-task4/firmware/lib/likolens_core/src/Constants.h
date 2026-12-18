#pragma once

#include <cstddef>
#include <cstdint>

namespace likolens {

namespace firmware {
constexpr const char* VERSION = "1.0.0";
constexpr const char* SERIAL_PREFIX = "LL-ESP32-";
}

namespace sampling {
constexpr std::size_t SAMPLES_PER_READING = 5;
constexpr std::uint32_t SAMPLE_SPACING_MS = 2100;
constexpr float TEMPERATURE_MAX_SPREAD_C = 1.0F;
constexpr float HUMIDITY_MAX_SPREAD = 5.0F;
constexpr float LIGHT_MAX_SPREAD_RATIO = 0.25F;
constexpr std::size_t MIN_VALID_SAMPLES = 2;
}

namespace limits {
constexpr float TEMPERATURE_MIN_C = -40.0F;
constexpr float TEMPERATURE_MAX_C = 80.0F;
constexpr float HUMIDITY_MIN = 0.0F;
constexpr float HUMIDITY_MAX = 100.0F;
constexpr float LIGHT_MAX_LUX = 200000.0F;
constexpr std::uint32_t MEASURE_INTERVAL_MIN_S = 10;
constexpr std::uint32_t MEASURE_INTERVAL_MAX_S = 3600;
constexpr std::uint32_t UPLOAD_INTERVAL_MAX_S = 6 * 3600;
constexpr float CALIBRATION_OFFSET_MAX_C = 5.0F;
constexpr float CALIBRATION_OFFSET_MAX_RH = 10.0F;
constexpr std::uint32_t BROKER_PORT_MAX = 65535;
constexpr std::size_t SSID_MAX_LENGTH = 32;
constexpr std::size_t PASSWORD_MAX_LENGTH = 64;
constexpr std::size_t HOST_MAX_LENGTH = 64;
constexpr std::size_t TOKEN_MAX_LENGTH = 128;
constexpr std::size_t SERIAL_MAX_LENGTH = 64;
}

namespace defaults {
constexpr std::uint32_t MEASURE_INTERVAL_S = 60;
constexpr std::uint32_t UPLOAD_INTERVAL_S = 60;
constexpr float TEMPERATURE_MIN_C = 15.0F;
constexpr float TEMPERATURE_MAX_C = 25.0F;
constexpr float HUMIDITY_MAX = 60.0F;
constexpr const char* BROKER_HOST = "broker.emqx.io";
constexpr std::uint32_t BROKER_PORT = 8883;
constexpr const char* API_URL = "https://api.likolens.app/api/v1/telemetry";
constexpr const char* WIFI_SSID = "Wokwi-GUEST";
constexpr const char* TIMEZONE = "EET-2EEST,M3.5.0/3,M10.5.0/4";
}

namespace monitoring {
constexpr std::size_t CONFIRM_READINGS = 3;
constexpr float HYSTERESIS_C = 0.5F;
constexpr float HYSTERESIS_RH = 2.0F;
constexpr float CRITICAL_DEVIATION_C = 2.0F;
constexpr float CRITICAL_DEVIATION_RH = 10.0F;
constexpr std::uint32_t CRITICAL_DURATION_S = 30 * 60;
constexpr float COLD_CHAIN_MIN_C = 2.0F;
constexpr float FREEZE_POINT_C = 0.0F;
constexpr std::uint32_t EXCURSION_INTERVAL_S = 15;
constexpr float CONDENSATION_MARGIN_C = 2.0F;
}

namespace kinetics {
constexpr double ACTIVATION_ENERGY_J_PER_MOL = 83144.0;
constexpr double GAS_CONSTANT_J_PER_MOL_K = 8.3144;
constexpr double KELVIN_OFFSET = 273.15;
constexpr std::size_t WINDOW_HOURS = 24;
constexpr std::uint32_t SECONDS_PER_HOUR = 3600;
}

namespace psychrometrics {
constexpr float MAGNUS_A = 17.62F;
constexpr float MAGNUS_B_C = 243.12F;
constexpr float SATURATION_PRESSURE_HPA = 6.112F;
constexpr float WATER_VAPOUR_FACTOR = 216.74F;
}

namespace light {
constexpr float GAMMA = 0.7F;
constexpr float RESISTANCE_AT_10_LUX_OHM = 50000.0F;
constexpr float SERIES_RESISTOR_OHM = 10000.0F;
constexpr float REFERENCE_LUX = 10.0F;
}

namespace battery {
constexpr float DIVIDER_RATIO = 2.0F;
constexpr float SMOOTHING = 0.3F;
constexpr std::uint8_t LOW_PERCENT = 15;
constexpr float EMPTY_V = 3.0F;
constexpr float FULL_V = 4.2F;
}

namespace adc {
constexpr std::uint32_t MAX_VALUE = 4095;
constexpr float REFERENCE_V = 3.3F;
}

namespace buffering {
constexpr std::uint32_t CAPACITY = 72 * 60;
constexpr std::size_t UPLOAD_BATCH_MAX = 30;
constexpr std::uint32_t FILE_MAGIC = 0x4C4B4C42;
constexpr std::uint16_t FILE_VERSION = 1;
constexpr const char* FILE_PATH = "/readings.bin";
}

namespace network {
constexpr std::uint32_t BACKOFF_BASE_MS = 2000;
constexpr std::uint32_t BACKOFF_MAX_MS = 5 * 60 * 1000;
constexpr float BACKOFF_JITTER = 0.2F;
constexpr std::uint32_t BACKOFF_MAX_SHIFT = 16;
constexpr std::uint32_t WIFI_CONNECT_TIMEOUT_MS = 15000;
constexpr std::uint32_t TIME_SYNC_TIMEOUT_MS = 15000;
constexpr std::uint32_t HTTP_TIMEOUT_MS = 10000;
constexpr std::uint32_t CONFIG_WAIT_MS = 5000;
constexpr std::size_t MQTT_BUFFER_BYTES = 8192;
constexpr std::uint16_t MQTT_KEEPALIVE_S = 60;
constexpr const char* NTP_PRIMARY = "pool.ntp.org";
constexpr const char* NTP_SECONDARY = "time.google.com";
constexpr std::uint32_t VALID_TIME_AFTER = 1700000000;
constexpr const char* DEVICE_TOKEN_HEADER = "X-Device-Token";
}

namespace protocol {
constexpr const char* TOPIC_ROOT = "likolens/v1/devices/";
constexpr const char* TELEMETRY_TOPIC = "/telemetry";
constexpr const char* STATUS_TOPIC = "/status";
constexpr const char* CONFIG_TOPIC = "/config";
constexpr char SIGNATURE_SEPARATOR = '\n';
constexpr std::size_t SIGNATURE_HEX_LENGTH = 64;
constexpr std::uint32_t MAX_CLOCK_SKEW_S = 300;
}

namespace alarm {
constexpr std::uint32_t MUTE_DURATION_S = 30 * 60;
constexpr std::uint32_t WARNING_BLINK_MS = 1000;
constexpr std::uint32_t CRITICAL_BLINK_MS = 200;
constexpr std::uint32_t LOW_BATTERY_BLINK_MS = 3000;
}

namespace button {
constexpr std::uint32_t DEBOUNCE_MS = 40;
constexpr std::uint32_t LONG_PRESS_MS = 3000;
constexpr std::uint32_t FACTORY_RESET_MS = 10000;
}

namespace console {
constexpr std::size_t MAX_LINE_LENGTH = 200;
constexpr const char* MASK = "********";
}

namespace pins {
constexpr std::uint8_t DHT = 15;
constexpr std::uint8_t LIGHT = 34;
constexpr std::uint8_t BATTERY = 35;
constexpr std::uint8_t LED_ALARM = 26;
constexpr std::uint8_t LED_STATUS = 27;
constexpr std::uint8_t BUZZER = 25;
constexpr std::uint8_t BUTTON = 4;
}

namespace display {
constexpr std::uint8_t WIDTH = 128;
constexpr std::uint8_t HEIGHT = 64;
constexpr std::uint8_t ADDRESS = 0x3C;
}

}
