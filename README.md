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

## Running everything in containers

`compose.yaml` runs Postgres and the app together. The app image builds the front end
and, with `PROD=true`, runs migrations, `collectstatic`, creates the superuser from the
`DJANGO_SUPERUSER_*` variables, and serves with gunicorn on port 8008.

```bash
docker compose up --build        # or: podman compose up --build (needs podman-compose)
```

Change `SECRET_KEY`, the database password and the superuser password before deploying.

# Sending data

Sensors send data with `POST /api/station/` (note the trailing slash). The body is a
JSON list of motes; each mote describes its sensors under `info` and lists readings
as `[sensor_name, value, unix_timestamp]`:

```bash
curl -X POST -H 'Content-Type: application/json' http://localhost:8008/api/station/ -d '[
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
it is sent. Sensors and datastreams are created automatically. The full format is
described in the docstring in `teleceptor/api/station.py`.

Other endpoints (log in first, or use the browsable API at the same URLs):

- `GET /api/sensors`, `GET /api/sensors/<uuid>`
- `GET /api/datastreams`, `GET /api/datastreams/<id>`
- `GET /api/readings/`, `GET /api/calibrations`

# Sensor Firmware

Sensor firmware can be found in the [SensorExamples](SensorExamples) folder. Upload the
appropriate firmware to your sensor.

The serial, TCP and xBee pollers and the soft sensors from the old CherryPy version have
not been ported to Django yet. They are kept in `teleceptor_old/` for reference.

# Teleceptor Front-End Usage

- To view sensor data that has been collected, click on a sensor stream under the _Stream Select_ tab.
- To look at a certain time period of data, select a range under the _Time Controls_ tab.
  - Hover over the graph to see data points and the time they were collected.
  - Click and drag on part of the graph to zoom in.
- Some sensor information, such as _Units_ or _Calibration_, can be edited and changes the graph.
  - Save after editing so the configuration is kept.
  - _Metadata_ cannot be changed here. Change it in the firmware and re-upload the firmware to the sensor. (_See Teleceptor Concepts_)
- If the page looks out of date after an update, reload without cache (_Ctrl+Shift+R_ in most browsers).

# Teleceptor Concepts

## Sensor

The source that posts data to the Teleceptor station API. Its data must include the
sensor's uuid and the names of each input/output.
You can find example firmware and software in the SensorExamples folder.

## Datastream

Datastreams connect sensors to readings. If a sensor fails or is replaced, its uuid
changes but its stream and history stay intact. They also organize streams in the front end.
Datastreams are created automatically when a sensor posts to the station API.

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
