"""Shared helpers for the coordinator portal.

This module deliberately does not import ``tracker.views`` so that both the
existing views and the newer coordinator tools can use it without circular
imports.
"""

from django.core.paginator import Paginator
from django.db.models import Q

from tracker.models import (
    Application,
    Opportunity,
    ProgressReport,
    Profile,
    Student,
)

PAGE_SIZE = 20


def is_coordinator(user):
    """True for superusers and for accounts whose profile role is coordinator."""
    if not user.is_authenticated:
        return False
    return user.is_superuser or Profile.objects.filter(
        user=user,
        role=Profile.Role.COORDINATOR,
    ).exists()


def paginate(request, queryset, per_page=PAGE_SIZE):
    """Return ``(page, query_string)``.

    ``query_string`` holds the current filters (without ``page``) so that
    pagination links keep the search and status filters.
    """
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()


def csv_safe(value):
    """Neutralise spreadsheet formula injection in exported cells.

    Excel and Google Sheets may treat formula prefixes as formulas even when
    whitespace comes first. Prefixing an apostrophe keeps them as text.
    """
    text = "" if value is None else str(value)
    if text[:1] in ("\t", "\r", "\n") or text.lstrip()[:1] in (
        "=",
        "+",
        "-",
        "@",
    ):
        return "'" + text
    return text


def full_name(user):
    return user.get_full_name() or user.username


def pending_counts():
    """Work-queue counts shown in the sidebar and on the dashboard."""
    return {
        "pending_student_count": Student.objects.filter(
            verification_status=Student.VerificationStatus.PENDING
        ).count(),
        "pending_application_count": Application.objects.filter(
            status__in=[
                Application.Status.SUBMITTED,
                Application.Status.UNDER_REVIEW,
                Application.Status.SHORTLISTED,
            ]
        ).count(),
        "pending_report_count": ProgressReport.objects.filter(
            status=ProgressReport.Status.SUBMITTED
        ).count(),
        "pending_opportunity_count": Opportunity.objects.filter(
            status=Opportunity.Status.PENDING
        ).count(),
    }


def filtered_applications(params):
    """Applications filtered by ``q`` (free text) and ``status``."""
    applications = Application.objects.select_related(
        "student__profile__user",
        "opportunity__organization",
        "placement",
    )
    status = (params.get("status") or "").strip()
    if status in Application.Status.values:
        applications = applications.filter(status=status)
    query = (params.get("q") or "").strip()
    if query:
        applications = applications.filter(
            Q(opportunity__title__icontains=query)
            | Q(opportunity__organization__name__icontains=query)
            | Q(student__student_number__icontains=query)
            | Q(student__profile__user__first_name__icontains=query)
            | Q(student__profile__user__last_name__icontains=query)
            | Q(student__profile__user__email__icontains=query)
            | Q(student__profile__user__username__icontains=query)
        )
    return applications


def filtered_students(params):
    """Students filtered by ``q`` (free text) and ``status``."""
    students = Student.objects.select_related("profile__user").order_by(
        "profile__user__last_name",
        "profile__user__first_name",
    )
    status = (params.get("status") or "").strip()
    if status in Student.VerificationStatus.values:
        students = students.filter(verification_status=status)
    query = (params.get("q") or "").strip()
    if query:
        students = students.filter(
            Q(student_number__icontains=query)
            | Q(school__icontains=query)
            | Q(program__icontains=query)
            | Q(cohort__icontains=query)
            | Q(profile__user__first_name__icontains=query)
            | Q(profile__user__last_name__icontains=query)
            | Q(profile__user__email__icontains=query)
            | Q(profile__user__username__icontains=query)
        )
    return students
