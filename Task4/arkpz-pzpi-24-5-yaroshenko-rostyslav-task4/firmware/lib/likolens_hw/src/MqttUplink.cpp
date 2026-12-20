#include "MqttUplink.h"

#include "Constants.h"
#include "Protocol.h"
#include "RootCertificates.h"

namespace likolens {

MqttUplink::MqttUplink(const DeviceSettings& settings, ConfigSink& sink) : settings_(settings), sink_(sink) {
    secure_.setCACert(certificates::TRUSTED_ROOT_CA);
    client_.setBufferSize(network::MQTT_BUFFER_BYTES);
    client_.setKeepAlive(network::MQTT_KEEPALIVE_S);
    client_.setCallback([this](char*, std::uint8_t* payload, unsigned int length) {
        sink_.signedConfig(std::string(reinterpret_cast<const char*>(payload), length));
    });
}

bool MqttUplink::connect() {
    if (client_.connected()) {
        return true;
    }
    if (settings_.brokerTls) {
        client_.setClient(secure_);
    } else {
        client_.setClient(plain_);
    }
    client_.setServer(settings_.brokerHost.c_str(), static_cast<std::uint16_t>(settings_.brokerPort));
    const std::string clientId = settings_.serialNumber;
    if (!client_.connect(clientId.c_str())) {
        return false;
    }
    return client_.subscribe(topicFor(settings_.serialNumber, protocol::CONFIG_TOPIC).c_str(), 1);
}

bool MqttUplink::connected() {
    return client_.connected();
}

void MqttUplink::poll() {
    client_.loop();
}

bool MqttUplink::publish(const std::string& topic, const std::string& body) {
    const MessageSigner signer(settings_.deviceToken);
    const std::string payload = seal(signer, topic, body);
    return client_.publish(topic.c_str(), reinterpret_cast<const std::uint8_t*>(payload.data()), payload.size());
}

bool MqttUplink::sendTelemetry(const std::string& body) {
    return publish(topicFor(settings_.serialNumber, protocol::TELEMETRY_TOPIC), body);
}

bool MqttUplink::sendStatus(const std::string& body) {
    return publish(topicFor(settings_.serialNumber, protocol::STATUS_TOPIC), body);
}

void MqttUplink::disconnect() {
    if (client_.connected()) {
        client_.disconnect();
    }
}

const char* MqttUplink::name() const {
    return "mqtt";
}

}
