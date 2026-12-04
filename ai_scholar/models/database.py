from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    history_cleared_at = db.Column(db.DateTime)
    
    searches = db.relationship('SearchHistory', backref='user', lazy=True, cascade='all, delete-orphan')
    saved_papers = db.relationship('SavedPaper', backref='user', lazy=True, cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def update_last_login(self):
        self.last_login = datetime.utcnow()
        db.session.commit()
    
    def clear_search_history(self):
        db.session.query(SearchHistory).filter_by(user_id=self.id).delete()
        self.history_cleared_at = datetime.utcnow()
        db.session.commit()
    
    def get_recent_searches(self, limit=10):
        return db.session.query(SearchHistory).filter_by(user_id=self.id)\
            .order_by(SearchHistory.created_at.desc())\
            .limit(limit).all()
    
    def __repr__(self):
        return f'<User {self.username}>'

class SavedPaper(db.Model):
    """A paper a user bookmarked from the search results (their personal library)."""
    __tablename__ = 'saved_papers'
    __table_args__ = (db.UniqueConstraint('user_id', 'paper_key', name='uq_saved_user_paper'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    paper_key = db.Column(db.String(500), nullable=False)
    title = db.Column(db.String(1000), nullable=False)
    authors = db.Column(db.Text)
    year = db.Column(db.String(20))
    venue = db.Column(db.String(500))
    doi = db.Column(db.String(255))
    url = db.Column(db.String(1000))
    citations = db.Column(db.String(20))
    source = db.Column(db.String(50))
    abstract = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    FIELDS = ('title', 'authors', 'year', 'venue', 'doi', 'url', 'citations', 'source', 'abstract')

    @staticmethod
    def make_key(paper):
        """Identify a paper by DOI, else URL, else lower-cased title."""
        for field in ('doi', 'url', 'title'):
            value = str(paper.get(field) or '').strip().lower()
            if value and value not in ('#', 'n/a'):
                return value[:500]
        return ''

    def to_dict(self):
        data = {field: getattr(self, field) for field in self.FIELDS}
        data['id'] = self.id
        return data


class SearchHistory(db.Model):
    __tablename__ = 'search_history'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    query = db.Column(db.String(500), nullable=False)
    backend = db.Column(db.String(50), nullable=False)
    mode = db.Column(db.String(20), default='single')
    results_count = db.Column(db.Integer, default=0)
    search_params = db.Column(db.Text)
    results_html = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'query': self.query,
            'backend': self.backend,
            'mode': self.mode,
            'results_count': self.results_count,
            'created_at': self.created_at.isoformat(),
            'search_params': self.search_params,
            'results_html': self.results_html
        }
    
    def __repr__(self):
        return f'<SearchHistory {self.query} by User {self.user_id}>'
