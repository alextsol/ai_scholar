from datetime import datetime, timedelta

from flask import Blueprint, abort, current_app, render_template
from flask_login import current_user, login_required
from sqlalchemy import func

from ..models.database import db, SavedPaper, SearchHistory, User


class AdminController:
    """Usage statistics page, restricted to usernames listed in ADMIN_USERNAMES."""

    def __init__(self):
        self.blueprint = Blueprint('admin', __name__)
        self.blueprint.add_url_rule('/admin', 'dashboard', login_required(self.dashboard), methods=['GET'])

    def dashboard(self):
        if current_user.username not in current_app.config['ADMIN_USERNAMES']:
            abort(403)

        since = datetime.utcnow() - timedelta(days=14)
        per_day = (db.session.query(func.date(SearchHistory.created_at), func.count())
                   .filter(SearchHistory.created_at >= since)
                   .group_by(func.date(SearchHistory.created_at))
                   .order_by(func.date(SearchHistory.created_at).desc()).all())
        top_queries = (db.session.query(SearchHistory.query, func.count().label('n'))
                       .group_by(SearchHistory.query).order_by(func.count().desc()).limit(10).all())
        backends = (db.session.query(SearchHistory.backend, func.count())
                    .group_by(SearchHistory.backend).order_by(func.count().desc()).all())

        return render_template(
            'admin.html',
            totals={
                'users': db.session.query(func.count(User.id)).scalar(),
                'searches': db.session.query(func.count(SearchHistory.id)).scalar(),
                'saved': db.session.query(func.count(SavedPaper.id)).scalar(),
            },
            per_day=per_day, top_queries=top_queries, backends=backends,
        )
