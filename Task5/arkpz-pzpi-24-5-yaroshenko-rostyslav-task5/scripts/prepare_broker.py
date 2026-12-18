import argparse
from pathlib import Path

from app.core.clock import utc_now
from app.deployment.broker import BrokerSettings, prepare_broker


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Issue MQTT broker certificates and write the bridge config")
    parser.add_argument("certificate_dir", type=Path)
    parser.add_argument("config_dir", type=Path)
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    report = prepare_broker(arguments.certificate_dir, arguments.config_dir, BrokerSettings(), utc_now())
    print(
        "Broker CA: {}; server certificate: {}; bridge: {}".format(
            "issued" if report.authority_issued else "kept",
            "issued" if report.server_issued else "kept",
            "enabled" if report.bridge_enabled else "disabled",
        )
    )


if __name__ == "__main__":
    main()
