"""
Tests for Teleceptor.

Run with: python manage.py test teleceptor
(needs the Postgres from the README running; Django creates a separate test database)
"""
import json
import time

from django.test import TestCase

from teleceptor.models import DataStream, Sensor, SensorReading


def firmware_payload(uuid='current_monitor_aabbccddeeff', ts=None, values=(0.5, 0.25)):
    """The exact shape the ESP32 current monitor firmware posts."""
    ts = ts or int(time.time()) // 60 * 60
    names = ['_adc0', '_adc1']
    return [{
        'info': {
            'uuid': uuid,
            'model': 'esp32c5-current-monitor',
            'description': 'ESP32-C5 dual-channel CT current monitor',
            'out': [{
                'name': name,
                'model': 'CT 30A:1V',
                'description': f'{name} CT RMS volts at ADC',
                'sensor_type': '',
                'units': 'A',
                'scale': [30.0, 0.0],
                'timestamp': ts,
            } for name in names],
            'in': [],
        },
        'readings': [[name, value, ts] for name, value in zip(names, values)],
    }]


class StationApiTest(TestCase):
    """The mote-facing API. Its URLs, payload and response must not change."""

    def post(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type='application/json')

    def assert_accepted(self, response):
        # Motes require a 2xx with a JSON object body and no "error" key.
        self.assertEqual(response.status_code, 200)
        body = json.loads(response.content)
        self.assertIsInstance(body, dict)
        self.assertNotIn('error', body)

    def test_post_without_trailing_slash(self):
        self.assert_accepted(self.post('/api/station', firmware_payload()))

    def test_post_with_trailing_slash(self):
        self.assert_accepted(self.post('/api/station/', firmware_payload()))

    def test_no_login_needed(self):
        self.client.logout()
        self.assert_accepted(self.post('/api/station', firmware_payload()))

    def test_creates_sensors_and_datastreams(self):
        self.post('/api/station', firmware_payload())
        uuids = set(Sensor.objects.values_list('uuid', flat=True))
        self.assertEqual(uuids, {'current_monitor_aabbccddeeff_adc0', 'current_monitor_aabbccddeeff_adc1'})
        self.assertEqual(DataStream.objects.count(), 2)

    def test_readings_attach_to_their_own_sensor(self):
        self.post('/api/station', firmware_payload(values=(0.5, 0.25)))
        for suffix, value in (('_adc0', 0.5), ('_adc1', 0.25)):
            reading = SensorReading.objects.get(sensor__uuid='current_monitor_aabbccddeeff' + suffix)
            self.assertEqual(reading.value, value)
            self.assertEqual(reading.datastream.sensor_id, reading.sensor_id)

    def test_repeat_posts_reuse_sensors(self):
        ts = int(time.time()) // 60 * 60
        self.post('/api/station', firmware_payload(ts=ts))
        self.assert_accepted(self.post('/api/station', firmware_payload(ts=ts + 60)))
        self.assertEqual(Sensor.objects.count(), 2)
        self.assertEqual(DataStream.objects.count(), 2)
        self.assertEqual(SensorReading.objects.count(), 4)


class AccessTest(TestCase):
    """Group-based visibility: sensor -> its datastream -> that datastream's readings."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        User = get_user_model()
        from rest_framework.authtoken.models import Token

        cls.ts = int(time.time()) // 60 * 60
        for uuid in ('current_monitor_aaaaaaaaaaaa', 'current_monitor_bbbbbbbbbbbb'):
            payload = json.dumps(firmware_payload(uuid=uuid, ts=cls.ts))
            from django.test import Client
            Client().post('/api/station', data=payload, content_type='application/json')

        cls.mine = Sensor.objects.get(uuid='current_monitor_aaaaaaaaaaaa_adc0')
        cls.other = Sensor.objects.get(uuid='current_monitor_bbbbbbbbbbbb_adc0')
        cls.my_stream = cls.mine.datastream
        cls.other_stream = cls.other.datastream

        group = Group.objects.create(name='customer-a')
        cls.mine.groups.add(group)

        cls.admin = User.objects.create_superuser('admin', 'admin@example.com', 'pw')
        cls.member = User.objects.create_user('member', password='pw')
        cls.member.groups.add(group)
        cls.outsider = User.objects.create_user('outsider', password='pw')
        cls.token = Token.objects.create(user=cls.member).key

    def get(self, url, user=None, **extra):
        if user:
            self.client.force_login(user)
        return self.client.get(url, **extra)

    def sensor_uuids(self, user):
        return {s['uuid'] for s in self.get('/api/sensors', user).json()['sensors']}

    def stream_ids(self, user, query=''):
        return {d['id'] for d in self.get('/api/datastreams' + query, user).json()['datastreams']}

    def readings(self, user, stream):
        url = f'/api/readings/?datastream={stream.id}&start=0&end={self.ts + 1}'
        return self.get(url, user).json()

    # --- anonymous ---

    def test_anonymous_gets_403(self):
        for url in ('/api/sensors', '/api/datastreams', '/api/readings/', '/api/calibrations',
                    f'/api/sensors/{self.mine.uuid}', f'/api/datastreams/{self.my_stream.id}'):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_index_page_redirects_to_login(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response['Location'])

    # --- superuser ---

    def test_superuser_sees_everything(self):
        self.assertEqual(self.sensor_uuids(self.admin), set(Sensor.objects.values_list('uuid', flat=True)))
        self.assertEqual(len(self.stream_ids(self.admin)), DataStream.objects.count())
        self.assertEqual(len(self.readings(self.admin, self.other_stream)['readings']), 1)

    # --- group member ---

    def test_member_sees_only_group_sensors(self):
        self.assertEqual(self.sensor_uuids(self.member), {self.mine.uuid})
        self.assertEqual(self.get(f'/api/sensors/{self.mine.uuid}', self.member).json()['sensor']['uuid'], self.mine.uuid)
        self.assertIn('error', self.get(f'/api/sensors/{self.other.uuid}', self.member).json())

    def test_member_sees_only_group_datastreams(self):
        self.assertEqual(self.stream_ids(self.member), {str(self.my_stream.id)})
        self.assertIn('stream', self.get(f'/api/datastreams/{self.my_stream.id}', self.member).json())
        self.assertIn('error', self.get(f'/api/datastreams/{self.other_stream.id}', self.member).json())

    def test_member_search_is_filtered(self):
        for filter_name in ('Sensor', 'Stream', 'Folder'):
            word = 'new_sensors' if filter_name == 'Folder' else 'current_monitor'
            ids = self.stream_ids(self.member, f'?filter={filter_name}&word={word}')
            self.assertEqual(ids, {str(self.my_stream.id)}, filter_name)

    def test_member_readings(self):
        self.assertEqual(len(self.readings(self.member, self.my_stream)['readings']), 1)
        self.assertIn('error', self.readings(self.member, self.other_stream))
        self.assertNotIn('readings', self.readings(self.member, self.other_stream))

    def test_member_calibrations(self):
        mine = self.get(f'/api/calibrations?sensor_id={self.mine.uuid}', self.member).json()
        other = self.get(f'/api/calibrations?sensor_id={self.other.uuid}', self.member).json()
        self.assertEqual(len(mine['calibrations']), 1)
        self.assertEqual(other['calibrations'], [])

    def test_member_keeps_history_after_sensor_swap(self):
        """Access follows the datastream's current sensor, including old readings."""
        from django.contrib.auth.models import Group
        new_sensor = Sensor.objects.create(uuid='replacement_adc0', name='replacement_adc0')
        new_sensor.groups.add(Group.objects.get(name='customer-a'))
        old_sensor_id = self.my_stream.sensor_id
        self.my_stream.sensor = new_sensor
        self.my_stream.save()
        result = self.readings(self.member, self.my_stream)
        self.assertEqual(len(result['readings']), 1)
        self.assertTrue(SensorReading.objects.filter(datastream=self.my_stream, sensor_id=old_sensor_id).exists())

    # --- outsider ---

    def test_user_without_groups_sees_nothing(self):
        self.assertEqual(self.sensor_uuids(self.outsider), set())
        self.assertEqual(self.stream_ids(self.outsider), set())
        self.assertIn('error', self.readings(self.outsider, self.my_stream))

    # --- editing ---

    def put(self, url, user, body):
        self.client.force_login(user)
        return self.client.put(url, data=json.dumps(body), content_type='application/json')

    def test_member_can_edit_allowed_datastream_fields(self):
        response = self.put(f'/api/datastreams/{self.my_stream.id}', self.member, {
            'name': 'Shop compressor', 'description': 'desc', 'min_value': 0, 'max_value': 30,
            'paths': ['/customer-a'], 'sensor': {'uuid': 'ignored'}, 'owner': None,
        })
        self.assertEqual(response.status_code, 200)
        self.my_stream.refresh_from_db()
        self.assertEqual(self.my_stream.name, 'Shop compressor')
        self.assertEqual(self.my_stream.max_value, 30)
        self.assertEqual([p.path for p in self.my_stream.paths.all()], ['/customer-a'])
        self.assertEqual(self.my_stream.sensor_id, self.mine.uuid)

    def test_member_cannot_edit_other_datastreams(self):
        response = self.put(f'/api/datastreams/{self.other_stream.id}', self.member, {'name': 'hijacked'})
        self.assertIn('error', response.json())
        self.other_stream.refresh_from_db()
        self.assertNotEqual(self.other_stream.name, 'hijacked')

    def test_member_cannot_edit_sensors(self):
        response = self.put('/api/sensors', self.member, {'uuid': self.mine.uuid, 'units': 'V'})
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_edit_sensors(self):
        response = self.put('/api/sensors', self.admin, {'uuid': self.mine.uuid, 'units': 'V'})
        self.assertEqual(response.status_code, 200)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.units, 'V')

    def test_gui_put_needs_csrf_token(self):
        """Session writes need Django's CSRF token; the GUI sends it via X-CSRFToken."""
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.member)
        url = f'/api/datastreams/{self.my_stream.id}'
        self.assertEqual(client.put(url, data='{"name": "x"}', content_type='application/json').status_code, 403)
        client.get('/')  # sets the csrftoken cookie, as the GUI page load does
        token = client.cookies['csrftoken'].value
        response = client.put(url, data='{"name": "x"}', content_type='application/json',
                              HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)

    def test_station_ignores_csrf_and_session(self):
        """A logged-in browser session must not make station posts need CSRF."""
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.member)
        response = client.post('/api/station', data=json.dumps(firmware_payload()), content_type='application/json')
        self.assertEqual(response.status_code, 200)

    # --- API key ---

    def test_token_sees_same_as_its_user(self):
        auth = {'HTTP_AUTHORIZATION': f'Token {self.token}'}
        response = self.client.get('/api/sensors', **auth)
        self.assertEqual({s['uuid'] for s in response.json()['sensors']}, {self.mine.uuid})

    def test_bad_token_rejected(self):
        response = self.client.get('/api/sensors', HTTP_AUTHORIZATION='Token nope')
        # 403 rather than 401: session auth is listed first and sends no WWW-Authenticate.
        self.assertEqual(response.status_code, 403)
        self.assertNotIn('sensors', response.json())

    # --- removed endpoints ---

    def test_post_and_delete_not_supported(self):
        for user, expected in ((self.admin, 405), (self.member, 403)):
            self.client.force_login(user)
            for url in ('/api/sensors', '/api/datastreams', '/api/readings/'):
                self.assertEqual(self.client.post(url, data='{}', content_type='application/json').status_code, expected, url)
            for url in (f'/api/sensors/{self.mine.uuid}', f'/api/datastreams/{self.my_stream.id}'):
                self.assertEqual(self.client.delete(url).status_code, expected, url)
