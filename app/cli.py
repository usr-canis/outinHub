import click
from werkzeug.security import generate_password_hash

from app.auth import validate_password
from app.db import get_db


def init_app(app):
    @app.cli.command('remove-samples')
    @click.confirmation_option(prompt='Delete all sample outings, and saves of them?')
    def remove_samples():
        """Delete the sample outings before real use."""
        db = get_db()
        n = db.execute('DELETE FROM outings WHERE host_id IS NULL').rowcount
        db.commit()
        click.echo(f'Removed {n} sample outings.')

    @app.cli.command('reset-password')
    @click.argument('email')
    @click.password_option()
    def reset_password(email, password):
        """Set a new password for the account with this EMAIL."""
        if problem := validate_password(password):
            raise click.ClickException(problem)
        db = get_db()
        changed = db.execute('UPDATE users SET password_hash = ? WHERE email = ?',
                             (generate_password_hash(password), email)).rowcount
        db.commit()
        if not changed:
            raise click.ClickException(f'No account uses {email}. Check the spelling.')
        click.echo('Password changed.')
