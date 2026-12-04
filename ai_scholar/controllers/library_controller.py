import logging

from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required

from ..models.database import db, SavedPaper
from ..utils.exporters import EXPORTERS

logger = logging.getLogger(__name__)

MAX_EXPORT_PAPERS = 500
MAX_TEXT_LENGTH = {'title': 1000, 'venue': 500, 'doi': 255, 'url': 1000, 'source': 50,
                   'year': 20, 'citations': 20}


class LibraryController:
    """Saved papers (personal library) and CSV/BibTeX export."""

    def __init__(self):
        self.blueprint = Blueprint('library', __name__)
        self._register_routes()

    def _register_routes(self):
        add = self.blueprint.add_url_rule
        add('/library', 'library', login_required(self.library), methods=['GET'])
        add('/library/save', 'library_save', login_required(self.save), methods=['POST'])
        add('/library/delete/<int:paper_id>', 'library_delete', login_required(self.delete), methods=['POST'])
        add('/library/export/<fmt>', 'library_export', login_required(self.export_library), methods=['GET'])
        add('/export/<fmt>', 'export_papers', login_required(self.export_posted), methods=['POST'])

    def library(self):
        papers = (db.session.query(SavedPaper).filter_by(user_id=current_user.id)
                  .order_by(SavedPaper.created_at.desc()).all())
        return render_template('library.html', papers=papers)

    def save(self):
        data = request.get_json(silent=True) or {}
        key = SavedPaper.make_key(data)
        if not key or not str(data.get('title') or '').strip():
            return jsonify({'success': False, 'error': 'A paper needs a title'}), 400

        existing = db.session.query(SavedPaper).filter_by(user_id=current_user.id, paper_key=key).first()
        if existing:
            return jsonify({'success': True, 'already_saved': True, 'id': existing.id})

        values = {f: self._text(data.get(f), MAX_TEXT_LENGTH.get(f)) for f in SavedPaper.FIELDS}
        paper = SavedPaper(user_id=current_user.id, paper_key=key, **values)
        try:
            db.session.add(paper)
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.exception("Failed to save paper")
            return jsonify({'success': False, 'error': 'Could not save the paper'}), 500
        return jsonify({'success': True, 'already_saved': False, 'id': paper.id})

    def delete(self, paper_id: int):
        paper = db.session.query(SavedPaper).filter_by(id=paper_id, user_id=current_user.id).first()
        if not paper:
            return jsonify({'success': False, 'error': 'Paper not found'}), 404
        db.session.delete(paper)
        db.session.commit()
        return jsonify({'success': True})

    def export_library(self, fmt: str):
        papers = (db.session.query(SavedPaper).filter_by(user_id=current_user.id)
                  .order_by(SavedPaper.created_at.desc()).all())
        return self._download(fmt, [p.to_dict() for p in papers], 'ai_scholar_library')

    def export_posted(self, fmt: str):
        data = request.get_json(silent=True) or {}
        papers = data.get('papers')
        if not isinstance(papers, list) or not papers:
            return jsonify({'success': False, 'error': 'No papers to export'}), 400
        papers = [p for p in papers[:MAX_EXPORT_PAPERS] if isinstance(p, dict)]
        return self._download(fmt, papers, 'ai_scholar_results')

    @staticmethod
    def _download(fmt: str, papers, basename: str):
        if fmt not in EXPORTERS:
            return jsonify({'success': False, 'error': f"Unsupported format '{fmt}'"}), 400
        render, mimetype, extension = EXPORTERS[fmt]
        return Response(
            render(papers),
            mimetype=mimetype,
            headers={'Content-Disposition': f'attachment; filename={basename}.{extension}'}
        )

    @staticmethod
    def _text(value, max_length=None):
        text = '' if value is None else str(value).strip()
        return text[:max_length] if max_length else text
