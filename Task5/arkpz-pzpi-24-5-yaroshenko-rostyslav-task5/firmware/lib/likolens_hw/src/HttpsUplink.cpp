#include "HttpsUplink.h"

#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>

#include <memory>

#include "Constants.h"
#include "RootCertificates.h"

namespace likolens {

namespace {

constexpr int HTTP_OK = 200;
constexpr const char* HTTPS_SCHEME = "https://";

bool isHttps(const std::string& url) {
    return url.rfind(HTTPS_SCHEME, 0) == 0;
}

}

HttpsUplink::HttpsUplink(const DeviceSettings& settings, ConfigSink& sink) : settings_(settings), sink_(sink) {}

bool HttpsUplink::connect() {
    return WiFi.status() == WL_CONNECTED;
}

bool HttpsUplink::connected() {
    return WiFi.status() == WL_CONNECTED;
}

void HttpsUplink::poll() {}

bool HttpsUplink::sendTelemetry(const std::string& body) {
    std::unique_ptr<WiFiClient> client;
    if (isHttps(settings_.apiUrl)) {
        auto secure = std::make_unique<WiFiClientSecure>();
        secure->setCACert(certificates::TRUSTED_ROOT_CA);
        client = std::move(secure);
    } else {
        client = std::make_unique<WiFiClient>();
    }
    HTTPClient http;
    http.setTimeout(network::HTTP_TIMEOUT_MS);
    if (!http.begin(*client, settings_.apiUrl.c_str())) {
        return false;
    }
    http.addHeader("Content-Type", "application/json");
    http.addHeader(network::DEVICE_TOKEN_HEADER, settings_.deviceToken.c_str());
    std::string payload = body;
    const int status = http.POST(reinterpret_cast<std::uint8_t*>(payload.data()), payload.size());
    if (status != HTTP_OK) {
        http.end();
        return false;
    }
    JsonDocument response;
    const bool parsed = deserializeJson(response, http.getString()) == DeserializationError::Ok;
    http.end();
    if (parsed && response["config"].is<JsonObjectConst>()) {
        std::string config;
        serializeJson(response["config"], config);
        sink_.trustedConfig(config);
    }
    return true;
}

bool HttpsUplink::sendStatus(const std::string&) {
    return true;
}

void HttpsUplink::disconnect() {}

const char* HttpsUplink::name() const {
    return "https";
}

}
