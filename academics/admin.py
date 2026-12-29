from django.contrib import admin

from academics.models import (
    AcademicYear,
    Classroom,
    FacultyAssignment,
    Semester,
    StudentEnrolment,
    Subject,
)


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ("name", "number", "academic_year", "is_active")
    list_filter = ("academic_year", "is_active")


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "semester", "is_active")
    list_filter = ("academic_year", "semester", "is_active")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "classroom", "is_active")
    list_filter = ("classroom", "is_active")
    search_fields = ("code", "name")


@admin.register(FacultyAssignment)
class FacultyAssignmentAdmin(admin.ModelAdmin):
    list_display = ("faculty", "subject", "is_active", "assigned_at")
    list_filter = ("is_active", "subject")


@admin.register(StudentEnrolment)
class StudentEnrolmentAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "is_active", "enrolled_at")
    list_filter = ("is_active", "subject")
