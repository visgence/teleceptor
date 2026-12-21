# Teleceptor API

All endpoints return JSON. Routes are defined in `teleceptor/urls.py`.

## Authentication

| Endpoint | Who can use it |
|----------|----------------|
| `POST /api/station` | Anyone. No login, so motes can post. |
| Everything else under `/api/` | A logged-in browser session, or an API key |

Without a login or key, requests get **403**. To use an API key, create one in the admin
(Auth Token → Tokens) for a user and send it as a header:

```
Authorization: Token <key>
```

A key sees exactly what its user sees.

**What a user sees.** Superusers see everything. Other users see only sensors that share a
group with them (`Sensor.groups`), plus those sensors' datastreams, the readings on those
datastreams, and their calibrations. Asking for anything else answers as if it doesn't
exist (an `error` key in the JSON, or an empty list).

**Browser writes** (`PUT`) with a session need Django's CSRF token in the `X-CSRFToken`
header; the GUI does this automatically. API-key requests don't need it.

---

## Station: `POST /api/station`

How motes send data. `/api/station/` (with a slash) works too, but deployed motes use
`/api/station` because the Caddy front end answers `/api/station/` itself. **Don't change
this endpoint's URL, request format or response without updating the motes.** The tests in
`teleceptor/tests.py` pin the contract.

### Request

`Content-Type: application/json`. The body is a list of motes, even for one mote:

```json
[
  {
    "info": {
      "uuid": "current_monitor_3844be0ea00c",
      "out": [
        {
          "name": "_adc0",
          "sensor_type": "float",
          "units": "A",
          "model": "CT 30A:1V",
          "description": "ADC0 CT RMS volts at ADC",
          "scale": [30.0, 0.0],
          "timestamp": 1797891300
        }
      ],
      "in": []
    },
    "readings": [
      ["_adc0", 0.42, 1797891300]
    ]
  }
]
```

**Mote (`info`)**

- `uuid` (required): identifies the mote. Other keys in `info` (`name`, `model`,
  `description`, ...) are accepted and ignored.
- `out`: sensors the mote reports (outputs). `in`: sensors that accept input
  (see Messages below). Either may be empty or left out.

**Sensor (each entry in `out` / `in`)**

- `name` (required): the sensor's uuid is `info.uuid + name`, e.g.
  `current_monitor_3844be0ea00c` + `_adc0`.
- `timestamp` (required when the sensor is first created): unix seconds.
- `scale`: calibration coefficients in decreasing polynomial degree
  (`[30, 0]` means `30x + 0`). Used only when the sensor is first created; after that the
  calibration set in Teleceptor wins. Defaults to `[1, 0]`.
- `sensor_type`, `units`, `model`, `description`, `meta_data` (object): optional.
  **Sent on every post, these overwrite the stored values**, so a mote that sends `units`
  will undo a units change made in the GUI.
- Don't send any other keys (such as `calibration_timestamp`). Unknown keys make creating
  the sensor fail.

**Readings:** `[sensor_name, raw_value, unix_seconds]`, where `sensor_name` is the `name`
from the sensor list (not the full uuid). Values are stored raw; the calibration is applied
when displaying.

### What happens

- A sensor seen for the first time is created with a calibration and a datastream (in the
  folder `/new_sensors`). It has no groups, so only superusers see it until it's assigned.
- Each reading is stored on its sensor's datastream.

### Response

Always HTTP 200 with a JSON object. Motes should treat an `error` key as failure:

```json
{"info": "[<Sensor: current_monitor_3844be0ea00c_adc0>]", "newValues": "{}"}
```

```json
{"info": [], "newValues": {}, "error": "'timestamp'", "statusCode": "400"}
```

`info` and `newValues` are Python-formatted strings kept for compatibility; don't parse them.

### Messages

For sensors listed under `in`, `newValues` was meant to carry queued commands for the mote.
There's currently no API to create messages, so it is always empty.

---

## Sensors

### `GET /api/sensors`

```json
{"sensors": [{"uuid": "...", "name": "...", "units": "A", "sensor_type": "float",
              "model": "...", "description": "...", "last_value": "", "sensor_IOtype": false,
              "meta_data": null,
              "last_calibration": {"id": "...", "timestamp": 1797891277, "user": "",
                                   "coefficients": [30, 0]}}]}
```

### `GET /api/sensors/<uuid>`

`{"sensor": {...}}`, or `{"error": "..."}` if it doesn't exist or isn't visible.

### `PUT /api/sensors` (superuser only)

Body: `{"uuid": "<uuid>", ...fields}`. Updates `units`, `description`, `name`,
`sensor_type`, `model`, `meta_data`, and the calibration via
`"last_calibration": {"coefficients": [a, b], "timestamp": <unix seconds or 0 for now>}`.
Returns `{"sensor": {...}}`.

---

## Datastreams

### `GET /api/datastreams`

`{"datastreams": [{"id": "<ulid>", "name": "...", "description": "...", "min_value": null,
"max_value": null, "owner": null, "sensor": {...}, "paths": ["/new_sensors"]}]}`

Search with `?filter=<Stream|Sensor|Folder>&word=<text>` to match the datastream name, the
sensor uuid, or a path.

### `GET /api/datastreams/<id>`

`{"stream": {...}, "paths": [{"id": "...", "datastream_id": "...", "path": "..."}]}`

### `PUT /api/datastreams/<id>`

Body: the fields to change. Group members can change `name`, `description`, `paths` (a list
of strings starting with `/`), `min_value` and `max_value` on datastreams they can see;
other fields are ignored. Superusers can change any field except `id` and `sensor`.
Returns `{"stream": {...}}`.

---

## Readings: `GET /api/readings/`

Query parameters, all required:

- `datastream`: datastream id
- `start`, `end`: unix seconds (exclusive range)

```json
{"readings": [[1797891300, 0.42], [1797891360, 0.43]], "source": "<datastream id>"}
```

Values are raw (uncalibrated).

---

## Calibrations: `GET /api/calibrations`

`?sensor_id=<uuid>` lists a sensor's calibrations, oldest first, or use
`?calibration_id=<id>`. Returns `{"calibrations": [{"id", "timestamp", "user", "coefficients"}]}`.

---

Other methods on these endpoints (`POST`, `DELETE`) are not supported: superusers get
**405 Method Not Allowed** and everyone else 403. Use the admin (`/admin/`) to delete
sensors, datastreams or readings.
