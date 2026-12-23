import os
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g

STAMP = '%Y-%m-%d %H:%M'

# (host, kind, title, place, days from today, time, lat, lon, notes)
# The first four are the hosts, times and cities from the original explore page.
SAMPLES = [
    ('linus torvalds', 'hiking', 'Lands End coast walk', 'Lands End, San Francisco',
     1, '10:00', 37.7799, -122.5115, 'Easy pace along the cliffs. Bring a wind layer.'),
    ('stephen sanchez', 'trekking', 'Inwood Hill ridge loop', 'Inwood Hill Park, New York',
     3, '14:00', 40.8722, -73.9252, 'A few laps of the wooded ridge. Proper shoes, please.'),
    ('abel tesfaye', 'hiking', 'Over Parliament Hill', 'Hampstead Heath, London',
     4, '11:30', 51.5597, -0.1595, 'Up for the view, then round the ponds. Can be muddy.'),
    ('Paul allen', 'trekking', 'Mount Takao at dusk', 'Takaosanguchi Station, Tokyo',
     6, '16:00', 35.6325, 139.2699, 'Meet outside the station. Bring a head torch for the way down.'),
    ('OutinHub', 'photography', 'Deer at first light', 'Richmond Park, London',
     8, '07:30', 51.4480, -0.2740, 'Long lenses only. We keep well back from the deer.'),
    ('OutinHub', 'rafting', 'Beginner raft run', 'Shivpuri, Rishikesh',
     10, '09:00', 30.1370, 78.3900, 'For first-timers who can swim. Bring dry clothes for after.'),
    ('OutinHub', 'camping', 'One night by the loch', 'Milarrochy Bay, Loch Lomond',
     12, '15:00', 56.1010, -4.5560, 'Bring your own tent and sleeping bag. Shared dinner.'),
    ('OutinHub', 'fishing', 'Quiet morning on the bank', 'Walden Pond, Concord',
     13, '06:30', 42.4390, -71.3420, 'Bring your own rod, and a licence if you need one.'),
]


def cutoff():
    """Outings starting before this are over.

    starts_at has no time zone, so wait 12 hours past UTC: that way an outing
    never disappears before it has started, wherever it is.
    """
    return (datetime.now(timezone.utc) - timedelta(hours=12)).strftime(STAMP)


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    # SQLite's own lower() only knows A-Z.
    db.create_function('fold', 1, str.lower, deterministic=True)
    return db


def get_db():
    if 'db' not in g:
        g.db = connect(current_app.config['DATABASE'])
    return g.db


def seed(db):
    today = datetime.now(timezone.utc)
    for host, kind, title, place, days, time, lat, lon, notes in SAMPLES:
        day = (today + timedelta(days=days)).strftime('%Y-%m-%d')
        db.execute('INSERT INTO outings (host_name, kind, title, place, starts_at, lat, lon, notes)'
                   ' VALUES (?,?,?,?,?,?,?,?)',
                   (host, kind, title, place, f'{day} {time}', lat, lon, notes))


def roll_samples(db):
    """Move finished sample outings on by two weeks at a time so there is something to see."""
    sql = ("UPDATE outings SET starts_at = strftime('%Y-%m-%d %H:%M', starts_at, '+14 days')"
           ' WHERE host_id IS NULL AND starts_at < ?')
    end = cutoff()
    if db.execute('SELECT 1 FROM outings WHERE host_id IS NULL AND starts_at < ?', (end,)).fetchone():
        while db.execute(sql, (end,)).rowcount:
            pass
        db.commit()


def init_app(app):
    path = app.config['DATABASE']
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = connect(path)
    db.isolation_level = None
    db.execute('BEGIN IMMEDIATE')  # two workers starting together must not both create it
    if db.execute('PRAGMA user_version').fetchone()[0] == 0:
        with app.open_resource('schema.sql', 'r') as f:
            for statement in f.read().split(';\n'):
                db.execute(statement)
        seed(db)
        db.execute('PRAGMA user_version = 1')
    db.execute('COMMIT')
    db.close()

    @app.teardown_appcontext
    def close(_exc):
        db = g.pop('db', None)
        if db is not None:
            db.close()
