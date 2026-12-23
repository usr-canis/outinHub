import os
import secrets

from flask import Flask, render_template

from app import auth, cli, db, routes


def load_secret_key(folder):
    """SECRET_KEY from the environment, or one generated once and kept in instance/."""
    if os.environ.get('SECRET_KEY'):
        return os.environ['SECRET_KEY']
    path = os.path.join(folder, 'secret_key')
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as f:
        key = f.read().strip()
    if not key:
        raise RuntimeError(f'{path} is empty. Delete it and start again.')
    return key


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.environ.get('DATABASE') or os.path.join(app.instance_path, 'outinhub.db'),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('SECURE_COOKIES') == '1',
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    app.config.update(config or {})
    if not app.config.get('SECRET_KEY'):
        os.makedirs(app.instance_path, exist_ok=True)
        app.config['SECRET_KEY'] = load_secret_key(app.instance_path)

    db.init_app(app)
    auth.init_app(app)
    app.register_blueprint(routes.bp)
    cli.init_app(app)

    @app.after_request
    def security_headers(response):
        # Map tiles are the only thing loaded from another site.
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        return response

    def error_page(code, title, message):
        return lambda e: (render_template('error.html', title=title, message=message), code)

    app.register_error_handler(400, error_page(
        400, 'That form expired', 'Nothing was changed. Go back, reload the page and send it again.'))
    app.register_error_handler(403, error_page(
        403, 'That one is not yours', 'Only the person who posted it can change it.'))
    app.register_error_handler(404, error_page(
        404, 'Off the trail', 'There is no page here. The link may be old or mistyped.'))
    app.register_error_handler(500, error_page(
        500, 'Something broke on our side', 'It is not you. Try again in a moment.'))
    return app
