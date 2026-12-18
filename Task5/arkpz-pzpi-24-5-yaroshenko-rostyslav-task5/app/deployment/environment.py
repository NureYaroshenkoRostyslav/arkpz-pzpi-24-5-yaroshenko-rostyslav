import base64
import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.constants import EnvironmentSetup

SecretFactory = Callable[[str], str]


def generate_secret(key: str) -> str:
    if key in EnvironmentSetup.HEX_SECRETS:
        return secrets.token_hex(EnvironmentSetup.SECRET_BYTES)
    if key in EnvironmentSetup.BASE64_SECRETS:
        return base64.b64encode(secrets.token_bytes(EnvironmentSetup.SECRET_BYTES)).decode("ascii")
    if key in EnvironmentSetup.CLIENT_IDS:
        return secrets.token_hex(EnvironmentSetup.CLIENT_SUFFIX_BYTES)
    return secrets.token_urlsafe(EnvironmentSetup.PASSWORD_BYTES)


@dataclass(frozen=True, slots=True)
class EnvironmentUpdate:
    content: str
    generated: tuple[str, ...]
    added: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return bool(self.generated or self.added)


def parse_key(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith(EnvironmentSetup.COMMENT):
        return None
    key, separator, _ = stripped.partition(EnvironmentSetup.ASSIGNMENT)
    return key.strip() if separator else None


def _fill(line: str, factory: SecretFactory) -> tuple[str, str | None]:
    key = parse_key(line)
    if key is None:
        return line, None
    prefix, _, value = line.partition(EnvironmentSetup.ASSIGNMENT)
    if EnvironmentSetup.PLACEHOLDER not in value:
        return line, None
    filled = value.replace(EnvironmentSetup.PLACEHOLDER, factory(key))
    return f"{prefix}{EnvironmentSetup.ASSIGNMENT}{filled}", key


def build_environment(
    template: str, current: str | None, factory: SecretFactory = generate_secret
) -> EnvironmentUpdate:
    if current is None:
        kept, appended = template.splitlines(), []
    else:
        kept = current.splitlines()
        existing = {key for line in kept if (key := parse_key(line))}
        appended = [
            line for line in template.splitlines() if (key := parse_key(line)) and key not in existing
        ]

    filled_kept = [_fill(line, factory) for line in kept]
    filled_appended = [_fill(line, factory) for line in appended]
    lines = [line for line, _ in filled_kept]
    if filled_appended:
        lines += ["", EnvironmentSetup.APPENDED_HEADER, *(line for line, _ in filled_appended)]
    generated = tuple(key for _, key in [*filled_kept, *filled_appended] if key)
    added = tuple(key for line in appended if (key := parse_key(line)))
    return EnvironmentUpdate("\n".join(lines) + "\n", generated, added)


def write_private(path: Path, content: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, EnvironmentSetup.FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
