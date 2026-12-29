from django import forms

from academics.models import (
    AcademicYear,
    Classroom,
    FacultyAssignment,
    Semester,
    StudentEnrolment,
    Subject,
)
from accounts.models import FacultyProfile, StudentProfile


class AcademicYearForm(forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., 2026-2027"}),
            "start_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "end_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = ["academic_year", "name", "number", "is_active"]
        widgets = {
            "academic_year": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Semester V"}),
            "number": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 12}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ClassroomForm(forms.ModelForm):
    class Meta:
        model = Classroom
        fields = ["name", "academic_year", "semester", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., BCA Third Year - A"}),
            "academic_year": forms.Select(attrs={"class": "form-select"}),
            "semester": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["code", "name", "classroom", "is_active"]
        widgets = {
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., BCA501"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Web Programming & Security"}),
            "classroom": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class FacultyAssignmentForm(forms.ModelForm):
    faculty = forms.ModelChoiceField(
        queryset=FacultyProfile.objects.select_related("user").filter(user__is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.select_related("classroom").filter(is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = FacultyAssignment
        fields = ["faculty", "subject", "is_active"]
        widgets = {
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class StudentEnrolmentForm(forms.ModelForm):
    student = forms.ModelChoiceField(
        queryset=StudentProfile.objects.select_related("user", "classroom").filter(user__is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.select_related("classroom").filter(is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = StudentEnrolment
        fields = ["student", "subject", "is_active"]
        widgets = {
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class BulkClassroomEnrolmentForm(forms.Form):
    classroom = forms.ModelChoiceField(
        queryset=Classroom.objects.select_related("academic_year", "semester").filter(is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.select_related("classroom").filter(is_active=True),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
