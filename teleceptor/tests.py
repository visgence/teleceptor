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
