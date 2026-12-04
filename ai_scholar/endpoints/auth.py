from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from ..models import db, User
from ..forms import LoginForm, RegistrationForm
from ..extensions import limiter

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
        except Exception as e:
            db.session.rollback()
            flash('Registration failed. Please try again.', 'error')
    
    return render_template('auth/register.html', form=form)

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
    except Exception as e:
        searches = []
    
    return render_template('auth/profile.html', searches=searches)
