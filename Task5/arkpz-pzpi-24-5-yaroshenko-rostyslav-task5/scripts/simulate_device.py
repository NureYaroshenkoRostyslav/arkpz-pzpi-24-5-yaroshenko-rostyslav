import argparse
from datetime import UTC, datetime, timedelta

import httpx2

DEFAULT_URL = "http://127.0.0.1:8000/api/v1/telemetry"
DEVICE_HEADER = "X-Device-Token"


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a series of one-minute readings ending now")
    parser.add_argument("temperatures", nargs="+", type=float)
    parser.add_argument("--token", required=True)
    parser.add_argument("--battery", type=int)
    parser.add_argument("--url", default=DEFAULT_URL)
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    now = datetime.now(UTC)
    count = len(arguments.temperatures)
    readings = [
        {"measured_at": (now - timedelta(minutes=count - index - 1)).isoformat(), "temperature_c": value}
        for index, value in enumerate(arguments.temperatures)
    ]
    response = httpx2.post(
        arguments.url,
        headers={DEVICE_HEADER: arguments.token},
        json={"readings": readings, "battery_level": arguments.battery},
    )
    print(response.status_code, response.text)


if __name__ == "__main__":
    main()
