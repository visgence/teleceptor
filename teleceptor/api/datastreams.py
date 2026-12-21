"""
datastreams.py

Authors: Victor Szczepanski
         Bretton Murphy
         Jessica Greenling
         Cyrille Gindreau

 Resource endpoint for DataStreams that is used as part of the RESTful api.  Handles
    the creation, updating, and retrieval of Datastreams.

    API:
        Unless otherwise noted api will return data as JSON.

        GET /api/datastreams/
            Obtain a list of available Datastreams.

            Returns:
            {
                'error':   <error str if applicable>
                'datastreams': [List of datastreams]
            }

        GET /api/datastreams/?arg1=value&arg2=value...
            Obtain a list of available Datastreams filtered by url arguments.

            Valid Aruments:
                NOTE: Unless otherwise specified all arguments accept the value null.

                'sensor' (Alphanumeric) - uuid of the Sensor

            Returns:
            {
                'error':   <error str if applicable>
                'datastreams': [List of datastreams]
            }

        GET /api/datastreams/<stream_id>/
            Obtain a single Datastreams for the given stream_id.

            Returns:
            {
                'error':   <error str if applicable>
                'stream':  A single stream
            }

        PUT /api/datastreams/<stream_id>/
            Updates stream with valid id

        TODO:
        POST /api/datastreams/  -  Create a new Datastreams.
"""

# System Imports
import re
from rest_framework.response import Response
from rest_framework.views import APIView
import logging
import json

# Local Imports
from teleceptor.models import DataStream, Path
from teleceptor.access import DATASTREAM_EDITABLE_FIELDS, DataStreamPermission, visible_datastreams
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.conf import settings


class DataStreams(APIView):
    exposed = True
    permission_classes = (DataStreamPermission,)

    if settings.DEBUG:
        logging.basicConfig(format='%(levelname)s:%(asctime)s %(message)s', level=logging.DEBUG)
    else:
        logging.basicConfig(format='%(levelname)s:%(asctime)s %(message)s', level=logging.INFO)

    def get(self, request, *args, **kwargs):
        stream_id=kwargs.get('datastream', None)
        filter=request.GET.get('filter', None)
        word=request.GET.get('word', None)
        """
        Gets a specified datastream or list of datastreams filtered by keyword arguments.

        :param stream_id: The `stream_id` of the datastream to get or None to select datastreams based on filter arguments in `args` and `filter_arguments`.
        :type stream_id: int, optional

        :param args: Unused list of arguments
        :type args: list, optional

        :param filter_arguments: Keyword arguments to filter the datastream query.
        :type filter_arguments: dictionary, optional

        :returns:
            data : dictionary
                Contains an 'error' key if an error occurred with the value being a string containing the error message.
                Contains a 'datastreams' key if multiple datastreams are selected with the value being a list of datastreams.
                Contains a 'stream' key if `stream_id` selects a unique datastream with the value being the selected stream.
                `data` is returned in the `response.text` section of the HTTP response, if this function is called through the cherrypy API.

        .. seealso::
            cleanInputs : Checks that filter_arguments only contains valid parameters for filtering datastreams.


        GET /api/datastreams/
            Obtain a list of available Datastreams.

            :returns:
                'error':   <error str if applicable>
                'datastreams': [List of datastreams]


        GET /api/datastreams/?arg1=value&arg2=value...
            Obtain a list of available Datastreams filtered by url arguments.

            Valid Aruments:
                ..note:: Unless otherwise specified all arguments accept the value null.

                'sensor' (Alphanumeric) - uuid of the Sensor

            :returns:
                'error':   <error str if applicable>
                'datastreams': [List of datastreams]

        GET /api/datastreams/<stream_id>/
            Obtain a single Datastreams for the given stream_id.

            :returns:
                'error':   <error str if applicable>
                'stream':  A single stream
        """
        logging.debug("GET request to datastreams.")
        data = {}
        visible = visible_datastreams(request.user)
        if stream_id is not None:
            logging.debug("Request for datastream with id %s", str(stream_id))
            try:
                stream = visible.get(id=stream_id)
            except Exception as e:
                logging.error("Stream with id %s does not exist.", str(stream_id))
                data['error'] = "Stream with id %s doesn't exist." % stream_id
            else:
                logging.debug("Found stream with id %s: %s", str(stream_id), str(stream.__dict__))
                data['stream'] = stream.to_dict()
                try:
                    path = Path.objects.filter(datastream_id=stream_id)
                except Exception as e:
                    logging.error("There is no path for stream with id %s", str(stream_id))
                else:
                    data['paths'] = []
                    for i in path:
                        data['paths'].append(i.to_dict())
        else:
            logging.debug("Parameters are valid.")
            datastreams = visible
            if filter is not None and word is not None:
                if filter == "Stream":
                    datastreams = visible.filter(name__contains=word)
                elif filter == "Sensor":
                    datastreams = visible.filter(sensor__uuid__contains=word)
                elif filter == "Folder":
                    datastreams = visible.filter(paths__path__contains=word).distinct()
            datastreams = datastreams.all()
            data['datastreams'] = [i.to_dict() for i in datastreams]
    
        return Response(data)
        
    def post(self, stream_id=None):
        # TODO: Implement this for datastream creation
        logging.error("POST request to datastreams. This API end point is not implemented.")
        pass

    def put(self, request, *args, **kwargs):
        stream_id = kwargs.get('datastream', None)
        
        """
        Updates the stream with uuid `stream_id`.

        Using the JSON formatted data in the HTTP request body, updates the datastream information in the database. Valid key/value pairs correspond to the columns in `models.DataStreams`.

        :param stream_id: The UUID of a datastream
        :type stream_id: str

        :returns: Dictionary -- A JSON object with an 'error' key if an error occured or 'datastream' key if update succeeded.
        If 'error', the value is an error string. If 'datastream', the value is a JSON object representing the updated datastream in the database.

        .. seealso:: `models.DataStream`

        """
        logging.debug("PUT request to datastreams. ")
        returnData = {}
        data = request.data
        #     # no json object to decode, just use an empty dictionary
        #     data = {}
        if stream_id is None:
            return Response({'error': 'no id'})

        logging.debug("Request body: %s", data)
        try:
            visible = visible_datastreams(request.user).filter(id=stream_id).exists()
        except ValidationError:
            visible = False
        if not visible:
            return Response({'error': "Stream with id %s doesn't exist." % stream_id})
        if not request.user.is_superuser:
            # The GUI sends the whole stream; keep only what group members may change.
            data = {key: value for key, value in data.items() if key in DATASTREAM_EDITABLE_FIELDS}
        data['id'] = stream_id
        try:
            stream = DataStreams.updateStream(data)
            returnData['stream'] = stream
        except ObjectDoesNotExist:
            logging.error("Stream with id %s doesn't exist.", str(data['id']))
            returnData['error'] = "Stream with id %s doesn't exist." % data['id']

        #     cherrypy.response.status = statusCode

        logging.debug("Finished PUT request to datastream.")
        return Response(returnData)

    def delete(self, stream_id):
        """
        Deletes the DataStream with id `stream_id`.

        This function cannot be undone, but the stream may be created again
        in a separate transaction.

        :param stream_id: The id of a DataStream
        :type stream_id: int

        :returns:
            A JSON object with an 'error' key if an error occured or 'datastream' key if update succeeded.
            If 'error', the value is an error string. If 'datastream', the value is a JSON object representing the deleted DataStream in the database.

        .. seealso::
            `models.DataStream`
        """
        logging.debug("DELETE request to datastreams for stream with id {}".format(stream_id))
        # cherrypy.response.headers['Content-Type'] = 'application/json'
        # data = {}
        # statusCode = "200"
        # with sessionScope() as s:
        #     try:
        #         deletedStream = deleteDatastream(s, stream_id)

        #         if deletedStream is None:
        #             data['error'] = "Datastream with id {} could not be deleted.".format(stream_id)
        #             statusCode = "400"
        #         else:
        #             data['datastream'] = deletedStream
        #     except Exception as e:
        #         logging.exception("Unexpected error while deleting datastream {}".format(stream_id))
        #         data['error'] = "Unexpected error occurred while deleting datastream {}: {}".format(stream_id, e)
        # cherrypy.response.status = statusCode
        # logging.debug("Finished DELETE request to datastreams.")
        # return json.dumps(data, indent=4).encode('utf-8')

    @staticmethod
    def createDatastream(datastream=None):
        """
        Creates a datastream with given options.
        Convience function that adds the given `datastream` to the database in `session`. If `datastream` is None, this function does nothing.
        expects datastream to be a DataStream() from models

        :param session: Existing context into a sqlalchemy database session. Can be created by a call to `sessionScope()`
        :type session: context object from `sessionScope()`
        :param datastream: `DataStream` object to add to the database.
        :type datastream: DataStream, optional

        .. note:
            This function is *not* idempotent. That is, multiple calls to this function with the same input `datastream` will create multiple `DataStream` objects in the database.
        """
        if datastream is not None:
            logging.debug("Creating datastream with options: %s", str(datastream.to_dict()))
            DataStream.objects.create(datastream)
        else:
            logging.error("Provided datastream to createDatastream method is None.")

    @staticmethod
    def updateStream(data):
        """
        Updates stream with id `stream_id` with new key/values in `data`. Note that this function will incur a db lookup.

        :param stream_id: The id of the stream to modify.
        :type stream_id: str
        :param data: The new data to update `stream` with.
        :type data: dictionary

        :returns: Dictionary -- The dictionary view of the updated stream.

        .. seealso:: `models.DataStream`

        .. note:: This function contains a blacklist of keys that may not be updated. If `data` contains these keys, they are ignored.

        """

        # logging.debug("Updating stream with id %s with data %s", str(data['id']), str(data))
        return _updateStream(data)


def deleteDatastream(session, datastream_id):
    """
    Deletes a datastream with the given `datastream_id` and its associated sensor.


    :param session: Existing context into a sqlalchemy database session. Can be created by a call to `sessionScope()`
    :type session: context object from `sessionScope()`
    :param datastream_id: id of the datastream to delete.
    :type datastrea,_id: int

    :returns:
        The dictionary representation of the datastream that was deleted if successful; otherwise None.

    .. seealso::
        `models.DataStream`
        `datastreams.DELETE
    """

    try:
        stream = DataStream.objects.delete(id=datastream_id)
        logging.debug("Deleting datastream...")
        return stream
    except Exception as e:
        logging.error("Requested datastream {} does not exist.".format(datastream_id))

        return None


def _updateStream(data):
    """_updateStream"""
    stream = DataStream.objects.get(id=data['id'])
    logging.debug("Update Stream", stream.to_dict())
    for key, value in data.items():
        if key == "id":
            continue
        if key == "sensor":
            continue
        if key == "paths":
             currentPaths = stream.to_dict()['paths']
             newPaths = data[key]
             toDelete = set(currentPaths) - set(newPaths)
             toAdd = set(newPaths) - set(currentPaths)
             logging.debug(f"Paths toDelete:{toDelete} toAdd{toAdd}")
             for i in toDelete:
                 Path.objects.get(datastream_id=data['id'], path=i).delete()
        #         session.delete(session.query(Path).filter_by(datastream_id=data['id'], path=i)[0])
             for j in toAdd:
                  Path(datastream_id=data['id'], path=j).save()
        #         session.add(Path(datastream_id=data['id'], path=j))
             continue
        logging.debug("changing: {} to {}".format(key, value))
        setattr(stream, key, value)

    stream.save()
    stream.refresh_from_db()
    logging.debug("Finished updating stream.")
    logging.debug("{}".format(stream.to_dict()))
    return stream.to_dict()


def clean_inputs(inputs):
    """
    Checks that the supplied inputs only contains valid parameters for filtering Datastreams.

    :returns:
        Dictionary with valid parameters taken from provided inputs.
    """

    validInputs = {
        'sensor': '^[a-zA-Z0-9_.]+$',
        'filter': '^[a-zA-Z0-9_.-]+$',
        'word': '^[a-zA-Z0-9_.-/]+$'
    }
    valueConversions = {
        'null': None
    }
    safeInputs = {}
    for key, value in inputs.items():
        if key not in validInputs:
            return None
        if value in valueConversions:
            value = valueConversions[value]
        elif re.match(validInputs[key], value) is None:
            return None
        safeInputs[key] = value
    return safeInputs


def get_datastream(datastream_id, session=None):
    """
    Tries to get a datastream from the database with the provided datastream_id.
    Optionally uses a provided session context to interact with the database.

    :param datastream_id: ID of the datastream.
    :param session:

    :returns:
        The dictionary view of the datastream.

    :raises:
        noResultFound: If no datastream matches the datastream_id.
    """
    # if session is None:
    #     with sessionScope() as s:
    #         session = s

    # stream = session.query(DataStream).filter_by(id=datastream_id)
    # return stream.to_dict()


def get_datastream_by_sensorid(sensor_id, session=None):
    """
    Tries to get a datastream from the database with the provided sensor_id.
    Optionally uses a provided session context to interact with the database.

    :param sensor_id: ID of the sensor to retrieve the datastream for.
    :param session:

    :returns:
        The dictionary view of the datastream.

    :raises:
        NoResultFound: If no datastream matches the datastream_id.
    """
    logging.debug(f"Looking up datastream by sensor idL {sensor_id}")
    try:
        stream = DataStream.objects.get(sensor_id=sensor_id)
    except ObjectDoesNotExist:
        stream = None
    return stream


def get_datastream_by_name(datastream_name, session=None):
    """
    Tries to get a datastream from the database with the provided sensor_id.
    Optionally uses a provided session context to interact with the database.

    :param sensor_id: ID of the sensor to retrieve the datastream for.
    :param session:

    :returns:
        The dictionary view of the datastream.

    :raises:
        NoResultFound: If no datastream matches the datastream_id.
    """
    # if session is None:
    #     with sessionScope() as s:
    #         session = s
    # stream = session.query(DataStream).filter_by(name=datastream_name)
    # return stream.to_dict()


def filter_datastreams(session=None, **filter_args):
    """
    Tries to get all datastreams from the database.
    Optionally uses a provided session context to interact with the database.

    :param session:

    "returns:
        A list of dictionary views of the datastreams currently in the database.
    """
    # inputs = clean_inputs(filter_args)
    # if session is None:
    #     with sessionScope() as s:
    #         session = s
    # streams = session.query(DataStream).filter_by(inputs).all()
    # return [stream.to_dict() for stream in streams]
