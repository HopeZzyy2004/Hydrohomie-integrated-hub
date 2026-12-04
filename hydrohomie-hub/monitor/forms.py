from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import AlertThreshold, Announcement, EvacuationCenter, Resident, SensorNode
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
        fields = ["title", "body", "level", "is_active", "publish_to_app", "publish_to_public"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["level"].required = False
        self.fields["level"].label = "Alert level in the app"

    def clean_level(self):
        return self.cleaned_data.get("level") or Announcement.Level.INFO


class ResidentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Resident
        fields = ["full_name", "phone_number", "address", "node", "receives_sms"]

class NodePublicForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = SensorNode
        fields = ["is_public", "public_name", "sensor_height_cm"]

class NodeForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = SensorNode
        fields = ["node_id", "name", "location", "is_active",
                  "latitude", "longitude", "road_path"]
        widgets = {"road_path": forms.Textarea(attrs={"rows": 4, "placeholder": "8.4985, 124.6362\n8.4985, 124.6398"})}

    def clean_road_path(self):
        lines = [ln.strip() for ln in self.cleaned_data.get("road_path", "").splitlines() if ln.strip()]
        points = []
        for ln in lines:
            parts = [x.strip() for x in ln.split(",")]
            try:
                lat, lng = float(parts[0]), float(parts[1])
                ok = len(parts) == 2 and -90 <= lat <= 90 and -180 <= lng <= 180
            except (ValueError, IndexError):
                ok = False
            if not ok:
                raise forms.ValidationError(f"Line '{ln}' is not 'latitude, longitude'.")
            points.append(f"{lat}, {lng}")
        if points and len(points) < 2:
            raise forms.ValidationError("Give at least 2 points to draw a road.")
        return "\n".join(points)

    def clean(self):
        data = super().clean()
        if (data.get("latitude") is None) != (data.get("longitude") is None):
            raise forms.ValidationError("Fill in both latitude and longitude, or leave both empty.")
        return data


class EvacuationCenterForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = EvacuationCenter
        fields = ["name", "address", "latitude", "longitude", "capacity", "occupied", "is_open", "contact_phone"]

    def clean(self):
        data = super().clean()
        if data.get("capacity") is not None and data.get("occupied") is not None \
                and data["occupied"] > data["capacity"]:
            self.add_error("occupied", "Occupied cannot be more than the capacity.")
        return data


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