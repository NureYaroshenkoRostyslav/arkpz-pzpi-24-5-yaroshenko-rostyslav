#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <string>

#include "ButtonClassifier.h"
#include "CommandConsole.h"
#include "Constants.h"
#include "Environment.h"
#include "FlashBlockStorage.h"
#include "HttpsUplink.h"
#include "Indicators.h"
#include "MonitorEngine.h"
#include "MqttUplink.h"
#include "NetworkLink.h"
#include "NvsStore.h"
#include "ReadingLog.h"
#include "SensorArray.h"
#include "Settings.h"
#include "StatusDisplay.h"

namespace likolens {

class Application : public ConsoleActions, public ConfigSink {
public:
    Application();

    void setup();
    void loop();

    std::string status() override;
    std::string measureNow() override;
    std::string uploadNow() override;
    void settingChanged(const std::string& name) override;
    void reboot() override;
    void factoryReset() override;

    void signedConfig(const std::string& payload) override;
    void trustedConfig(const std::string& body) override;

private:
    void readConsole();
    void handleButton(std::uint32_t nowMs);
    void tickMeasurement(std::uint32_t nowMs);
    void completeMeasurement(std::uint32_t nowMs);
    void tickNetwork(std::uint32_t nowMs);
    bool uploadBuffered();
    void publishStatus();
    void refreshOutputs(std::uint32_t nowMs);
    void configApplied(const std::string& source, const std::vector<std::string>& changed);
    void persistAndReconfigure();
    Uplink& uplink();
    std::string defaultSerial() const;
    void print(const std::string& text) const;

    NvsStore store_;
    SettingsRepository repository_;
    DeviceSettings settings_;
    SettingsEditor editor_;
    CommandConsole console_;
    FlashBlockStorage flash_;
    std::unique_ptr<ReadingLog> log_;
    SensorArray sensors_;
    BatteryGauge battery_;
    StatusDisplay display_;
    Indicators indicators_;
    ButtonClassifier button_;
    NetworkLink network_;
    MqttUplink mqtt_;
    HttpsUplink https_;
    MonitorEngine engine_;
    AlarmPolicy alarm_;
    UploadScheduler uploads_;
    Backoff uplinkBackoff_;
    std::array<float, sampling::SAMPLES_PER_READING> temperatures_;
    std::array<float, sampling::SAMPLES_PER_READING> humidities_;
    std::array<float, sampling::SAMPLES_PER_READING> lights_;
    std::size_t sampleIndex_;
    std::uint32_t nextSampleMs_;
    std::uint32_t nextMeasureMs_;
    std::uint32_t uplinkRetryMs_;
    std::uint32_t nextDisplayMs_;
    CycleReport last_;
    std::uint32_t lingerUntilMs_;
    bool sampling_;
    bool clockSynced_;
    bool forceUpload_;
    bool restartRequested_;
    std::string line_;
};

}
