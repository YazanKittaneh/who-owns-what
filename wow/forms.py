import re
from django import forms
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError


class CommaSeparatedField(forms.CharField):
    def to_python(self, value):
        if value in self.empty_values:
            return self.empty_value
        value = str(value).split(",")
        if self.strip:
            value = [s.strip() for s in value]
        return value

    def prepare_value(self, value):
        if value is None:
            return None
        return ", ".join([str(s) for s in value])


PIN_REGEX = r"^\d{14}$"
BBL_REGEX = r"^\d{10}$"


class DefaultsMixin:
    """Fill omitted optional fields from their declared `initial` value.

    Django uses `initial` only to render a form, so without this an omitted
    `limit` or `radius_m` reaches the SQL as NULL.
    """

    def clean(self):
        data = super().clean()  # type: ignore[misc]
        for name, field in self.fields.items():  # type: ignore[attr-defined]
            if data.get(name) in (None, "") and field.initial is not None:
                if name not in self.errors:  # type: ignore[attr-defined]
                    data[name] = field.initial
        return data


class PinForm(DefaultsMixin, forms.Form):
    pin = forms.CharField(
        validators=[RegexValidator(PIN_REGEX, message="This should be a 14-digit PIN.")]
    )


class PinOrBblForm(forms.Form):
    pin = forms.CharField(
        validators=[
            RegexValidator(PIN_REGEX, message="This should be a 14-digit PIN.")
        ],
        required=False,
    )
    bbl = forms.CharField(
        validators=[
            RegexValidator(BBL_REGEX, message="This should be a 10-digit BBL.")
        ],
        required=False,
    )

    def clean(self):
        data = super().clean()
        if not data.get("pin") and not data.get("bbl"):
            raise ValidationError("Either pin or bbl is required.")
        return data


class PinListForm(forms.Form):
    pins = CommaSeparatedField(
        label="14-digit PIN (comma-separated list)", required=True
    )

    def clean(self):
        data = self.cleaned_data
        if "pins" not in data:
            return data
        for pin in data["pins"]:
            if not re.match(PIN_REGEX, pin):
                raise ValidationError(
                    f"Invalid PIN: '{pin}'. All PINs must be 14-digit numeric values."
                )
        return data


class AddressSearchForm(forms.Form):
    q = forms.CharField(required=True)


class MapViewportForm(DefaultsMixin, forms.Form):
    north = forms.FloatField(required=True)
    south = forms.FloatField(required=True)
    east = forms.FloatField(required=True)
    west = forms.FloatField(required=True)
    limit = forms.IntegerField(required=False, min_value=1, max_value=2000, initial=800)

    def clean(self):
        data = super().clean()
        north = data.get("north")
        south = data.get("south")
        east = data.get("east")
        west = data.get("west")

        if north is not None and south is not None and south >= north:
            raise ValidationError("south must be less than north.")
        if east is not None and west is not None and west >= east:
            raise ValidationError("west must be less than east.")

        return data


class NearbyPropertiesForm(PinForm):
    radius_m = forms.IntegerField(
        required=False, min_value=25, max_value=5000, initial=200
    )
    limit = forms.IntegerField(required=False, min_value=1, max_value=100, initial=25)


class CurrentOwnerForm(forms.Form):
    owner_id = forms.CharField(required=False)
    owner_name = forms.CharField(required=False)

    def clean(self):
        data = super().clean()
        owner_id = data.get("owner_id")
        owner_name = data.get("owner_name")
        if not owner_id and not owner_name:
            raise ValidationError("Either owner_id or owner_name is required.")
        return data


class EntitySearchForm(DefaultsMixin, forms.Form):
    """Form for searching entities by name."""

    q = forms.CharField(required=True, min_length=2, max_length=500)
    entity_type = forms.ChoiceField(
        choices=[
            ("all", "All"),
            ("business", "Business"),
            ("individual", "Individual"),
        ],
        required=False,
        initial="all",
    )
    limit = forms.IntegerField(required=False, min_value=1, max_value=100, initial=20)


OWNER_SEARCH_BUILDING_TYPE_CHOICES = [
    ("single_family", "Single-family"),
    ("two_flat", "Two-flat"),
    ("three_flat", "Three-flat"),
    ("multi_family", "Multi-family (4+)"),
    ("condo", "Condo / co-op"),
    ("commercial", "Commercial / mixed use"),
]


class OwnerSearchByAreaForm(PinForm):
    radius_m = forms.IntegerField(
        required=False, min_value=5, max_value=5000, initial=600
    )
    building_types = CommaSeparatedField(required=False, empty_value=[])
    min_parcels = forms.IntegerField(
        required=False, min_value=1, max_value=500, initial=1
    )
    max_parcels = forms.IntegerField(required=False, min_value=1, max_value=500)
    limit = forms.IntegerField(required=False, min_value=1, max_value=100, initial=100)

    def clean(self):
        data = super().clean()
        building_types = data.get("building_types") or []
        valid_types = {choice[0] for choice in OWNER_SEARCH_BUILDING_TYPE_CHOICES}

        invalid_types = [
            building_type
            for building_type in building_types
            if building_type not in valid_types
        ]
        if invalid_types:
            raise ValidationError(
                f"Invalid building type filter: {', '.join(invalid_types)}."
            )

        min_parcels = data.get("min_parcels")
        max_parcels = data.get("max_parcels")
        if min_parcels and max_parcels and max_parcels < min_parcels:
            raise ValidationError(
                "max_parcels must be greater than or equal to min_parcels."
            )

        data["building_types"] = building_types
        return data


class ContactConfidenceFilterForm(DefaultsMixin, forms.Form):
    """Form for filtering contacts by confidence score."""

    min_confidence = forms.IntegerField(
        required=False, min_value=0, max_value=100, initial=70
    )
    contact_type = forms.ChoiceField(
        choices=[
            ("all", "All"),
            ("phone", "Phone"),
            ("email", "Email"),
            ("mailing_address", "Address"),
        ],
        required=False,
        initial="all",
    )


class EntityContactsForm(forms.Form):
    """Form for the /entity/contacts endpoint."""

    entity_id = forms.IntegerField(required=True, min_value=1)
    min_confidence = forms.IntegerField(
        required=False, min_value=0, max_value=100, initial=70
    )
