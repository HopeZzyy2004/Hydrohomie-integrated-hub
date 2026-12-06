from urllib.parse import urlparse

from django import forms
from django.core.validators import RegexValidator


class ControlSettingsForm(forms.Form):
    sms_enabled = forms.BooleanField(required=False, label="Send SMS alerts")
    sms_provider = forms.ChoiceField(
        required=False, label="SMS service",
        choices=[("twilio", "Twilio"), ("semaphore", "Semaphore (Philippines)")])
    semaphore_api_key = forms.CharField(
        required=False, max_length=128, label="Semaphore API key",
        widget=forms.PasswordInput(render_value=False))
    semaphore_sender_name = forms.CharField(
        required=False, max_length=11, label="Semaphore sender name (optional)",
        validators=[RegexValidator(r"^[A-Za-z0-9 ]{0,11}$", "Up to 11 letters and digits.")])
    twilio_account_sid = forms.CharField(required=False, max_length=64, label="Twilio account SID")
    twilio_auth_token = forms.CharField(
        required=False, max_length=128, label="Twilio auth token",
        widget=forms.PasswordInput(render_value=False))
    twilio_from = forms.CharField(
        required=False, max_length=16, label="Twilio sender number",
        validators=[RegexValidator(r"^\+[1-9]\d{7,14}$", "Use international format, for example +15551234567.")])
    public_publish_enabled = forms.BooleanField(required=False, label="Publish to the public site")
    public_site_url = forms.CharField(required=False, max_length=200, label="Public site address")
    public_site_token = forms.CharField(
        required=False, max_length=200, label="Public site token",
        widget=forms.PasswordInput(render_value=False))
    public_publish_interval = forms.IntegerField(min_value=10, max_value=3600, label="Publish every (seconds)")
    serial_port = forms.CharField(
        required=False, max_length=8, label="Serial port (blank = automatic)",
        validators=[RegexValidator(r"^COM\d{1,3}$", "Use a port name like COM5.")])

    def __init__(self, *args, secret_status=None, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            kind = ("form-check-input" if isinstance(field.widget, forms.CheckboxInput)
                    else "form-select" if isinstance(field.widget, forms.Select) else "form-control")
            field.widget.attrs["class"] = kind
        for name, is_set in (secret_status or {}).items():
            self.fields[name].help_text = (
                "Currently set. Leave empty to keep it." if is_set else "Not set.")

    def clean_public_site_url(self):
        url = self.cleaned_data["public_site_url"].strip()
        if not url:
            return ""
        parsed = urlparse(url)
        local = parsed.hostname in ("localhost", "127.0.0.1")
        if not parsed.hostname or not (parsed.scheme == "https" or (parsed.scheme == "http" and local)):
            raise forms.ValidationError("The address must start with https://.")
        return url

    def clean(self):
        cleaned = super().clean()
        for value in cleaned.values():
            if isinstance(value, str) and any(c in value for c in "\r\n\0"):
                raise forms.ValidationError("Line breaks are not allowed in settings.")
        return cleaned