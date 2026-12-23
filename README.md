# OutinHub

For people who want company outdoors: find a hike, a camp or a raft run that someone is already
planning, join it, or post your own.

![Explore page](docs/explore.png)

## What it does

- **Explore** upcoming outings by day. Search by place, host or word, and filter by activity and date.
- **Join** an outing, **save** it for later, or **reach out** to the host with a message on its page.
- **Add activity** to host your own, with an optional map pin. Hosts can edit, cancel and put back on.
- **Dashboard** shows where you are going, what you host and what you saved.

A new database starts with eight outings tagged "Sample". They are made up, including the hosts, so
they can be saved but not joined. When their date passes they move on by two weeks.

## Run it

Needs Python 3.9 or newer. No API keys, accounts or outside services.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:6969. Data is kept in `instance/outinhub.db`.

| Variable | Default | Use |
| --- | --- | --- |
| `SECRET_KEY` | generated once in `instance/secret_key` | Signs login cookies |
| `DATABASE` | `instance/outinhub.db` | SQLite file |
| `PORT` | `6969` | Port for `python run.py` |
| `SECURE_COOKIES` | off | Set to `1` when served over HTTPS |
| `FLASK_DEBUG` | off | Set to `1` for local debugging only |

For a real site, serve `run:app` with a WSGI server over HTTPS, set `SECURE_COOKIES=1`, and run:

```sh
flask --app run remove-samples
```

There is no email, so a forgotten password is reset by whoever runs the site:

```sh
flask --app run reset-password someone@example.com
```

## Test

```sh
pip install -r requirements-dev.txt
pytest
```

## Limits

- Times are local to the meeting point and carry no time zone, so an outing stays listed for up to
  about a day after it starts.
- Email addresses are not verified, and there is no moderation or blocking.
- Login attempts are limited per email and network address. Behind a proxy, configure Werkzeug's
  `ProxyFix` so the real address is seen.
- Map pictures come from openstreetmap.org, so opening a page with a map contacts that site.
  Everything else is served locally and still works if the map does not load.

Bundled: [Leaflet](https://leafletjs.com) (BSD-2-Clause) and the
[Overpass](https://overpassfont.org) typeface (OFL).
