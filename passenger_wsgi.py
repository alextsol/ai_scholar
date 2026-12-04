import os
import sys

project_home = os.path.dirname(os.path.abspath(__file__))
if project_home not in sys.path:
    sys.path = [project_home] + sys.path

os.environ['FLASK_DEBUG'] = 'False'

from ai_scholar.app_factory import app_factory
application = app_factory.create_app()

if __name__ == "__main__":
    application.run()
