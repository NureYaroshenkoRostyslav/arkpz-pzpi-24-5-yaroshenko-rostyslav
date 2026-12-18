import logging
import signal
import threading
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.reasoncodes import ReasonCode
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utc_now
from app.core.config import Settings, get_settings
from app.core.constants import DeviceMessaging, Heartbeat
from app.core.heartbeat import beat, heartbeat_path
from app.db.session import get_session_factory
from app.domain.device_messages import MessageKind, topic_for
from app.integrations.mqtt import build_client
from app.services.device_gateway import DeviceMessageError, DeviceMessageService
from app.services.devices import TelemetryService
from app.services.incidents import IncidentService
from app.services.notifications import NotificationPublisher
from app.services.settings import load_system_config
from app.services.storage import StorageMonitoringService

logger = logging.getLogger(__name__)

SUBSCRIPTIONS = [(topic_for("+", kind.value), DeviceMessaging.QOS) for kind in MessageKind]


def build_message_service(session: Session) -> DeviceMessageService:
    config = load_system_config(session)
    publisher = NotificationPublisher(session)
    storage = StorageMonitoringService(session, config.monitoring, publisher)
    incidents = IncidentService(session, config.monitoring, publisher)
    telemetry = TelemetryService(session, config.monitoring, storage, incidents, publisher)
    return DeviceMessageService(session, telemetry)


class DeviceGateway:
    def __init__(self, settings: Settings, session_factory: sessionmaker[Session]) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._client = build_client(settings, settings.mqtt_client_id)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def run(self, stop: threading.Event) -> None:
        host = self._settings.mqtt_host
        if not host:
            raise SystemExit("MQTT_HOST is not configured")
        heartbeat = heartbeat_path(self._settings.heartbeat_dir, Heartbeat.GATEWAY)
        self._client.connect_async(host, self._settings.mqtt_port, DeviceMessaging.KEEPALIVE_S)
        self._client.loop_start()
        try:
            while not stop.is_set():
                if self._client.is_connected():
                    beat(heartbeat)
                stop.wait(Heartbeat.GATEWAY_INTERVAL_S)
        finally:
            self._client.disconnect()
            self._client.loop_stop()

    def _on_connect(
        self, client: mqtt.Client, userdata: Any, flags: Any, reason: ReasonCode, properties: Any
    ) -> None:
        if reason.is_failure:
            logger.error("Broker refused the connection: %s", reason)
            return
        client.subscribe(SUBSCRIPTIONS)
        logger.info("Connected to %s, listening on %s", self._settings.mqtt_host, DeviceMessaging.TOPIC_ROOT)

    def _on_message(self, client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        payload = bytes(message.payload)
        with self._session_factory() as session:
            try:
                reply = build_message_service(session).handle(message.topic, payload, utc_now())
            except DeviceMessageError as error:
                session.rollback()
                logger.warning("Message on %s rejected: %s", message.topic, error.reason)
                return
            except Exception:
                session.rollback()
                logger.exception("Message on %s failed", message.topic)
                return
        if reply is not None:
            client.publish(reply.topic, reply.payload, qos=DeviceMessaging.QOS, retain=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    gateway = DeviceGateway(get_settings(), get_session_factory())
    stop = threading.Event()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signal_number, lambda *_: stop.set())
    gateway.run(stop)


if __name__ == "__main__":
    main()
