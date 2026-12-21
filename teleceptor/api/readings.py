"""
    readings.py

    Authors: Bretton Murphy
             Evan Salazar
             Victor Szczepanski
             Jessica Greenling
             Cyrille Gindreau

    Resource endpoint for SensorReadings that is used as part of the RESTful api.  Handles
    the creation and retrieval of SensorReadings.

    API:
        Unless otherwise noted api will return data as JSON.

        TODO:
        POST /api/readings/  -  Create a new SensorReading.

"""

from rest_framework.response import Response
from rest_framework.views import APIView
import logging

from teleceptor.models import DataStream, SensorReading
from django.core.exceptions import ValidationError
from teleceptor.access import ReadOnlyUnlessSuperuser, visible_datastreams
from django.conf import settings

class SensorReadings(APIView):
    exposed = True
    permission_classes = (ReadOnlyUnlessSuperuser,)
    if settings.DEBUG:
        logging.basicConfig(format='%(levelname)s:%(asctime)s %(message)s', level=logging.DEBUG)
    else:
        logging.basicConfig(format='%(levelname)s:%(asctime)s %(message)s', level=logging.INFO)

    def get(self, request, *args, **kwargs):
        """
        GET /api/readings/
            Obtain a list of available SensorReadings.

            Returns:
                {
                    'error':   <error str if applicable>
                    'readings': [List of readings]
                }

        GET /api/readings/?arg1=value&arg2=value...
            Obtain a list of available SensorReadings filtered by url arguments.

            Args:
                .. note:: Unless otherwise specified all filter arguments accept the value null.

                Filter Arguments:
                'stream' (Numeric) - id of DataStream
                'source' (String) - one of SQL or ElasticSearch. Selects data source to pull from (overrides any server-side source selection)

                Operator Arguments:
                'condense' (String)  - If value is 'true' then the readings returned will
                                        only consist of their values and timestamps.

                                        Format: [ [timestamp1, value1], [timestamp2, value2], ...]


            Returns:
                {
                    'error':   <error str if applicable>
                    'readings': [List of readings]
                }
        """
        logging.debug("GET request to readings.")
        data = {}
        datastream=request.GET.get('datastream', None)
        start=request.GET.get('start', None)
        end=request.GET.get('end', None)
        logging.debug("Got clean input arguments %s", str(datastream))
        try:
            try:
                visible = visible_datastreams(request.user).filter(id=datastream).exists()
            except ValidationError:
                visible = False
            if not visible:
                raise ValueError("Datastream %s doesn't exist." % datastream)
            data['readings'] = self.filterReadings(datastream, start, end)
            data['source'] = datastream
        except ValueError as e:
            data['error'] = str(e)

        logging.debug("Finished GET request to readings.")
        return Response(data)


    def filterReadings(self, datastream, start, end):
        """
        A filter that will give all data received from a sensor in the last hour for high resolution data.

        :param session: Refers to the session of the user.
        :type session: Session
        :param params: Contains the start time, end time, and datastream.
        :type params: dictionary
        """
        logging.debug("Filtering readings with parameters: %s", str(datastream))

        readings = SensorReading.objects.filter(datastream=str(datastream), timestamp__gt=start, timestamp__lt=end).order_by('timestamp')

        readings = [(reading.timestamp, reading.value) for reading in readings]

        return readings


def insertReadings(readings, s):
    """
    Tries to insert the readings provided into database, and optionally into the SQL database if SQLDATA is set.

    :param readings: List of reading tuples of the form (datastreamid, value, timestamp)

    :returns: Dictionary -- A dict with keywords "insertions_attempted", "successfull_insertions", and "failed_insertions"

    .. todo::
        handle errors better
        Get the datastream, if possible
    """
    data = {
        "insertions_attempted": 0,
        "successfull_insertions": 0,
        "failed_insertions": 0
    }
    DS = 0
    VAL = 1
    TIME = 2
    for reading in readings:
        # logging.debug("Looking at reading %s", str(reading))
        data['insertions_attempted'] += 1
        try:
            streamId = reading[DS]
            rawVal = reading[VAL]
            timestamp = reading[TIME]
        except Exception as e:
            logging.error("Error separating %s into streamId, rawVal, and timestamp.", str(reading))
            logging.debug(e)
            continue
        # If no sensor value then skip this reading
        if rawVal is None or rawVal == "":
            logging.error("Provided rawVal is invalid: %s", str(rawVal))
            continue
        # TODO: handle errors better
        # Get the datastream, if possible

        # logging.debug("Looking up datastream with id %s", str(streamId))
        ds = DataStream.objects.get(id=streamId)
        if not ds:
            logging.error("No datastream with id %s exists.", str(streamId))
            continue
        try:
            # logging.debug("Inserting into database with streamId %s, rawVal %s, and timestamp %s", str(streamId), str(rawVal), str(timestamp))

            # logging.debug("Creating new sensor reading in SQL database...")
            SensorReading.objects.create(datastream=ds, value=rawVal, timestamp=timestamp, sensor=s)
            # logging.debug("Added new_reading.")

            data['successfull_insertions'] += 1
        except IOError:
            logging.error("Failed to insert reading into database %s", str(streamId))
            continue

    data['failed_insertions'] = data['insertions_attempted'] - data['successfull_insertions']
    return data

