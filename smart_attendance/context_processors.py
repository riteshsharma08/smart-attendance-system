from academics.models import AcademicYear


def active_academic_year(request):
    academic_year = AcademicYear.objects.filter(
        is_active=True
    ).order_by("-start_date", "-name").first()

    return {
        "ACTIVE_ACADEMIC_YEAR": academic_year
    }