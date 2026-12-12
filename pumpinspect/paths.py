"""Application paths shared by setup, HTTP handlers, and inference workers."""

import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
WEB = ROOT / "web"
DATABASE = ROOT / "database"
VAR = Path(os.environ.get("PUMP_VAR", ROOT / "var")).resolve()
LOCAL = Path(os.environ.get("PUMP_ASSETS", ROOT / "local-assets")).resolve()
MODELS = LOCAL / "models"
VISION = PACKAGE / "vision"
OUTPUT = VAR / "inspections"
