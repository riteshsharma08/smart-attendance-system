from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.core.exceptions import ValidationError

from academics.models import Classroom
from accounts.models import FacultyProfile, StudentProfile, User


class StyledAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter username",
                "autocomplete": "username",
                "autofocus": True,
            }
        )
    )
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter password",
                "autocomplete": "current-password",
            }
        ),
    )
    def clean(self):
        cleaned_data = super().clean()

        user = self.get_user()

        if user and user.role == User.Role.STUDENT:
            student_profile = getattr(user, "student_profile", None)

            if student_profile and not student_profile.is_approved:
                raise forms.ValidationError(
                    "Your registration is pending Faculty approval. "
                    "Please try again after approval."
                )

        return cleaned_data


class StyledPasswordResetForm(PasswordResetForm):
    email = forms.EmailField(
        max_length=254,
        widget=forms.EmailInput(
            attrs={"class": "form-control", "placeholder": "name@college.edu", "autocomplete": "email"}
        ),
    )


class StyledSetPasswordForm(SetPasswordForm):
    new_password1 = forms.CharField(
        label="New password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )


class StudentSafeProfileForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=True, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control"}))
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    guardian_contact = forms.CharField(
        max_length=64, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )


class FacultySafeProfileForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=True, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control"}))
    department = forms.CharField(max_length=120, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))


class AdminUserCreateForm(forms.Form):
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )
    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control"}))
    role = forms.ChoiceField(choices=[(User.Role.FACULTY, "Faculty")],initial=User.Role.FACULTY,widget=forms.Select(attrs={"class": "form-select"}),)
    is_active = forms.BooleanField(
        required=False, initial=True, widget=forms.CheckboxInput(attrs={"class": "form-check-input"})
    )

    # Faculty fields
    faculty_code = forms.CharField(max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    department = forms.CharField(max_length=120, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))

    # Student fields
    student_number = forms.CharField(
        max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    roll_number = forms.CharField(max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    classroom = forms.ModelChoiceField(
        queryset=Classroom.objects.select_related("academic_year", "semester").all(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    guardian_contact = forms.CharField(
        max_length=64, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("A user with this username already exists.")
        return username

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        if role == User.Role.FACULTY:
            code = (cleaned.get("faculty_code") or "").strip()
            if not code:
                self.add_error("faculty_code", "Faculty code is required for faculty accounts.")
            elif FacultyProfile.objects.filter(faculty_code__iexact=code).exists():
                self.add_error("faculty_code", "This faculty code is already in use.")
        elif role == User.Role.STUDENT:
            student_num = (cleaned.get("student_number") or "").strip()
            if not student_num:
                self.add_error("student_number", "Student number is required for student accounts.")
            elif StudentProfile.objects.filter(student_number__iexact=student_num).exists():
                self.add_error("student_number", "This student number is already in use.")
        return cleaned


class AdminUserEditForm(forms.Form):
    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control"}))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control"}))
    role = forms.ChoiceField(choices=[(User.Role.FACULTY, "Faculty")],initial=User.Role.FACULTY,widget=forms.Select(attrs={"class": "form-select"}),)
    is_active = forms.BooleanField(
        required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"})
    )
    new_password = forms.CharField(
        min_length=8,
        required=False,
        help_text="Leave blank to keep the current password.",
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )

    faculty_code = forms.CharField(max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    department = forms.CharField(max_length=120, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))

    student_number = forms.CharField(
        max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    roll_number = forms.CharField(max_length=32, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    classroom = forms.ModelChoiceField(
        queryset=Classroom.objects.select_related("academic_year", "semester").all(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    guardian_contact = forms.CharField(
        max_length=64, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )

    def __init__(self, *args, user_instance: User, **kwargs):
        self.user_instance = user_instance
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        if role == User.Role.FACULTY:
            code = (cleaned.get("faculty_code") or "").strip()
            if not code:
                self.add_error("faculty_code", "Faculty code is required for faculty accounts.")
            else:
                qs = FacultyProfile.objects.filter(faculty_code__iexact=code).exclude(user=self.user_instance)
                if qs.exists():
                    self.add_error("faculty_code", "This faculty code is already assigned to another user.")
        elif role == User.Role.STUDENT:
            student_num = (cleaned.get("student_number") or "").strip()
            if not student_num:
                self.add_error("student_number", "Student number is required for student accounts.")
            else:
                qs = StudentProfile.objects.filter(student_number__iexact=student_num).exclude(user=self.user_instance)
                if qs.exists():
                    self.add_error("student_number", "This student number is already assigned to another user.")
        return cleaned

class FacultyRegistrationForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        label="Full Name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your name",
        }),
    )
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Choose username",
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Enter email",
        }),
    )
    faculty_code = forms.CharField(
        max_length=32,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter faculty code",
        }),
    )
    department = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    password = forms.CharField(
        min_length=8,
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )
    confirm_password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken.")
        return username

    def clean_faculty_code(self):
        code = self.cleaned_data["faculty_code"].strip()
        if FacultyProfile.objects.filter(faculty_code__iexact=code).exists():
            raise ValidationError("This faculty code is already registered.")
        return code

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get("password")
            and cleaned.get("confirm_password")
            and cleaned["password"] != cleaned["confirm_password"]
        ):
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned

class StudentRegistrationForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        label="Full Name",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your name",
        }),
    )
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Choose username",
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Enter email",
        }),
    )
    student_number = forms.CharField(
        max_length=32,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter student number",
        }),
    )
    roll_number = forms.CharField(
        max_length=32,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    classroom = forms.ModelChoiceField(
    queryset=Classroom.objects.none(),
    widget=forms.Select(attrs={"class": "form-select"}),
    empty_label="Select classroom",
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    password = forms.CharField(
        min_length=8,
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )
    confirm_password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "new-password",
        }),
    )
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["classroom"].queryset = (
            Classroom.objects.filter(
                is_active=True,
                academic_year__is_active=True,
                semester__is_active=True,
            )
            .select_related("academic_year", "semester")
            .order_by("name")
        )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken.")
        return username

    def clean_student_number(self):
        number = self.cleaned_data["student_number"].strip()
        if StudentProfile.objects.filter(student_number__iexact=number).exists():
            raise ValidationError("This student number is already registered.")
        return number

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get("password")
            and cleaned.get("confirm_password")
            and cleaned["password"] != cleaned["confirm_password"]
        ):
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned