import hmac
import re
import secrets
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from sqlite3 import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_db

bp = Blueprint('auth', __name__)

MIN_PASSWORD = 8
MAX_PASSWORD = 256
MAX_FAILURES = 10  # per email and address, in 15 minutes
# Checked when the email is unknown, so both cases take the same time.
DUMMY_HASH = generate_password_hash(secrets.token_hex(8))


def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(16)
    return session['csrf']


def before_request():
    if request.endpoint == 'static':
        return
    g.user = None
    if 'user_id' in session:
        g.user = get_db().execute('SELECT id, username, email FROM users WHERE id = ?',
                                  (session['user_id'],)).fetchone()
    if request.method == 'POST':
        sent = request.form.get('csrf', '')
        if not hmac.compare_digest(sent.encode(), session.get('csrf', '').encode()) or not sent:
            abort(400)


def init_app(app):
    app.before_request(before_request)
    app.jinja_env.globals['csrf_token'] = csrf_token
    app.context_processor(lambda: {'user': g.get('user')})
    app.register_blueprint(bp)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash('Log in first, then you can do that.')
            # A POST cannot be replayed after login, so return to the outing it was about.
            if request.method == 'GET':
                target = request.full_path.rstrip('?')
            elif 'outing_id' in kwargs:
                target = url_for('main.outing', outing_id=kwargs['outing_id'])
            else:
                target = url_for('main.dashboard')
            return redirect(url_for('auth.login', next=target))
        return view(*args, **kwargs)
    return wrapped


def next_url():
    """Where to go after login. Only paths on this site are allowed."""
    target = request.values.get('next', '')
    if re.match(r'/(?![/\\])[^\\\x00-\x1f]*$', target):
        return target
    return url_for('main.dashboard')


def start_session(user_id):
    session.clear()
    session['user_id'] = user_id


def validate_password(password):
    if len(password) < MIN_PASSWORD:
        return f'Use at least {MIN_PASSWORD} characters.'
    if len(password) > MAX_PASSWORD:
        return f'Use at most {MAX_PASSWORD} characters.'


@bp.route('/signup', methods=['GET', 'POST'])
def signup():
    if g.user:
        return redirect(url_for('main.dashboard'))
    errors = {}
    if request.method == 'POST':
        username = ' '.join(request.form.get('username', '').split())
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        if not 2 <= len(username) <= 30:
            errors['username'] = 'Use 2 to 30 characters.'
        if len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            errors['email'] = 'Enter an email address like name@example.com.'
        if problem := validate_password(password):
            errors['password'] = problem
        if not errors:
            db = get_db()
            try:
                user_id = db.execute(
                    'INSERT INTO users (username, email, password_hash) VALUES (?,?,?)',
                    (username, email, generate_password_hash(password))).lastrowid
                db.commit()
            except IntegrityError as e:
                if 'users.email' in str(e):
                    errors['email'] = 'There is already an account with this email. Log in instead?'
                else:
                    errors['username'] = 'Someone already uses that name. Try another.'
            else:
                target = next_url()
                start_session(user_id)
                return redirect(target)
    return render_template('signup.html', errors=errors), 422 if errors else 200


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if g.user:
        return redirect(next_url())
    error, status = None, 200
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')[:MAX_PASSWORD]
        db = get_db()
        who = f'{email.lower()[:254]} {request.remote_addr}'
        db.execute("DELETE FROM login_failures WHERE at < datetime('now', '-15 minutes')")
        failures = db.execute('SELECT count(*) FROM login_failures WHERE who = ?', (who,)).fetchone()[0]
        if failures >= MAX_FAILURES:
            error, status = 'Too many tries. Wait 15 minutes, then try again.', 429
        else:
            row = db.execute('SELECT id, password_hash FROM users WHERE email = ?', (email,)).fetchone()
            if check_password_hash(row['password_hash'] if row else DUMMY_HASH, password) and row:
                db.execute('DELETE FROM login_failures WHERE who = ?', (who,))
                db.commit()
                target = next_url()
                start_session(row['id'])
                return redirect(target)
            db.execute('INSERT INTO login_failures (who) VALUES (?)', (who,))
            error, status = 'That email and password do not match. Check both and try again.', 401
        db.commit()
    return render_template('login.html', error=error), status


@bp.post('/logout')
def logout():
    session.clear()
    flash('You are logged out. See you out there.')
    return redirect(url_for('main.index'))
