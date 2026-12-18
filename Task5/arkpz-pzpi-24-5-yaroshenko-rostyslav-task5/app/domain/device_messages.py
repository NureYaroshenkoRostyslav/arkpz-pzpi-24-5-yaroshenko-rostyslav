import hashlib
import hmac
from dataclasses import dataclass
from enum import StrEnum

from app.core.constants import DeviceMessaging


class MessageKind(StrEnum):
    TELEMETRY = DeviceMessaging.TELEMETRY
    STATUS = DeviceMessaging.STATUS


@dataclass(frozen=True, slots=True)
class DeviceTopic:
    serial_number: str
    kind: MessageKind


@dataclass(frozen=True, slots=True)
class SealedMessage:
    body: str
    signature: str


def topic_for(serial_number: str, suffix: str) -> str:
    return f"{DeviceMessaging.TOPIC_ROOT}/{serial_number}/{suffix}"


def parse_topic(topic: str) -> DeviceTopic | None:
    prefix = f"{DeviceMessaging.TOPIC_ROOT}/"
    if not topic.startswith(prefix):
        return None
    parts = topic.removeprefix(prefix).split("/")
    if len(parts) != 2 or not parts[0] or parts[1] not in MessageKind.__members__.values():
        return None
    return DeviceTopic(parts[0], MessageKind(parts[1]))


def signing_key(token_hash: str) -> bytes:
    return bytes.fromhex(token_hash)


def sign(key: bytes, topic: str, body: str) -> str:
    return hmac.new(key, f"{topic}{DeviceMessaging.SEPARATOR}{body}".encode(), hashlib.sha256).hexdigest()


def verify(key: bytes, topic: str, message: SealedMessage) -> bool:
    return hmac.compare_digest(sign(key, topic, message.body), message.signature)


def seal(key: bytes, topic: str, body: str) -> str:
    return f"{body}{DeviceMessaging.SEPARATOR}{sign(key, topic, body)}"


def unseal(payload: str) -> SealedMessage | None:
    body, separator, signature = payload.rpartition(DeviceMessaging.SEPARATOR)
    if not separator or len(signature) != DeviceMessaging.SIGNATURE_HEX_LENGTH:
        return None
    return SealedMessage(body, signature)
