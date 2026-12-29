from django import forms
from django.core.exceptions import ValidationError

from academics.models import Subject
from attendance.models import AttendanceRecord, SystemSetting


class AttendanceSessionCreateForm(forms.Form):
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    title = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Optional topic, e.g., Lecture 12 - Joins"}
        ),
    )
    start_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
    )
    expiry_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
    )
    rotation_interval_seconds = forms.IntegerField(
        min_value=0,
        max_value=3600,
        help_text="Seconds between automatic QR rotations (0 disables auto-rotation).",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 3600}),
    )

    def __init__(self, *args, assigned_subjects_qs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = assigned_subjects_qs

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_time")
        expiry = cleaned.get("expiry_time")
        if start and expiry and expiry <= start:
            self.add_error("expiry_time", "Expiry time must be after the start time.")
        return cleaned


class AttendanceCorrectionForm(forms.Form):
    student_id = forms.IntegerField(widget=forms.HiddenInput())
    status = forms.ChoiceField(
        choices=AttendanceRecord.Status.choices,
        widget=forms.Select(attrs={"class": "form-select form-select-sm"}),
    )
    reason = forms.CharField(
        max_length=500,
        required=True,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-sm",
                "placeholder": "Mandatory reason for correction...",
                "required": "required",
            }
        ),
    )

    def clean_reason(self):
        reason = (self.cleaned_data.get("reason") or "").strip()
        if not reason:
            raise ValidationError("A non-empty reason is required to record an attendance correction.")
        return reason


class SystemSettingForm(forms.ModelForm):
    class Meta:
        model = SystemSetting
        fields = [
            "default_session_duration_minutes",
            "default_qr_rotation_seconds",
            "low_attendance_threshold_percent",
        ]
        widgets = {
            "default_session_duration_minutes": forms.NumberInput(
                attrs={"class": "form-control", "min": 1, "max": 240}
            ),
            "default_qr_rotation_seconds": forms.NumberInput(
                attrs={"class": "form-control", "min": 0, "max": 3600}
            ),
            "low_attendance_threshold_percent": forms.NumberInput(
                attrs={"class": "form-control", "min": 0, "max": 100, "step": "0.5"}
            ),
        }
