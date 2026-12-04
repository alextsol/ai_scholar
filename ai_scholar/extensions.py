from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf import CSRFProtect

# In-memory counters: fine for a single process; use RATELIMIT_STORAGE_URI for several workers.
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=["120 per minute"])


@limiter.request_filter
def _skip_static() -> bool:
    return request.endpoint == "static"
