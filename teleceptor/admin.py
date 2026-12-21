from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.contrib.admin.widgets import FilteredSelectMultiple
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import Group
from .models import SensorReading, MessageQueue, Message, Sensor, DataStream, Path, Calibration

class SensorReadingAdmin(admin.ModelAdmin):
    exclude = ['id']
    list_display = ['id', 'datastream','sensor','timestamp', 'value']
    list_filter = ['sensor']

admin.site.register(SensorReading, SensorReadingAdmin)

class MessageQueueAdmin(admin.ModelAdmin):
    pass

admin.site.register(MessageQueue, MessageQueueAdmin)


class MessageAdmin(admin.ModelAdmin):
    pass

admin.site.register(Message, MessageAdmin)


class SensorActionForm(ActionForm):
    """Adds a group picker to the sensor list's action bar."""
    group = forms.ModelChoiceField(queryset=Group.objects.all(), required=False)


class SensorAdmin(admin.ModelAdmin):
    list_display = ['uuid', 'name', 'units', 'model', 'group_list', 'last_calibration']
    list_filter = ['groups']
    search_fields = ['uuid', 'name', 'description']
    filter_horizontal = ['groups']
    action_form = SensorActionForm
    actions = ['add_to_group', 'remove_from_group']

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('groups')

    @admin.display(description='Groups')
    def group_list(self, obj):
        return ', '.join(g.name for g in obj.groups.all())

    def _chosen_group(self, request):
        group_id = request.POST.get('group')
        if not group_id:
            self.message_user(request, 'Choose a group next to the action first.', messages.ERROR)
            return None
        return Group.objects.get(pk=group_id)

    @admin.action(description='Add selected sensors to group')
    def add_to_group(self, request, queryset):
        group = self._chosen_group(request)
        if group:
            group.sensors.add(*queryset)
            self.message_user(request, f'Added {queryset.count()} sensor(s) to {group.name}.')

    @admin.action(description='Remove selected sensors from group')
    def remove_from_group(self, request, queryset):
        group = self._chosen_group(request)
        if group:
            group.sensors.remove(*queryset)
            self.message_user(request, f'Removed {queryset.count()} sensor(s) from {group.name}.')

admin.site.register(Sensor, SensorAdmin)


class DataStreamAdmin(admin.ModelAdmin):
    list_display = ['id', 'sensor', 'name','min_value', 'max_value']


admin.site.register(DataStream, DataStreamAdmin)


class PathAdmin(admin.ModelAdmin):
    list_display = ['id', 'datastream', 'path' ]

admin.site.register(Path, PathAdmin)


class CalibrationAdmin(admin.ModelAdmin):
    list_display = ['id', 'sensor', 'timestamp', 'coefficients' ]

admin.site.register(Calibration, CalibrationAdmin)


class GroupForm(forms.ModelForm):
    """Group admin form with the group's sensors, so access can be managed from either side."""
    sensors = forms.ModelMultipleChoiceField(
        queryset=Sensor.objects.order_by('uuid'),
        required=False,
        widget=FilteredSelectMultiple('sensors', is_stacked=False),
        help_text='Members of this group can see these sensors, their datastreams and readings.',
    )

    class Meta:
        model = Group
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['sensors'].initial = self.instance.sensors.all()


class GroupAdmin(BaseGroupAdmin):
    form = GroupForm

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.sensors.set(form.cleaned_data['sensors'])


admin.site.unregister(Group)
admin.site.register(Group, GroupAdmin)
