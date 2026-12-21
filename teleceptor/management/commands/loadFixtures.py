"""
loadFixtures.py

Adds a test mote with two sensors (and their datastreams), then fills them
with readings in the form of a sine curve.

Usage:
    python manage.py loadFixtures [--range 2hour|day|week|month]

Readings go straight through the same code path as POST /api/station/, so the
web server does not need to be running.
"""

import math
import logging
from time import time

from django.core.management.base import BaseCommand

from teleceptor.api.station import update_motes


TIME_RANGES = {
    '2hour': 7200,
    'day': 86400,
    'week': 604800,
    'month': 2592000,
}

# Seconds between generated readings.
INTERVAL = 10


class Command(BaseCommand):
    help = "Load a test mote with two sensors and sine-curve readings."

    def add_arguments(self, parser):
        parser.add_argument(
            '--range',
            choices=TIME_RANGES.keys(),
            default='2hour',
            help="How far back to generate readings (default: 2hour).",
        )

    def handle(self, *args, **options):
        now = time()
        mote = {
            "info": {
                "uuid": "mote123",
                "name": "myfirstmote",
                "description": "My first mote",
                "out": [],
                "in": [{
                    "name": "1N1",
                    "sensor_type": "float",
                    "timestamp": now,
                    "meta_data": {
                        'meta title': 'meta description'
                    }
                }, {
                    "name": "1N2",
                    "sensor_type": "float",
                    "timestamp": now,
                    "meta_data": {
                        'meta title': 'meta description'
                    }
                }]
            },
            "readings": []
        }

        start = now - TIME_RANGES[options['range']]
        t = now
        counter = 0
        while t >= start:
            mote["readings"].append(["1N1", 400 * math.sin(0.1 * counter), t])
            mote["readings"].append(["1N2", 600 * math.sin(0.1 * counter), t])
            t -= INTERVAL
            counter += 1

        logging.debug("Loading %d readings", len(mote["readings"]))
        update_motes([mote])
        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(mote['readings'])} readings for mote {mote['info']['uuid']} "
            f"({options['range']})"
        ))
