
from django.urls import path

from academics import views

app_name = "academics"

urlpatterns = [
    path("", views.academic_overview_view, name="overview"),
    path("years/create/", views.academic_year_create_view, name="year_create"),
    path("years/<int:year_id>/delete/",views.academic_year_delete_view,name="year_delete",),
    path("semesters/create/", views.semester_create_view, name="semester_create"),
    path("classrooms/create/", views.classroom_create_view, name="classroom_create"),
    path("subjects/create/", views.subject_create_view, name="subject_create"),
    path("subjects/<int:subject_id>/edit/", views.subject_edit_view, name="subject_edit"),

        # Semester management
    path(
        "semesters/<int:semester_id>/edit/",
        views.semester_edit_view,
        name="semester_edit",
    ),
    path(
        "semesters/<int:semester_id>/toggle/",
        views.semester_toggle_view,
        name="semester_toggle",
    ),
    path(
        "semesters/<int:semester_id>/delete/",
        views.semester_delete_view,
        name="semester_delete",
    ),

    # Classroom management
    path(
        "classrooms/<int:classroom_id>/edit/",
        views.classroom_edit_view,
        name="classroom_edit",
    ),
    path(
        "classrooms/<int:classroom_id>/toggle/",
        views.classroom_toggle_view,
        name="classroom_toggle",
    ),
    path(
        "classrooms/<int:classroom_id>/delete/",
        views.classroom_delete_view,
        name="classroom_delete",
    ),

    # Subject management
    path(
        "subjects/<int:subject_id>/toggle/",
        views.subject_toggle_view,
        name="subject_toggle",
    ),
    path(
        "subjects/<int:subject_id>/delete/",
        views.subject_delete_view,
        name="subject_delete",
    ),

    path("assignments/", views.assignment_list_view, name="assignments"),
    path(
        "assignments/<int:assignment_id>/toggle/",
        views.assignment_toggle_view,
        name="assignment_toggle",
    ),

    path("faculty/subjects/", views.faculty_subjects_view, name="faculty_subjects"),
    path(
        "faculty/subjects/<int:subject_id>/enrol/",
        views.faculty_subject_enrol_view,
        name="faculty_subject_enrol",
    ),

    path("enrolments/", views.enrolment_list_view, name="enrolments"),
    path(
        "enrolments/<int:enrolment_id>/toggle/",
        views.enrolment_toggle_view,
        name="enrolment_toggle",
    ),
    path(
    "faculty/subjects/<int:subject_id>/students/",
    views.faculty_subject_students_view,
    name="faculty_subject_students",
    ),

    path(
    "faculty/subjects/<int:subject_id>/students/<int:enrolment_id>/remove/",
    views.faculty_subject_student_remove_view,
    name="faculty_subject_student_remove",
    ),
        path(
        "faculty/pending-students/",
        views.faculty_pending_students_view,
        name="faculty_pending_students",
    ),
    path(
        "faculty/pending-students/<int:student_id>/approve/",
        views.faculty_student_approve_view,
        name="faculty_student_approve",
    ),
]
