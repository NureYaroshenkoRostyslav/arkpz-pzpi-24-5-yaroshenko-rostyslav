import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import BASE_DIR
from app.main import create_app

OUTPUT_PATH = BASE_DIR / "docs" / "openapi.json"


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    schema = create_app().openapi()
    OUTPUT_PATH.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OpenAPI schema written to {OUTPUT_PATH.relative_to(BASE_DIR).as_posix()}")


if __name__ == "__main__":
    main()
