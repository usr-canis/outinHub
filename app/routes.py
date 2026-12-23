import math
from datetime import datetime, timedelta, timezone

from flask import (Blueprint, abort, flash, g, redirect, render_template, request, url_for)

from app.auth import login_required
from app.db import STAMP, cutoff, get_db, roll_samples

bp = Blueprint('main', __name__)

KINDS = {
    'hiking': 'Hiking',
    'trekking': 'Trekking',
    'camping': 'Camping',
    'campfire': 'Campfire',
    'rafting': 'Rafting',
    'fishing': 'Fishing',
    'photography': 'Photography',
    'other': 'Something else',
}
WHEN = {'': 'Any time', '7': 'Next 7 days', '30': 'Next 30 days'}
PER_PAGE = 20

# Every page that lists outings needs the same facts about them.
SELECT = '''
SELECT o.*, substr(o.starts_at, 1, 10) AS day_key, o.host_id IS NULL AS is_sample, coalesce(u.username, o.host_name) AS host,
       o.starts_at < :cutoff AS is_past,
       (SELECT count(*) FROM joins WHERE outing_id = o.id) AS joined_count,
       (SELECT count(*) FROM messages WHERE outing_id = o.id) AS message_count,
       EXISTS (SELECT 1 FROM joins WHERE outing_id = o.id AND user_id = :me) AS joined,
       EXISTS (SELECT 1 FROM saves WHERE outing_id = o.id AND user_id = :me) AS saved
FROM outings o LEFT JOIN users u ON u.id = o.host_id
'''


def query(where, **params):
    params.update(cutoff=cutoff(), me=g.user['id'] if g.user else None)
    return get_db().execute(SELECT + where, params).fetchall()


def get_outing(outing_id):
    # SQLite integers are 64-bit; a longer id in the URL is simply not found.
    rows = query('WHERE o.id = :id', id=outing_id) if outing_id < 2 ** 63 else []
    if not rows:
        abort(404)
    return rows[0]


def own_outing(outing_id):
    row = get_outing(outing_id)
    if row['host_id'] != g.user['id']:
        abort(403)
    return row


@bp.app_context_processor
def shared():
    return {'KINDS': KINDS, 'WHEN': WHEN}


@bp.app_template_filter()
def day(stamp):
    d = datetime.strptime(stamp, STAMP)
    text = f'{d:%A} {d.day} {d:%B}'
    return text if d.year == datetime.now(timezone.utc).year else f'{text} {d.year}'


@bp.app_template_filter()
def clock(stamp):
    d = datetime.strptime(stamp, STAMP)
    return f'{d.hour % 12 or 12}:{d:%M %p}'


@bp.route('/')
def index():
    roll_samples(get_db())
    soon = query('WHERE NOT o.cancelled AND o.starts_at >= :cutoff ORDER BY o.starts_at, o.id LIMIT 3')
    return render_template('home.html', soon=soon)


@bp.route('/explore')
def explore():
    roll_samples(get_db())
    q = request.args.get('q', '').strip()[:80]
    kind = request.args.get('kind', '')
    when = request.args.get('when', '')
    page = min(max(request.args.get('page', 1, type=int), 1), 10_000)
    kind = kind if kind in KINDS else ''
    when = when if when in WHEN else ''

    where = 'WHERE NOT o.cancelled AND o.starts_at >= :cutoff'
    params = {}
    if kind:
        where += ' AND o.kind = :kind'
        params['kind'] = kind
    if when:
        where += ' AND o.starts_at < :until'
        params['until'] = (datetime.now(timezone.utc) + timedelta(days=int(when))).strftime(STAMP)
    # Every word has to appear somewhere; instr() keeps % and _ literal.
    for i, word in enumerate(q.lower().split()):
        where += (f" AND instr(fold(o.title || ' ' || o.place || ' ' || o.kind || ' ' || o.notes || ' '"
                  f" || coalesce(u.username, o.host_name)), :w{i})")
        params[f'w{i}'] = word
    rows = query(where + ' ORDER BY o.starts_at, o.id LIMIT :limit OFFSET :offset',
                 limit=PER_PAGE + 1, offset=(page - 1) * PER_PAGE, **params)
    return render_template('explore.html', outings=rows[:PER_PAGE], more=len(rows) > PER_PAGE,
                           page=page, q=q, kind=kind, when=when)


@bp.route('/outings/<int:outing_id>')
def outing(outing_id):
    return render_outing(outing_id)


def render_outing(outing_id, error=None, draft=''):
    row = get_outing(outing_id)
    db = get_db()
    people = db.execute('SELECT u.username FROM joins j JOIN users u ON u.id = j.user_id'
                        ' WHERE j.outing_id = ? ORDER BY j.rowid', (outing_id,)).fetchall()
    messages = db.execute('SELECT m.*, u.username FROM messages m JOIN users u ON u.id = m.user_id'
                          ' WHERE m.outing_id = ? ORDER BY m.id', (outing_id,)).fetchall()
    return render_template('outing.html', o=row, people=people, messages=messages,
                           error=error, draft=draft)


def read_form():
    """Return (values to store, errors by field) from the outing form."""
    f = {k: request.form.get(k, '').strip()
         for k in ('title', 'kind', 'place', 'date', 'time', 'notes', 'lat', 'lon')}
    errors = {}
    if not 3 <= len(f['title']) <= 80:
        errors['title'] = 'Give it a name of 3 to 80 characters.'
    if f['kind'] not in KINDS:
        errors['kind'] = 'Pick an activity.'
    if not 3 <= len(f['place']) <= 120:
        errors['place'] = 'Say where to meet, in 3 to 120 characters.'
    if len(f['notes']) > 1000:
        errors['notes'] = 'Keep the notes under 1000 characters.'
    try:
        starts_at = datetime.strptime(f'{f["date"]} {f["time"]}', STAMP).strftime(STAMP)
        if starts_at < cutoff():
            errors['date'] = 'That time has already passed. Pick a later one.'
    except ValueError:
        starts_at = None
        errors['date'] = 'Pick both a date and a start time.'
    lat = lon = None
    if f['lat'] or f['lon']:
        try:
            lat, lon = float(f['lat']), float(f['lon'])
            if not (math.isfinite(lat) and abs(lat) <= 85 and math.isfinite(lon) and abs(lon) <= 180):
                raise ValueError
        except ValueError:
            errors['lat'] = 'Enter both numbers (latitude -85 to 85, longitude -180 to 180), or clear both.'
    return dict(title=f['title'], kind=f['kind'], place=f['place'], starts_at=starts_at,
                notes=f['notes'], lat=lat, lon=lon), errors


@bp.route('/outings/new', methods=['GET', 'POST'])
@login_required
def add():
    errors = {}
    if request.method == 'POST':
        values, errors = read_form()
        if not errors:
            db = get_db()
            new_id = db.execute(
                'INSERT INTO outings (host_id, title, kind, place, starts_at, notes, lat, lon) VALUES'
                ' (:host_id, :title, :kind, :place, :starts_at, :notes, :lat, :lon)',
                dict(values, host_id=g.user['id'])).lastrowid
            db.commit()
            flash('Posted. People can now find it on Explore.')
            return redirect(url_for('.outing', outing_id=new_id))
    return render_template('form.html', form=request.form, errors=errors, o=None), 422 if errors else 200


@bp.route('/outings/<int:outing_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(outing_id):
    row = own_outing(outing_id)
    form, errors = dict(row), {}
    form['date'], form['time'] = row['starts_at'].split(' ')
    if request.method == 'POST':
        form = request.form
        values, errors = read_form()
        if not errors:
            db = get_db()
            db.execute('UPDATE outings SET title = :title, kind = :kind, place = :place,'
                       ' starts_at = :starts_at, notes = :notes, lat = :lat, lon = :lon WHERE id = :id',
                       dict(values, id=outing_id))
            db.commit()
            flash('Changes saved.')
            return redirect(url_for('.outing', outing_id=outing_id))
    return render_template('form.html', form=form, errors=errors, o=row), 422 if errors else 200


@bp.post('/outings/<int:outing_id>/cancel')
@login_required
def cancel(outing_id):
    own_outing(outing_id)
    cancelled = request.form.get('on') == '1'
    db = get_db()
    db.execute('UPDATE outings SET cancelled = ? WHERE id = ?', (cancelled, outing_id))
    db.commit()
    flash('Cancelled. Anyone who joined will see that on their dashboard.' if cancelled
          else 'It is back on, and back on Explore.')
    return redirect(url_for('.outing', outing_id=outing_id))


def toggle(table, outing_id):
    """Add or remove the user's row, depending on the button that was pressed."""
    on = request.form.get('on') == '1'
    sql = (f'INSERT OR IGNORE INTO {table} (user_id, outing_id) VALUES (?, ?)' if on
           else f'DELETE FROM {table} WHERE user_id = ? AND outing_id = ?')
    db = get_db()
    db.execute(sql, (g.user['id'], outing_id))
    db.commit()
    return on


@bp.post('/outings/<int:outing_id>/join')
@login_required
def join(outing_id):
    row = get_outing(outing_id)
    if request.form.get('on') == '1':
        reason = ('This is a sample, so there is nobody to meet. You can save it instead.' if row['is_sample']
                  else 'You are hosting this one, so you are already going.' if row['host_id'] == g.user['id']
                  else 'This outing was cancelled.' if row['cancelled']
                  else 'This outing is already over.' if row['is_past'] else None)
        if reason:
            flash(reason)
            return redirect(url_for('.outing', outing_id=outing_id))
    flash("You're in. It's on your dashboard." if toggle('joins', outing_id)
          else 'You left this outing. You can join again any time before it starts.')
    return redirect(url_for('.outing', outing_id=outing_id))


@bp.post('/outings/<int:outing_id>/save')
@login_required
def save(outing_id):
    get_outing(outing_id)
    flash('Saved. Find it on your dashboard.' if toggle('saves', outing_id) else 'Removed from saved.')
    if request.form.get('from') == 'dashboard':
        return redirect(url_for('.dashboard'))
    return redirect(url_for('.outing', outing_id=outing_id))


@bp.post('/outings/<int:outing_id>/messages')
@login_required
def reach_out(outing_id):
    row = get_outing(outing_id)
    if row['is_sample']:
        flash('This is a sample, so there is nobody to answer.')
        return redirect(url_for('.outing', outing_id=outing_id))
    body = request.form.get('body', '').strip()
    if not 1 <= len(body) <= 500:
        return render_outing(outing_id, error='Write something first, up to 500 characters.', draft=body), 422
    db = get_db()
    db.execute('INSERT INTO messages (outing_id, user_id, body) VALUES (?,?,?)',
               (outing_id, g.user['id'], body))
    db.commit()
    flash('Message posted.')
    return redirect(url_for('.outing', outing_id=outing_id, _anchor='reach-out'))


@bp.post('/outings/<int:outing_id>/messages/<int:message_id>/delete')
@login_required
def delete_message(outing_id, message_id):
    db = get_db()
    if message_id >= 2 ** 63 or not db.execute(
            'DELETE FROM messages WHERE id = ? AND outing_id = ? AND user_id = ?',
            (message_id, outing_id, g.user['id'])).rowcount:
        abort(404)
    db.commit()
    flash('Message deleted.')
    return redirect(url_for('.outing', outing_id=outing_id, _anchor='reach-out'))


@bp.route('/dashboard')
@login_required
def dashboard():
    roll_samples(get_db())
    mine = query('WHERE o.host_id = :me OR o.id IN (SELECT outing_id FROM joins WHERE user_id = :me)'
                 ' OR o.id IN (SELECT outing_id FROM saves WHERE user_id = :me) ORDER BY o.starts_at, o.id')
    coming = [o for o in mine if not o['is_past']]
    return render_template(
        'dash.html',
        going=[o for o in coming if o['joined']],
        hosting=[o for o in coming if o['host_id'] == g.user['id']],
        saved=[o for o in coming if o['saved']],
        past=[o for o in reversed(mine) if o['is_past']])
