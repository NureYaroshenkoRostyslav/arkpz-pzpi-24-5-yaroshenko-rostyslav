import ssl

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from app.core.config import Settings
from app.core.constants import DeviceMessaging
from app.services.device_gateway import OutgoingMessage


def build_client(settings: Settings, client_id: str) -> mqtt.Client:
    client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=client_id)
    if settings.mqtt_tls:
        ca_file = str(settings.mqtt_ca_file) if settings.mqtt_ca_file else None
        client.tls_set(ca_certs=ca_file, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    if settings.mqtt_username:
        client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
    client.reconnect_delay_set(DeviceMessaging.RECONNECT_MIN_S, DeviceMessaging.RECONNECT_MAX_S)
    return client


class MqttConfigPublisher:
    def __init__(self, settings: Settings) -> None:
        if not settings.mqtt_host:
            raise ValueError("MQTT host is not configured")
        self._settings = settings
        self._host = settings.mqtt_host

    def publish(self, message: OutgoingMessage) -> None:
        client = build_client(self._settings, f"{self._settings.mqtt_client_id}-api")
        client.connect(self._host, self._settings.mqtt_port, DeviceMessaging.KEEPALIVE_S)
        client.loop_start()
        try:
            info = client.publish(message.topic, message.payload, qos=DeviceMessaging.QOS, retain=True)
            info.wait_for_publish(DeviceMessaging.PUBLISH_TIMEOUT_S)
            if not info.is_published():
                raise TimeoutError("MQTT broker did not acknowledge the configuration")
        finally:
            client.disconnect()
            client.loop_stop()
