#include "Application.h"

#include <Arduino.h>
#include <LittleFS.h>
#include <esp_mac.h>
#include <esp_random.h>

#include <algorithm>
#include <cmath>
#include <cstdio>

#include "Protocol.h"

namespace likolens {

namespace {

constexpr std::uint32_t MS_PER_S = 1000;
constexpr std::uint32_t DISPLAY_REFRESH_MS = 1000;
constexpr std::size_t STATUS_TEXT = 640;
constexpr std::size_t SERIAL_SUFFIX = 8;
constexpr const char* NVS_SPACE = "likolens";
constexpr const char* PROMPT = "> ";

float randomUnit() {
    return static_cast<float>(esp_random()) / static_cast<float>(UINT32_MAX);
}

bool isNetworkSetting(const std::string& name) {
    return name == "ssid" || name == "wifi_pass" || name == "transport" || name == "broker" || name == "port" ||
           name == "tls" || name == "api_url" || name == "serial" || name == "token" || name == "tz";
}

std::string joinNames(const std::vector<std::string>& names) {
    std::string text;
    for (const std::string& name : names) {
        text += text.empty() ? name : ", " + name;
    }
    return text;
}

}

Application::Application()
    : store_(NVS_SPACE),
      repository_(store_),
      settings_(defaultSettings("")),
      editor_(settings_, repository_),
      console_(editor_, *this),
      battery_(battery::SMOOTHING),
      button_(button::DEBOUNCE_MS, button::LONG_PRESS_MS, button::FACTORY_RESET_MS),
      mqtt_(settings_, *this),
      https_(settings_, *this),
      engine_(settings_),
      uplinkBackoff_(network::BACKOFF_BASE_MS, network::BACKOFF_MAX_MS, network::BACKOFF_JITTER),
      temperatures_{},
      humidities_{},
      lights_{},
      sampleIndex_(0),
      nextSampleMs_(0),
      nextMeasureMs_(0),
      uplinkRetryMs_(0),
      nextDisplayMs_(0),
      last_{},
      lingerUntilMs_(0),
      sampling_(false),
      clockSynced_(false),
      forceUpload_(false),
      restartRequested_(false) {}

void Application::setup() {
    Serial.begin(115200);
    pinMode(pins::BUTTON, INPUT_PULLUP);
    indicators_.begin();
    display_.begin();
    display_.message("LikoLens", firmware::VERSION);
    sensors_.begin();
    store_.begin();
    settings_ = repository_.load(defaultSerial());
    engine_.reconfigure(settings_);
    network_.configure(settings_);
    if (!LittleFS.begin(true) || !flash_.begin(buffering::FILE_PATH)) {
        print("flash storage unavailable, readings are not buffered");
    }
    log_ = std::make_unique<ReadingLog>(flash_, buffering::CAPACITY);
    log_->open();
    battery_.update(sensors_.batteryVoltage());
    print(std::string("LikoLens IoT client ") + firmware::VERSION + ", serial " + settings_.serialNumber);
    print(std::to_string(log_->size()) + " buffered readings restored");
    if (!isProvisioned(settings_)) {
        print("device is not provisioned: set ssid, serial and token, type help");
    }
    Serial.print(PROMPT);
}

void Application::loop() {
    const std::uint32_t nowMs = millis();
    readConsole();
    handleButton(nowMs);
    tickMeasurement(nowMs);
    tickNetwork(nowMs);
    refreshOutputs(nowMs);
    if (restartRequested_) {
        Serial.flush();
        delay(MS_PER_S);
        ESP.restart();
    }
}

void Application::print(const std::string& text) const {
    Serial.println(text.c_str());
}

std::string Application::defaultSerial() const {
    std::uint8_t mac[6]{};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    char suffix[SERIAL_SUFFIX];
    std::snprintf(suffix, sizeof(suffix), "%02X%02X", mac[4], mac[5]);
    return std::string(firmware::SERIAL_PREFIX) + suffix;
}

void Application::readConsole() {
    while (Serial.available() > 0) {
        const char symbol = static_cast<char>(Serial.read());
        if (symbol == '\r') {
            continue;
        }
        if (symbol != '\n') {
            if (line_.size() <= console::MAX_LINE_LENGTH) {
                line_.push_back(symbol);
            }
            continue;
        }
        Serial.println();
        const std::string answer = console_.execute(line_);
        line_.clear();
        if (!answer.empty()) {
            print(answer);
        }
        Serial.print(PROMPT);
    }
}

void Application::handleButton(std::uint32_t nowMs) {
    const ButtonEvent event = button_.update(digitalRead(pins::BUTTON) == LOW, nowMs);
    if (event == ButtonEvent::ShortPress) {
        alarm_.mute(network_.now());
        print("alarm sound muted for 30 minutes");
    } else if (event == ButtonEvent::LongPress) {
        print(uploadNow());
    } else if (event == ButtonEvent::FactoryReset) {
        factoryReset();
    }
}

void Application::tickMeasurement(std::uint32_t nowMs) {
    if (!sampling_) {
        if (static_cast<std::int32_t>(nowMs - nextMeasureMs_) < 0) {
            return;
        }
        sampling_ = true;
        sampleIndex_ = 0;
        nextSampleMs_ = nowMs;
    }
    if (static_cast<std::int32_t>(nowMs - nextSampleMs_) < 0) {
        return;
    }
    temperatures_[sampleIndex_] = sensors_.temperatureC();
    humidities_[sampleIndex_] = sensors_.humidity();
    lights_[sampleIndex_] = sensors_.lightLux();
    ++sampleIndex_;
    nextSampleMs_ = nowMs + sampling::SAMPLE_SPACING_MS;
    if (sampleIndex_ == sampling::SAMPLES_PER_READING) {
        completeMeasurement(nowMs);
    }
}

void Application::completeMeasurement(std::uint32_t nowMs) {
    sampling_ = false;
    const bool clockKnown = network_.timeKnown();
    if (clockKnown && !clockSynced_) {
        engine_ = MonitorEngine(settings_);
        clockSynced_ = true;
    }
    const std::uint32_t now = network_.now();
    battery_.update(sensors_.batteryVoltage());
    last_ = engine_.process({temperatures_.data(), humidities_.data(), lights_.data(), sampleIndex_}, now);
    nextMeasureMs_ = nowMs + last_.nextIntervalS * MS_PER_S;
    if (!last_.valid) {
        print("[measure] sensor read failed");
        return;
    }
    if (!clockKnown) {
        print("[measure] clock is not synchronised, reading is checked locally but not buffered");
    } else if (!log_->push(last_.reading)) {
        print("[measure] reading was not saved to flash");
    }
    char text[STATUS_TEXT];
    std::snprintf(text, sizeof(text),
                  "[measure] %s T=%.2fC RH=%.1f%% light=%.0flx dew=%.1fC MKT24=%.2fC state=%s next=%lus buffered=%lu",
                  clockKnown ? formatIso8601(now).c_str() : "--", last_.reading.temperatureC, last_.reading.humidity, last_.reading.lightLux,
                  last_.dewPointC, last_.meanKineticC.value_or(NAN), severityName(last_.severity),
                  static_cast<unsigned long>(last_.nextIntervalS), static_cast<unsigned long>(log_->size()));
    print(text);
    if (last_.temperatureEvent != ExcursionEvent::None || last_.humidityEvent != ExcursionEvent::None) {
        const ExcursionState& state = engine_.temperatureState().severity != Severity::None ? engine_.temperatureState()
                                                                                            : engine_.humidityState();
        std::snprintf(text, sizeof(text), "[alarm] %s, max deviation %.2f, duration %lus", severityName(last_.severity),
                      state.maxDeviation, static_cast<unsigned long>(state.durationS));
        print(text);
    }
    if (last_.condensation) {
        print("[measure] condensation risk: surface is close to the dew point");
    }
}

Uplink& Application::uplink() {
    if (settings_.transport == Transport::Https) {
        return https_;
    }
    return mqtt_;
}

void Application::tickNetwork(std::uint32_t nowMs) {
    if (!isProvisioned(settings_)) {
        return;
    }
    Uplink& link = uplink();
    const std::uint32_t buffered = log_ ? log_->size() : 0;
    const bool due = forceUpload_ || uploads_.due(network_.now(), buffered, last_, settings_.uploadIntervalS);
    const bool mayIdle = settings_.powerSave && last_.severity == Severity::None && network_.timeKnown();
    if (!due && mayIdle) {
        if (network_.connected() && static_cast<std::int32_t>(nowMs - lingerUntilMs_) >= 0) {
            link.disconnect();
            network_.sleep();
        }
        if (!network_.connected()) {
            return;
        }
    }
    if (!network_.ensureConnected(nowMs) || !network_.timeKnown()) {
        return;
    }
    if (!link.connected()) {
        if (static_cast<std::int32_t>(nowMs - uplinkRetryMs_) < 0) {
            return;
        }
        if (!link.connect()) {
            uplinkRetryMs_ = nowMs + uplinkBackoff_.nextDelayMs(randomUnit());
            print(std::string("[link] ") + link.name() + " connection failed, retry later");
            return;
        }
        uplinkBackoff_.reset();
        print(std::string("[link] ") + link.name() + " connected to " +
              (settings_.transport == Transport::Mqtt ? settings_.brokerHost : settings_.apiUrl));
    }
    link.poll();
    if (!due) {
        return;
    }
    forceUpload_ = false;
    if (uploadBuffered()) {
        publishStatus();
        uploads_.uploaded(network_.now());
    }
    lingerUntilMs_ = nowMs + network::CONFIG_WAIT_MS;
}

bool Application::uploadBuffered() {
    std::array<Reading, buffering::UPLOAD_BATCH_MAX> batch{};
    std::uint32_t sent = 0;
    while (log_->size() > 0) {
        const LogSlice slice = log_->peek(batch.data(), batch.size());
        if (slice.readings > 0) {
            const std::string body = encodeTelemetry(batch.data(), slice.readings,
                                                     batteryPercent(battery_.voltage()), network_.now());
            if (!uplink().sendTelemetry(body)) {
                print("[upload] failed, readings stay in the buffer");
                return false;
            }
            sent += slice.readings;
        }
        log_->drop(slice.slots);
    }
    print("[upload] sent " + std::to_string(sent) + " readings via " + uplink().name());
    return true;
}

void Application::publishStatus() {
    const DeviceStatus status{batteryPercent(battery_.voltage()),
                              network_.rssi(),
                              millis() / MS_PER_S,
                              log_->size(),
                              engine_.severity(),
                              engine_.meanKineticC(network_.now())};
    uplink().sendStatus(encodeStatus(status, network_.now()));
}

void Application::refreshOutputs(std::uint32_t nowMs) {
    const bool batteryLow = battery_.isLow(battery::LOW_PERCENT);
    indicators_.show(alarm_.evaluate(engine_.severity(), batteryLow, settings_.buzzerEnabled, network_.now(), nowMs),
                     network_.connected() && uplink().connected());
    if (static_cast<std::int32_t>(nowMs - nextDisplayMs_) < 0) {
        return;
    }
    nextDisplayMs_ = nowMs + DISPLAY_REFRESH_MS;
    display_.show({last_.valid,
                   last_.reading.temperatureC,
                   last_.reading.humidity,
                   last_.reading.lightLux,
                   last_.dewPointC,
                   engine_.meanKineticC(network_.now()),
                   engine_.severity(),
                   network_.connected(),
                   network_.timeKnown(),
                   log_ ? log_->size() : 0,
                   batteryPercent(battery_.voltage()),
                   alarm_.muted(network_.now()),
                   network_.localClock()});
}

std::string Application::status() {
    char text[STATUS_TEXT];
    std::snprintf(text, sizeof(text),
                  "serial %s, firmware %s\n"
                  "time %s, wifi %s (rssi %ld dBm), %s %s\n"
                  "last reading: T=%.2fC RH=%.1f%% light=%.0flx dew=%.1fC\n"
                  "MKT 24h: %.2fC, state %s%s\n"
                  "limits: T %s..%s C, RH max %s %%, interval %lus, upload %lus\n"
                  "buffer %lu/%lu, overwritten %lu, battery %u%% (%.2f V)",
                  settings_.serialNumber.c_str(), firmware::VERSION,
                  network_.timeKnown() ? formatIso8601(network_.now()).c_str() : "unknown",
                  network_.connected() ? "connected" : "offline", static_cast<long>(network_.rssi()), uplink().name(),
                  uplink().connected() ? "connected" : "offline", last_.reading.temperatureC, last_.reading.humidity,
                  last_.reading.lightLux, last_.dewPointC, engine_.meanKineticC(network_.now()).value_or(NAN),
                  severityName(engine_.severity()), alarm_.muted(network_.now()) ? " (sound muted)" : "",
                  editor_.describe("t_min").c_str(), editor_.describe("t_max").c_str(),
                  editor_.describe("rh_max").c_str(), static_cast<unsigned long>(settings_.measureIntervalS),
                  static_cast<unsigned long>(settings_.uploadIntervalS), static_cast<unsigned long>(log_->size()),
                  static_cast<unsigned long>(log_->capacity()), static_cast<unsigned long>(log_->overwritten()),
                  batteryPercent(battery_.voltage()), battery_.voltage());
    return text;
}

std::string Application::measureNow() {
    nextMeasureMs_ = millis();
    return "measurement started";
}

std::string Application::uploadNow() {
    forceUpload_ = true;
    return "upload requested, " + std::to_string(log_->size()) + " readings buffered";
}

void Application::settingChanged(const std::string& name) {
    engine_.reconfigure(settings_);
    if (isNetworkSetting(name)) {
        uplink().disconnect();
        network_.configure(settings_);
        uplinkRetryMs_ = 0;
        uplinkBackoff_.reset();
    }
    if (name == "interval") {
        nextMeasureMs_ = millis();
    }
}

void Application::reboot() {
    restartRequested_ = true;
}

void Application::factoryReset() {
    repository_.erase();
    log_->clear();
    print("factory reset: settings and buffer erased");
    restartRequested_ = true;
}

void Application::persistAndReconfigure() {
    if (!repository_.save(settings_)) {
        print("[config] could not save settings to flash");
    }
    engine_.reconfigure(settings_);
}

void Application::configApplied(const std::string& source, const std::vector<std::string>& changed) {
    persistAndReconfigure();
    if (!changed.empty()) {
        print("[config] " + source + " changed: " + joinNames(changed));
        if (std::find(changed.begin(), changed.end(), "interval") != changed.end()) {
            nextMeasureMs_ = millis();
        }
    }
}

void Application::signedConfig(const std::string& payload) {
    const MessageSigner signer(settings_.deviceToken);
    const ConfigReceiver receiver(signer, topicFor(settings_.serialNumber, protocol::CONFIG_TOPIC));
    const ConfigResult result = receiver.receive(settings_, payload, network_.now());
    if (result.outcome == ConfigOutcome::Rejected) {
        print("[config] rejected: " + result.reason);
        return;
    }
    configApplied("server (mqtt)", result.changed);
}

void Application::trustedConfig(const std::string& body) {
    const auto update = decodeConfig(body);
    if (!update) {
        print("[config] malformed response");
        return;
    }
    const ConfigResult result = applyConfig(settings_, *update);
    if (result.outcome == ConfigOutcome::Rejected) {
        print("[config] rejected: " + result.reason);
        return;
    }
    configApplied("server (https)", result.changed);
}

}
