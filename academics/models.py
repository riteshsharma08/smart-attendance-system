from django.db import models

from accounts.models import FacultyProfile, StudentProfile


class AcademicYear(models.Model):
    name = models.CharField(max_length=32, unique=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-name"]

    def __str__(self) -> str:
        return self.name


class Semester(models.Model):
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="semesters",
    )
    name = models.CharField(max_length=48)
    number = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-academic_year__name", "number", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "name"],
                name="uniq_semester_per_academic_year",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.academic_year.name})"


class Classroom(models.Model):
    name = models.CharField(max_length=80)
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="classrooms",
    )
    semester = models.ForeignKey(
        Semester,
        on_delete=models.PROTECT,
        related_name="classrooms",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "semester__number"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "academic_year", "semester"],
                name="uniq_classroom_year_semester",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} — {self.semester}"


class Subject(models.Model):
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=150)
    classroom = models.ForeignKey(
        Classroom,
        on_delete=models.PROTECT,
        related_name="subjects",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code", "name"]

    def __str__(self) -> str:
        return f"{self.code}: {self.name}"


class FacultyAssignment(models.Model):
    faculty = models.ForeignKey(
        FacultyProfile,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="faculty_assignments",
    )
    is_active = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject__code", "faculty__faculty_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["faculty", "subject"],
                name="uniq_faculty_subject_assignment",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.faculty.faculty_code} -> {self.subject.code}"


class StudentEnrolment(models.Model):
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name="enrolments",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="enrolments",
    )
    is_active = models.BooleanField(default=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject__code", "student__student_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject"],
                name="uniq_student_subject_enrolment",
            ),
        ]

    def __str__(self) -> str:
        status = "Active" if self.is_active else "Inactive"
        return f"{self.student.student_number} -> {self.subject.code} ({status})"
