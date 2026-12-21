# Teleceptor

Teleceptor is an open-source data logger and dashboard. Sensors ("motes") POST their
readings to a REST API; the web front end lets you browse datastreams and graph them.

Teleceptor is a Django application backed by PostgreSQL, with an AngularJS front end
built by webpack.

# Getting Started

## Requirements

| Tool       | Version | Notes                                                    |
|------------|---------|----------------------------------------------------------|
| Python     | 3.12    |                                                          |
| Node.js    | 18      | webpack 3 does not build on newer Node; use `nvm install 18` |
| PostgreSQL | 14      | Easiest to run in a container (podman or docker)         |

## Local development (Teleceptor local, Postgres in a container)

1. Clone the repo:

   ```bash
   git clone https://github.com/visgence/teleceptor.git
   cd teleceptor
   ```

2. Start PostgreSQL. With podman (replace `podman` with `docker` if you prefer):

   ```bash
   podman run -d --name teleceptor-pg \
       -e POSTGRES_DB=tele -e POSTGRES_USER=tele -e POSTGRES_PASSWORD=password \
       -p 5432:5432 -v teleceptor-pgdata:/var/lib/postgresql/data \
       docker.io/library/postgres:14
   ```

   These credentials match the defaults in `teleceptor/settings.py`, so no further
   configuration is needed. Later, start it again with `podman start teleceptor-pg`.

3. Create a virtualenv and install the Python dependencies:

   ```bash
   python3.12 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

4. Install the front-end dependencies and build the bundle:

   ```bash
   nvm use 18
   npm install --legacy-peer-deps
   npm run webpack
   ```

   This writes `static/dist/` and `webpack-stats.json`, which the index page needs.

5. Create the database tables and an admin user:

   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```

6. Run the server:

   ```bash
   python manage.py runserver 0.0.0.0:8008
   ```

   Open http://localhost:8008 and log in. The Django admin is at http://localhost:8008/admin/.

7. Optionally, load test data (a mote with two sensors and a sine curve of readings):

   ```bash
   python manage.py loadFixtures            # last 2 hours
   python manage.py loadFixtures --range day   # also: week, month
   ```

### Tests

With the Postgres container running and the venv active:

```bash
python manage.py test teleceptor
```

Django creates and drops a separate `test_tele` database, so your data is not touched.
`npm test` runs the same thing, and `npm run lint` runs the HTML, SCSS, JavaScript and
Python (pylint errors-only) linters.

### Front-end development

`npm run watch` rebuilds the bundle whenever files in `src/` change. `npm start` runs
the watcher and the Django dev server together (activate the venv first).

`npm run buildProduction` makes a minified build. We don't use webpack's `-p` flag
because it makes UglifyJS mangle names, which breaks AngularJS dependency injection.
The production config sets the environment and runs UglifyJS itself.

## Configuration

Settings are read from environment variables in `teleceptor/settings.py`:

| Variable      | Default            | Purpose                                                  |
|---------------|--------------------|----------------------------------------------------------|
| `DB_NAME`     | `tele`             | Postgres database                                        |
| `DB_USER`     | `tele`             | Postgres user                                            |
| `DB_PASSWORD` | `password`         | Postgres password                                        |
| `DB_HOST`     | `localhost`        | Postgres host                                            |
| `DB_PORT`     | `5432`             | Postgres port                                            |
| `SECRET_KEY`  | insecure dev key   | **Set this in production.**                              |
| `DEBUG`       | `True`             | Set to `false` in production                             |
| `PROD`        | `False`            | Turns on proxy/HTTPS/CSRF settings for running behind a reverse proxy |
| `HOSTNAME`    | `localhost`        | Public hostname; used for CSRF trusted origins when `PROD=true` |

## Users and access

Every page and API needs a login, except the station API that motes post to.
**Superusers** see and change everything. Other users see only the sensors assigned to
their groups, and access follows from a sensor to its datastream and that datastream's
readings (including readings from earlier sensors on the same datastream).

To give someone access, log in to `/admin/` as a superuser:

1. **Create a group** (Authentication and Authorization → Groups), for example one per
   customer. The group page has a **Sensors** picker to choose the group's sensors.
2. Or assign from the sensor list (Teleceptor → Sensors): search for a station prefix
   such as `current_monitor_3844be0ea00c`, select the sensors, choose **Add selected
   sensors to group**, pick the group in the box next to it and click Go.
3. **Create the user** (Users → Add user) and add them to the group. Leave *Staff status*
   off so they cannot open the admin.

What group members can do in the GUI:

- See graphs, readings, sensor info and calibrations for their sensors.
- Edit a datastream's name, description, paths and min/max.
- Not edit sensors (units, calibration, uuid) or use the manual entry tab; those are
  superuser-only.

New sensors created by a station post have no groups, so only superusers see them until
they are assigned. When a sensor is replaced, add the new sensor to the same groups,
because access follows the datastream's current sensor.

### API keys

Scripts and tools such as Grafana use an API key instead of a browser login. In the admin,
create a user for the tool, add it to the groups whose sensors it should see, then create a
key for it under Auth Token → Tokens. The client sends it as a header:

```bash
curl -H 'Authorization: Token <key>' http://localhost:8008/api/sensors
```

## Running everything in containers

`compose.yaml` runs Postgres and the app together. The app image builds the front end
and, with `PROD=true`, runs migrations, `collectstatic`, creates the superuser from the
`DJANGO_SUPERUSER_*` variables, and serves with gunicorn on port 8008.

```bash
docker compose up --build        # or: podman compose up --build (needs podman-compose)
```

Change `SECRET_KEY`, the database password and the superuser password before deploying.

### Migrations

Migrations are committed in `teleceptor/migrations/`. Make model changes and run
`python manage.py makemigrations` in development, then commit the new migration file. Never
run `makemigrations` on a server: the container applies committed migrations with
`migrate` at startup.

Servers deployed before commit `445707e` generated their own `0001_initial.py` at startup.
Before deploying a new migration to one of them, check that the copy inside the container
matches the repo (apart from the `Generated by Django ... on <date>` comment):

```bash
podman exec teleceptor_teleceptor_1 cat teleceptor/migrations/0001_initial.py | diff - teleceptor/migrations/0001_initial.py
podman exec teleceptor_teleceptor_1 bash -c 'source venv/bin/activate && python manage.py showmigrations teleceptor'
```

### Updating a podman deployment

The code is copied into the image at build time, so a `git pull` takes effect only after
the image is rebuilt and the container is recreated. Run these steps from the checkout that
`compose.yaml` is in:

1. **Check the server.** The working tree should be clean, and the database should be
   in the `teleceptor_pgdata` named volume (the data must not live inside the container):

   ```bash
   git status
   podman inspect teleceptor_postgres_1 --format '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{"\n"}}{{end}}'
   ```

2. **Pull and tag the current image for rollback** (use the commit you're deploying in the
   tag name):

   ```bash
   git pull
   podman tag localhost/teleceptor_teleceptor:latest localhost/teleceptor_teleceptor:pre-<commit>
   ```

3. **Build.** The running site is not affected, so do this before the restart to keep
   downtime short:

   ```bash
   podman-compose build teleceptor
   ```

4. **Back up the database**, especially before deploying a migration:

   ```bash
   podman exec teleceptor_postgres_1 pg_dump -U tele -Fc tele > ~/tele-$(date +%F).dump
   ```

5. **Recreate the containers.** The site is down for about 15 seconds:

   ```bash
   podman-compose up -d --force-recreate teleceptor
   ```

   podman-compose recreates the Postgres container as well (version 1.5 also recreates the
   network). That is safe because the data is in the volume. **Never run
   `podman-compose down -v`**: `-v` deletes the volume and the database with it.

6. **Check the logs:**

   ```bash
   podman logs teleceptor_postgres_1 2>&1 | tail -5
   podman logs teleceptor_teleceptor_1 2>&1 | tail -30
   ```

   Postgres should say "database system was shut down at ...", meaning it reopened the
   existing data. A new, empty database would print initialization messages instead. In the
   app log, expect `migrate` output, `CommandError: Error: That username is already taken.`
   (harmless: the superuser already exists), then gunicorn `Listening at: http://0.0.0.0:8008`.

7. **Check that the app works and data is arriving:**

   ```bash
   curl -s -o /dev/null -w '%{http_code} -> %{redirect_url}\n' http://localhost:8008/   # expect 302 to /accounts/login/
   podman exec teleceptor_postgres_1 psql -U tele -d tele -c "select sensor_id, count(*), to_timestamp(max(timestamp)) from teleceptor_sensorreading where timestamp > extract(epoch from now()) - 300 group by 1"
   ```

**Rollback:** re-tag the old image as `latest` and recreate the container:

```bash
podman tag localhost/teleceptor_teleceptor:pre-<commit> localhost/teleceptor_teleceptor:latest
podman-compose up -d --force-recreate teleceptor
```

The old code can't undo a migration the new code applied. If the deploy included a
migration, either reverse it with the new image first (`python manage.py migrate teleceptor
<previous_migration>`) or restore the backup from step 4.

When you no longer need the rollback image, remove it with `podman rmi localhost/teleceptor_teleceptor:pre-<commit>`.

# Sending data

Sensors send data with `POST /api/station` or `POST /api/station/`; Django accepts both.
Deployed motes use `/api/station` **without** the slash, because the Caddy front end
answers `/api/station/` itself with an empty 200 and never forwards it to Teleceptor.
The station API needs no login, and its URL and payload format must not change without
updating the motes; the tests in `teleceptor/tests.py` cover both URL forms.

The body is a JSON list of motes; each mote describes its sensors under `info` and lists readings
as `[sensor_name, value, unix_timestamp]`:

```bash
curl -X POST -H 'Content-Type: application/json' http://localhost:8008/api/station -d '[
  {
    "info": {
      "uuid": "mote1",
      "name": "mote1",
      "out": [
        {"name": "temp", "sensor_type": "float", "scale": [1, 0], "timestamp": 1700000000}
      ]
    },
    "readings": [["temp", 21.5, 1700000000]]
  }
]'
```

Every sensor must include a `timestamp` (the time of its calibration) the first time
it is sent. Sensors and datastreams are created automatically.

**[docs/api.md](docs/api.md) is the full API reference:** the station format and response,
and the sensors, datastreams, readings and calibrations endpoints with their permissions.

# Sensors

Motes post straight to the station API over HTTP; there is no basestation or poller in
between. Any device or script that can send the JSON in [docs/api.md](docs/api.md) works,
for example the ESP32 current monitors (`current_monitor_<mac>`), which post once a minute.
[SensorExamples/solar](SensorExamples/solar) has a Python script that reads a Morningstar
solar charge controller and posts its values.

# The original CherryPy version

The original CherryPy version of Teleceptor, with its serial, TCP and xBee pollers, soft
sensors and Arduino serial firmware examples, has been removed from `master`. It is kept
on the **`teleceptor_old`** branch (`git checkout teleceptor_old`).

# Teleceptor Front-End Usage

- To view sensor data that has been collected, click on a sensor stream under the _Stream Select_ tab.
- To look at a certain time period of data, select a range under the _Time Controls_ tab.
  - Hover over the graph to see data points and the time they were collected.
  - Click and drag on part of the graph to zoom in.
- Superusers can edit sensor information, such as _Units_ or _Calibration_, which changes the graph.
  Group members can edit the datastream's name, description, paths and min/max (see Users and access).
  - Save after editing so the configuration is kept.
  - A mote that sends `units` or `description` overwrites those on its next post.
  - _Metadata_ cannot be changed here. Change it in the firmware and re-upload the firmware to the sensor. (_See Teleceptor Concepts_)
- If the page looks out of date after an update, reload without cache (_Ctrl+Shift+R_ in most browsers).

# Teleceptor Concepts

## Sensor

One measurement channel on a mote, identified by its uuid (the mote's uuid plus the
channel name, e.g. `current_monitor_3844be0ea00c_adc0`). Sensors are created automatically
the first time a mote posts them to the station API. Access is granted per sensor through
groups.

## Datastream

Datastreams connect sensors to readings. If a sensor fails or is replaced, its uuid
changes but its stream and history stay intact. They also organize streams in the front end.
Datastreams are created automatically when a sensor posts to the station API. To swap
in a replacement sensor, change the datastream's sensor in the admin, and add the new
sensor to the same groups so its users keep access to the history.

## Sensor Reading

The raw value from a sensor, with the timestamp of when the reading occurred and the
datastream it belongs to.

## License

#### 2014 Visgence Inc.

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <http://www.gnu.org/licenses/>
