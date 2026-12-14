"""Model fields that encrypt their value in the database (see crypto.py)."""
from django import forms
from django.core import validators
from django.db import models
from django.db.utils import NotSupportedError

from .crypto import decrypt, encrypt


class EncryptedTextField(models.TextField):
    """Stored encrypted, read as plain text. Cannot be searched or sorted in the database."""

    def _load(self, text):
        return text

    def _dump(self, value):
        return str(value)

    def from_db_value(self, value, expression, connection):
        return None if value is None else self._load(decrypt(value))

    def to_python(self, value):
        return value if value is None else self._load(value) if isinstance(value, str) else value

    def get_prep_value(self, value):
        if value is None:
            return None
        return encrypt(self._dump(value))

    def get_lookup(self, lookup_name):
        if lookup_name != "isnull":
            raise NotSupportedError(
                f"'{self.name}' is encrypted, so the database cannot search or compare it. "
                "Use the *_hash field, or filter in Python.")
        return super().get_lookup(lookup_name)


class EncryptedCharField(EncryptedTextField):
    def __init__(self, *args, max_length=None, **kwargs):
        super().__init__(*args, max_length=max_length, **kwargs)
        if max_length:
            self.validators.append(validators.MaxLengthValidator(max_length))

    def formfield(self, **kwargs):
        return models.Field.formfield(self, form_class=forms.CharField, max_length=self.max_length, **kwargs)


class EncryptedFloatField(EncryptedTextField):
    def _load(self, text):
        if text in (None, ""):
            return None
        try:
            return float(text)
        except (TypeError, ValueError):
            return None

    def _dump(self, value):
        return repr(float(value))

    def to_python(self, value):
        if value is None or value == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise forms.ValidationError("Enter a number.")

    def formfield(self, **kwargs):
        return models.Field.formfield(self, form_class=forms.FloatField, **kwargs)
