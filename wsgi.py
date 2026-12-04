import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env before any config module reads the environment (cwd differs on hosts)
load_dotenv(Path(__file__).resolve().parent / ".env")
os.environ.setdefault("FLASK_DEBUG", "False")

from ai_scholar.app_factory import app_factory

app = app_factory.create_app()
