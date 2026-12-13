from django import forms
from django.contrib.auth.forms import UserCreationForm
from .crypto import phone_index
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
        fields = ["title", "body", "level", "is_active", "publish_to_app", "send_sms", "publish_to_public"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["level"].required = False
        self.fields["level"].label = "Alert level in the app"
        self.fields["send_sms"].label = "Also send as SMS to residents"
        if self.instance.pk and self.instance.sms_sent_at:
            self.fields["send_sms"].disabled = True
            self.fields["send_sms"].help_text = "SMS already sent. To text again, create a new announcement."

    def clean_level(self):
        return self.cleaned_data.get("level") or Announcement.Level.INFO

    def clean(self):
        data = super().clean()
        if data.get("send_sms") and not self.fields["send_sms"].disabled:
            from .sms import SMS_MAX_CHARS, build_announcement_message
            length = len(build_announcement_message(Announcement(title=data.get("title", ""), body=data.get("body", ""))))
            if length > SMS_MAX_CHARS:
                self.add_error("send_sms", f"Too long for SMS: {length} characters, the limit is {SMS_MAX_CHARS} "
                                           "(title and message together). Shorten it or untick SMS.")
        return data


class ResidentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Resident
        fields = ["full_name", "phone_number", "address", "node", "receives_sms"]

    def clean_phone_number(self):
        phone = self.cleaned_data["phone_number"]
        clash = Resident.objects.filter(phone_hash=phone_index(phone))
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("A resident with this phone number already exists.")
        return phone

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


class AppPasswordForm(BootstrapFormMixin, forms.Form):
    password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput(render_value=False),
                               label="New password (at least 8 characters)")

    def clean_password(self):
        from .appapi import password_problem
        problem = password_problem(self.cleaned_data["password"])
        if problem:
            raise forms.ValidationError(problem)
        return self.cleaned_data["password"]
