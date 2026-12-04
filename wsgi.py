import os

os.environ.setdefault("FLASK_DEBUG", "False")

from ai_scholar.app_factory import app_factory

app = app_factory.create_app()
