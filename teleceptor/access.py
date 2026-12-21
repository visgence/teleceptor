"""
Who can see and change what.

Access is granted per sensor: a user sees a sensor if they are in one of its groups
(``Sensor.groups``). Access then follows to the sensor's datastream and to every
reading on that datastream, including historic readings from a sensor that was
swapped out. Superusers see and change everything.

The station API (``teleceptor.api.station``) is deliberately outside this: motes
post without logging in.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from teleceptor.models import DataStream, Sensor

# Datastream fields a non-superuser may change on a datastream they can see.
DATASTREAM_EDITABLE_FIELDS = ('name', 'description', 'paths', 'min_value', 'max_value')


def visible_sensors(user):
    """Sensors `user` may see."""
    if user.is_superuser:
        return Sensor.objects.all()
    return Sensor.objects.filter(groups__in=user.groups.all()).distinct()


def visible_datastreams(user):
    """Datastreams whose current sensor `user` may see."""
    if user.is_superuser:
        return DataStream.objects.all()
    return DataStream.objects.filter(sensor__in=visible_sensors(user))


class ReadOnlyUnlessSuperuser(BasePermission):
    """Any logged-in user may read; only superusers may write."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or user.is_superuser


class DataStreamPermission(BasePermission):
    """
    Logged-in users may read and update (PUT) datastreams; the view limits which
    datastreams and fields. Other writes are superuser-only.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or request.method == 'PUT' or user.is_superuser
