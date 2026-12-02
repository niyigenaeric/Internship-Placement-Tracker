"""Coordinator-only exports and JSON endpoints.

* CSV exports for applications, placements and students.
* ``coordinator_chart_data`` feeds the analytics charts (static/js).
* ``coordinator_live_counts`` keeps the sidebar badges fresh without a reload.
"""

import csv
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from tracker.coordinator_helpers import (
    csv_safe,
    filtered_applications,
    filtered_students,
    full_name,
    is_coordinator,
    pending_counts,
)
from tracker.models import (
    Application,
    Organization,
    Placement,
    Student,
)


def _csv_response(filename, header, rows):
    stamp = timezone.localdate().isoformat()
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}-{stamp}.csv"'
    response["Cache-Control"] = "no-store"
    response.write("\ufeff")  # byte order mark so Excel reads UTF-8 correctly
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(value) for value in row])
    return response


@login_required
@require_GET
def coordinator_export_applications(request):
    if not is_coordinator(request.user):
        return HttpResponseForbidden()
    rows = (
        (
            application.pk,
            full_name(application.student.profile.user),
            application.student.student_number,
            application.student.profile.user.email,
            application.opportunity.organization.name,
            application.opportunity.title,
            application.get_status_display(),
            application.rejection_reason,
            timezone.localtime(application.applied_at).strftime("%Y-%m-%d %H:%M"),
        )
        for application in filtered_applications(request.GET)
    )
    return _csv_response(
        "applications",
        [
            "ID",
            "Student",
            "Student number",
            "Email",
            "Organization",
            "Internship",
            "Status",
            "Decision reason",
            "Applied at",
        ],
        rows,
    )


@login_required
@require_GET
def coordinator_export_placements(request):
    if not is_coordinator(request.user):
        return HttpResponseForbidden()
    placements = Placement.objects.select_related(
        "application__student__profile__user",
        "application__opportunity__organization",
    )
    rows = (
        (
            full_name(placement.application.student.profile.user),
            placement.application.student.student_number,
            placement.application.opportunity.organization.name,
            placement.application.opportunity.title,
            placement.start_date or "",
            placement.end_date or "",
            placement.get_status_display(),
        )
        for placement in placements
    )
    return _csv_response(
        "placements",
        [
            "Student",
            "Student number",
            "Organization",
            "Internship",
            "Start date",
            "End date",
            "Status",
        ],
        rows,
    )


@login_required
@require_GET
def coordinator_export_students(request):
    if not is_coordinator(request.user):
        return HttpResponseForbidden()
    rows = (
        (
            full_name(student.profile.user),
            student.profile.user.email,
            student.student_number,
            student.school,
            student.program,
            student.cohort,
            student.get_verification_status_display(),
        )
        for student in filtered_students(request.GET)
    )
    return _csv_response(
        "students",
        [
            "Name",
            "Email",
            "Student number",
            "School",
            "Programme",
            "Cohort",
            "Verification status",
        ],
        rows,
    )


def _no_store(response):
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_GET
def coordinator_live_counts(request):
    if not is_coordinator(request.user):
        return HttpResponseForbidden()
    return _no_store(JsonResponse(pending_counts()))


@login_required
@require_GET
def coordinator_chart_data(request):
    if not is_coordinator(request.user):
        return HttpResponseForbidden()

    def grouped(queryset, field, choices):
        totals = {
            row[field]: row["total"]
            for row in queryset.values(field).annotate(total=Count("id"))
        }
        return [
            {"key": key, "label": label, "value": totals.get(key, 0)}
            for key, label in choices
        ]

    since = timezone.now() - timedelta(days=183)
    monthly = (
        Application.objects.filter(applied_at__gte=since)
        .annotate(month=TruncMonth("applied_at"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )
    top_organizations = (
        Organization.objects.annotate(total=Count("opportunities__applications"))
        .filter(total__gt=0)
        .order_by("-total", "name")[:5]
    )
    return _no_store(
        JsonResponse(
            {
                "applications_by_status": grouped(
                    Application.objects.all(), "status", Application.Status.choices
                ),
                "placements_by_status": grouped(
                    Placement.objects.all(), "status", Placement.Status.choices
                ),
                "students_by_verification": grouped(
                    Student.objects.all(),
                    "verification_status",
                    Student.VerificationStatus.choices,
                ),
                "applications_by_month": [
                    {"label": row["month"].strftime("%b %Y"), "value": row["total"]}
                    for row in monthly
                ],
                "top_organizations": [
                    {"label": organization.name, "value": organization.total}
                    for organization in top_organizations
                ],
            }
        )
    )
