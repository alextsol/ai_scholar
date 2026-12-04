import logging

from ai_scholar.app_factory import app_factory
from runtime import get_config_name

logger = logging.getLogger(__name__)


def main():
    """Main entry point for AI Scholar"""
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    try:
        app = app_factory.create_app()
        debug = get_config_name() == 'development'
        app.run(debug=debug, host='127.0.0.1', port=5000)
    except Exception:
        logger.exception("Failed to start AI Scholar")
        return 1

    return 0

if __name__ == '__main__':
    exit(main())
