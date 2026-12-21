"""
messages.py

Queued messages (commands) for input sensors. The station API returns a sensor's unread,
unexpired messages to the mote in `newValues`. There is currently no API to create
messages, so sensors have no message queue and this returns None.
"""
from time import time
import logging

from teleceptor.models import Message, MessageQueue


def getMessages(sensor_id, by_timestamp=False, unread_only=False):
    """
    Return the messages for sensor `sensor_id` as dicts, or None if it has no message queue.

    :param by_timestamp: only messages that have not timed out
    :param unread_only: only unread messages, and mark them read
    """
    sensor_queue = MessageQueue.objects.filter(sensor=sensor_id).last()
    if not sensor_queue:
        logging.debug("Sensor %s has no message queue.", sensor_id)
        return None

    messages = Message.objects.filter(message_queue=sensor_queue,
                                      timeout__gte=time() if by_timestamp else 0)
    if unread_only:
        messages = messages.filter(read=False)
    messages = list(messages)
    if unread_only:
        Message.objects.filter(id__in=[m.id for m in messages]).update(read=True)
    return [m.to_dict() for m in messages]
