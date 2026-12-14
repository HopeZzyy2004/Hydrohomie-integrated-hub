from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import AlertThreshold, Announcement, EvacuationCenter, Resident, SensorNode
from .places import PHONE_RE, PathError, parse_path, path_to_text
from .roles import ADMIN, ROLE_CHOICES, VIEWER, set_role

class BootstrapFormMixin:
    """Add Bootstrap CSS classes to every form field."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            else:
                widget.attrs["class"] = "form-control"


class ThresholdForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = AlertThreshold
        fields = ["node", "alert_distance_cm", "cooldown_minutes", "is_active"]


class AnnouncementForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "body", "is_active", "publish_to_public"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}


class ResidentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Resident
        fields = ["full_name", "phone_number", "address", "node", "receives_sms"]

def _check_latitude(value):
    if value is not None and not -90 <= value <= 90:
        raise forms.ValidationError("Latitude must be between -90 and 90.")
    return value


def _check_longitude(value):
    if value is not None and not -180 <= value <= 180:
        raise forms.ValidationError("Longitude must be between -180 and 180.")
    return value


class NodePublicForm(BootstrapFormMixin, forms.ModelForm):
    road_path_text = forms.CharField(
        required=False, label="Road path (optional)",
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="One point per line as latitude, longitude, for example 8.4801, 124.6503. "
                  "Two to 30 points. Drawn in red on the public map while this zone is in danger.")

    class Meta:
        model = SensorNode
        fields = ["is_public", "public_name", "sensor_height_cm", "latitude", "longitude"]
        help_texts = {
            "latitude": "Position of the sensor, for example 8.4801. Put it on the road or river bank, not at a house.",
            "longitude": "For example 124.6503. Copy both numbers from Google Maps by right-clicking the spot.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.fields["road_path_text"].initial = path_to_text(self.instance.road_path)

    def clean_latitude(self):
        return _check_latitude(self.cleaned_data.get("latitude"))

    def clean_longitude(self):
        return _check_longitude(self.cleaned_data.get("longitude"))

    def clean(self):
        data = super().clean()
        lat, lng = data.get("latitude"), data.get("longitude")
        if (lat is None) != (lng is None) and not self.errors:
            raise forms.ValidationError("Enter both latitude and longitude, or leave both empty.")
        try:
            points = parse_path(data.get("road_path_text"))
        except PathError as error:
            self.add_error("road_path_text", str(error))
            points = []
        if points and lat is None:
            self.add_error("road_path_text", "Set the position of the sensor before adding a road path.")
            points = []
        data["path_points"] = points
        return data

    def save(self, commit=True):
        self.instance.road_path = self.cleaned_data.get("path_points", [])
        return super().save(commit)


class EvacuationCenterForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = EvacuationCenter
        fields = ["name", "address", "latitude", "longitude", "capacity", "occupied",
                  "is_open", "phone", "is_public"]
        labels = {"occupied": "People inside now", "is_open": "Open", "is_public": "Show publicly"}
        help_texts = {
            "latitude": "For example 8.4801. Copy it from Google Maps by right-clicking the building.",
            "longitude": "For example 124.6503.",
            "phone": "Digits, spaces and + ( ) - only.",
            "is_public": "Send this center to the public website and the phone app.",
        }

    def clean_latitude(self):
        return _check_latitude(self.cleaned_data.get("latitude"))

    def clean_longitude(self):
        return _check_longitude(self.cleaned_data.get("longitude"))

    def clean_capacity(self):
        value = self.cleaned_data.get("capacity")
        if value is not None and not 1 <= value <= 100000:
            raise forms.ValidationError("Capacity must be between 1 and 100000.")
        return value

    def clean_phone(self):
        value = (self.cleaned_data.get("phone") or "").strip()
        if not PHONE_RE.match(value):
            raise forms.ValidationError("Use digits, spaces and + ( ) - only, up to 30 characters.")
        return value

    def clean(self):
        data = super().clean()
        capacity, occupied = data.get("capacity"), data.get("occupied")
        if capacity is not None and occupied is not None and occupied > capacity:
            self.add_error("occupied", "People inside cannot be more than the capacity.")
        return data

class NodeForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = SensorNode
        fields = ["node_id", "name", "location", "is_active"]


class AdminSetupForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ("username",)
        
class UserCreateForm(BootstrapFormMixin, UserCreationForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES, initial=VIEWER)

    class Meta(UserCreationForm.Meta):
        fields = ("username",)

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            set_role(user, self.cleaned_data["role"])
        return user


class UserEditForm(BootstrapFormMixin, forms.Form):
    role = forms.ChoiceField(choices=ROLE_CHOICES)
    is_active = forms.BooleanField(required=False, label="Account active")
