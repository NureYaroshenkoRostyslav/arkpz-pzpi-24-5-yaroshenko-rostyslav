import argparse
from pathlib import Path

from app.deployment.environment import build_environment, write_private


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create or complete .env with generated secrets")
    parser.add_argument("template", type=Path)
    parser.add_argument("target", type=Path)
    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()
    current = arguments.target.read_text(encoding="utf-8-sig") if arguments.target.exists() else None
    update = build_environment(arguments.template.read_text(encoding="utf-8"), current)
    if current is not None and not update.changed:
        print(f"{arguments.target.name} is complete, nothing changed")
        return
    write_private(arguments.target, update.content)
    print(
        f"{arguments.target.name}: generated {len(update.generated)} secrets, added {len(update.added)} keys"
    )
    for key in update.generated:
        print(f"  generated {key}")


if __name__ == "__main__":
    main()
