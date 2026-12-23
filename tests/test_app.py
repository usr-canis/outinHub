import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app

PASSWORD = 'long-enough'


def future(days=5):
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime('%Y-%m-%d')


@pytest.fixture
def app(tmp_path):
    return create_app({'TESTING': True, 'SECRET_KEY': 'test', 'DATABASE': str(tmp_path / 'test.db')})


@pytest.fixture
def db(app):
    db = sqlite3.connect(app.config['DATABASE'], isolation_level=None)
    db.row_factory = sqlite3.Row
    yield db
    db.close()


class Browser:
    def __init__(self, app):
        self.client = app.test_client()

    def get(self, url):
        r = self.client.get(url, follow_redirects=True)
        return r.status_code, r.get_data(as_text=True)

    def raw(self, url, follow=False, **data):
        token = re.search(r'name="csrf" value="(\w+)"', self.get('/login')[1] + self.get('/dashboard')[1])[1]
        return self.client.post(url, data={'csrf': token, **data}, follow_redirects=follow)

    def post(self, url, **data):
        r = self.raw(url, follow=True, **data)
        return r.status_code, r.get_data(as_text=True)

    def signup(self, name):
        assert self.post('/signup', username=name, email=f'{name}@example.com', password=PASSWORD)[0] == 200
        return self


@pytest.fixture
def ana(app):
    return Browser(app).signup('ana')


@pytest.fixture
def ben(app):
    return Browser(app).signup('ben')


@pytest.fixture
def visitor(app):
    return Browser(app)


def add(browser, **changes):
    data = dict(title='Ridge walk', kind='hiking', place='North car park', date=future(), time='09:00')
    r = browser.raw('/outings/new', **{**data, **changes})
    assert r.status_code == 302, r.get_data(as_text=True)
    return r.location


# --- accounts

def test_signup_logout_login(ana, db):
    assert 'Welcome, ana!' in ana.get('/dashboard')[1]
    stored = db.execute('SELECT password_hash FROM users').fetchone()[0]
    assert PASSWORD not in stored and stored.startswith('scrypt:')
    ana.post('/logout')
    assert '<h1>Log in</h1>' in ana.get('/dashboard')[1]
    assert ana.post('/login', email='ana@example.com', password='wrong-password')[0] == 401
    assert 'Welcome, ana!' in ana.post('/login', email='ANA@example.com', password=PASSWORD)[1]


@pytest.mark.parametrize('change, message', [
    ({'email': 'ANA@example.com'}, 'already an account'),
    ({'username': 'Ana'}, 'already uses that name'),
    ({'password': 'short'}, 'at least 8'),
    ({'email': 'nope'}, 'like name@example.com'),
])
def test_signup_problems(ana, visitor, change, message):
    status, page = visitor.post('/signup', **{'username': 'cy', 'email': 'cy@example.com', 'password': PASSWORD, **change})
    assert status == 422 and message in page


def test_login_is_limited(ana, visitor):
    for _ in range(10):
        assert visitor.post('/login', email='ana@example.com', password='bad')[0] == 401
    assert visitor.post('/login', email='ana@example.com', password=PASSWORD)[0] == 429


def test_forms_need_a_csrf_token(ana):
    assert ana.client.post('/logout').status_code == 400
    assert ana.client.post('/outings/1/save', data={'csrf': 'x', 'on': 1}).status_code == 400
    assert ana.client.get('/logout').status_code == 405


@pytest.mark.parametrize('target, goes_to', [
    ('/outings/1', '/outings/1'), ('//evil.test', '/dashboard'), ('/\\evil.test', '/dashboard'),
    ('https://evil.test', '/dashboard'), ('/\t/evil.test', '/dashboard'),
])
def test_login_only_returns_to_this_site(ana, visitor, target, goes_to):
    r = visitor.raw('/login', email='ana@example.com', password=PASSWORD, next=target)
    assert r.location == goes_to


def test_secret_key_is_generated_once(tmp_path, monkeypatch):
    from app import load_secret_key
    monkeypatch.delenv('SECRET_KEY', raising=False)
    key = load_secret_key(tmp_path)
    assert len(key) == 64 and load_secret_key(tmp_path) == key
    assert (tmp_path / 'secret_key').stat().st_mode & 0o777 == 0o600


# --- explore

def test_explore_lists_labelled_samples(visitor):
    page = visitor.get('/explore')[1]
    assert 'Lands End coast walk' in page and 'linus torvalds' in page
    assert page.count('<span class="tag">Sample</span>') == 8


@pytest.mark.parametrize('query, found, hidden', [
    ('q=TOKYO', 'Mount Takao', 'Lands End'),
    ('q=london+deer', 'Deer at first light', 'Parliament Hill'),
    ('kind=rafting', 'Beginner raft run', 'Lands End'),
    ('when=7', 'Lands End', 'Beginner raft run'),
    ('q=%25', 'Nothing matches that', 'Lands End'),
    ('kind=bogus&page=x', 'Lands End', 'Nothing matches'),
])
def test_search_and_filters(visitor, query, found, hidden):
    page = visitor.get('/explore?' + query)[1]
    assert found in page and hidden not in page


def test_finished_samples_roll_forward(visitor, db):
    db.execute("UPDATE outings SET starts_at = '2020-01-01 10:00' WHERE id = 1")
    assert 'Lands End coast walk' in visitor.get('/explore')[1]


def test_missing_outing(visitor):
    assert visitor.get('/outings/999')[0] == 404
    assert visitor.get('/outings/' + '9' * 30)[0] == 404


# --- saving, joining, hosting

def test_save_shows_on_own_dashboard_only(ana, ben):
    ana.post('/outings/1/save', on=1)
    ana.post('/outings/1/save', on=1)
    assert 'Lands End' in ana.get('/dashboard')[1]
    assert 'Lands End' not in ben.get('/dashboard')[1]
    ana.post('/outings/1/save', on=0, **{'from': 'dashboard'})
    assert 'Lands End' not in ana.get('/dashboard')[1]


def test_visitor_is_sent_to_login_and_back(visitor):
    r = visitor.raw('/outings/1/save', on=1)
    assert r.location == '/login?next=/outings/1'


def test_samples_cannot_be_joined(ana, db):
    assert 'nobody to meet' in ana.post('/outings/1/join', on=1)[1]
    assert db.execute('SELECT count(*) FROM joins').fetchone()[0] == 0


def test_add_join_cancel_reinstate(ana, ben):
    url = add(ana, title='<b>Ridge</b>', lat='51.5', lon='-0.1')
    assert '&lt;b&gt;Ridge' in ben.get('/explore')[1]
    assert 'ana (host), ben' in ben.post(url + '/join', on=1)[1]
    assert 'ben' not in Browser(ben.client.application).get(url)[1]
    ana.post(url + '/cancel', on=1)
    assert 'Ridge' not in ben.get('/explore')[1]
    assert 'Cancelled' in ben.get('/dashboard')[1]
    ana.post(url + '/cancel', on=0)
    assert 'Ridge' in ben.get('/explore')[1]


@pytest.mark.parametrize('change, message', [
    ({'date': '2020-01-01'}, 'already passed'), ({'date': 'soon'}, 'Pick both'),
    ({'title': ' '}, '3 to 80'), ({'kind': 'golf'}, 'Pick an activity'),
    ({'lat': 'nan', 'lon': '1'}, 'both numbers'), ({'lat': '10'}, 'both numbers'),
])
def test_add_problems_keep_what_was_typed(ana, change, message):
    data = {'title': 'Ridge walk', 'kind': 'hiking', 'place': 'Car park', 'date': future(), 'time': '09:00', **change}
    status, page = ana.post('/outings/new', **data)
    assert status == 422 and message in page and 'value="Car park"' in page


def test_only_the_host_can_change_an_outing(ana, ben):
    url = add(ana)
    assert ben.get(url + '/edit')[0] == 403
    assert ben.post(url + '/cancel', on=1)[0] == 403
    assert ana.get('/outings/1/edit')[0] == 403
    r = ana.raw(url + '/edit', title='New name', kind='hiking', place='Car park', date=future(), time='09:00')
    assert r.status_code == 302 and 'New name' in ana.get(url)[1]


def test_reach_out(ana, ben, db):
    url = add(ana)
    assert 'Is it steep?' in ben.post(url + '/messages', body='Is it steep?')[1]
    assert '1 message' in ana.get('/dashboard')[1]
    assert ana.post(url + '/messages/1/delete')[0] == 404
    assert ben.post(url + '/messages/1/delete')[0] == 200
    assert db.execute('SELECT count(*) FROM messages').fetchone()[0] == 0
    assert ben.post(url + '/messages', body=' ')[0] == 422


# --- commands

def test_commands(app, ana, visitor, db):
    run = app.test_cli_runner().invoke
    ana.post('/outings/1/save', on=1)
    assert 'Removed 8' in run(args=['remove-samples', '--yes']).output
    assert 'Nothing planned yet' in visitor.get('/explore')[1]
    assert run(args=['reset-password', 'ana@example.com', '--password', 'brand-new-one']).exit_code == 0
    assert run(args=['reset-password', 'x@example.com', '--password', 'brand-new-one']).exit_code == 1
    assert 'Welcome, ana!' in visitor.post('/login', email='ana@example.com', password='brand-new-one')[1]
