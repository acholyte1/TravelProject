import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"), interpolate=False)

_required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
_missing = [name for name in _required if not os.getenv(name)]
if _missing:
    raise RuntimeError(
        f"Missing required database environment variables: {', '.join(_missing)}. "
        "Set them in the environment or in the project's .env file."
    )

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_NAME = os.environ["DB_NAME"]
