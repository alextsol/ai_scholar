from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_user, logout_user, login_required, current_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from ..models import db, User
from ..forms import LoginForm, RegistrationForm, ForgotPasswordForm, ResetPasswordForm
from ..extensions import limiter
from ..utils.mailer import send_email

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('web_main.index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.query(User).filter_by(username=form.username.data).first()
        
        if user and user.check_password(form.password.data):
            is_first_login = user.last_login is None
            
            login_user(user)
            user.update_last_login()
            
            if is_first_login:
                user.clear_search_history()
                flash('Welcome! Your search history has been cleared for this session.', 'info')
            
            flash('Logged in successfully!', 'success')
            next_page = request.args.get('next')
            # Only allow same-site relative paths to prevent open redirects
            if not next_page or not next_page.startswith('/') or next_page.startswith('//') or '\\' in next_page:
                next_page = url_for('web_main.index')
            return redirect(next_page)
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('auth/login.html', form=form)

@auth_bp.route('/register', methods=['GET', 'POST'])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('web_main.index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data
        )
        user.set_password(form.password.data)
        
        try:
            db.session.add(user)
            db.session.commit()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('auth.login'))
        except Exception:
            db.session.rollback()
            current_app.logger.exception('Registration failed')
            flash('Registration failed. Please try again.', 'error')
    
    return render_template('auth/register.html', form=form)

RESET_MAX_AGE = 3600


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='password-reset')


def _load_reset_user(token):
    """Return the user for a valid token, or None. The token embeds a hash
    fragment so it stops working once the password has changed."""
    try:
        data = _reset_serializer().loads(token, max_age=RESET_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get('id'))
    if user and user.password_hash[-12:] == data.get('p'):
        return user
    return None


@auth_bp.route('/forgot', methods=['GET', 'POST'])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('web_main.index'))

    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = db.session.query(User).filter_by(email=form.email.data).first()
        if user:
            token = _reset_serializer().dumps({'id': user.id, 'p': user.password_hash[-12:]})
            link = url_for('auth.reset_password', token=token, _external=True)
            body = (f"Hi {user.username},\n\nUse this link to reset your AI Scholar password "
                    f"(valid for 1 hour):\n{link}\n\nIf you did not ask for this, ignore this email.")
            if not send_email(user.email, 'Reset your AI Scholar password', body):
                current_app.logger.warning('Password reset link (email not sent): %s', link)
        # Same answer whether or not the email exists
        flash('If that email is registered, a reset link has been sent.', 'info')
        return redirect(url_for('auth.login'))
    return render_template('auth/forgot.html', form=form)


@auth_bp.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    user = _load_reset_user(token)
    if user is None:
        flash('That reset link is invalid or has expired.', 'error')
        return redirect(url_for('auth.forgot_password'))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash('Password updated. Please log in.', 'success')
        return redirect(url_for('auth.login'))
    return render_template('auth/reset.html', form=form)


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/profile')
@login_required
def profile():
    try:
        searches = current_user.searches[:20]
        searches.sort(key=lambda x: x.created_at, reverse=True)
    except Exception:
        current_app.logger.exception('Could not load profile searches')
        searches = []
    
    return render_template('auth/profile.html', searches=searches)
