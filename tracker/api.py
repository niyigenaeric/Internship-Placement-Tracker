"""Authenticated, role-scoped JSON API for the tracker."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from tracker.models import (
    Application,
    Opportunity,
    Placement,
    Profile,
    Student,
)


def _role_for(user):
    if user.is_superuser:
        return "admin"
    profile = Profile.objects.filter(user=user).first()
    if profile:
        return profile.role
    return "student"


def _available_opportunities():
    now = timezone.now()
    return Opportunity.objects.filter(
        status=Opportunity.Status.OPEN,
        is_archived=False,
    ).exclude(
        closes_at__lt=now,
    ).select_related("organization")


def _no_store(response):
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_GET
def api_me(request):
    role = _role_for(request.user)
    profile = Profile.objects.filter(user=request.user).first()
    student = Student.objects.filter(profile=profile).first() if profile else None
    return _no_store(JsonResponse({
        "id": request.user.pk,
        "name": request.user.get_full_name() or request.user.username,
        "email": request.user.email,
        "role": role,
        "student": {
            "id": student.pk,
            "verification_status": student.verification_status,
        } if student else None,
    }))


@login_required
@require_GET
def api_opportunities(request):
    role = _role_for(request.user)
    profile = Profile.objects.filter(user=request.user).first()

    if role == "student":
        student = Student.objects.filter(profile=profile).first()
        if not student or student.verification_status != Student.VerificationStatus.VERIFIED:
            return HttpResponseForbidden()
        applied_ids = set(
            Application.objects.filter(student=student).values_list(
                "opportunity_id", flat=True
            )
        )
        opportunities = _available_opportunities()
    elif role == "recruiter":
        if not profile:
            return HttpResponseForbidden()
        organization_ids = profile.organization_memberships.values_list(
            "organization_id", flat=True
        )
        opportunities = Opportunity.objects.filter(
            organization_id__in=organization_ids
        ).select_related("organization")
        applied_ids = set()
    else:
        opportunities = Opportunity.objects.select_related("organization")
        applied_ids = set()

    rows = []
    for opportunity in opportunities.order_by("organization__name", "title"):
        closes_at = opportunity.closes_at
        rows.append({
            "id": opportunity.pk,
            "title": opportunity.title,
            "description": opportunity.description,
            "location": opportunity.location,
            "slots": opportunity.slots,
            "status": opportunity.status,
            "is_archived": opportunity.is_archived,
            "closes_at": closes_at.isoformat() if closes_at else None,
            "organization": {
                "id": opportunity.organization.pk,
                "name": opportunity.organization.name,
                "industry": opportunity.organization.industry,
            },
            "detail_url": reverse(
                "student_opportunity_detail",
                args=[opportunity.pk],
            ) if role == "student" else None,
            "applied": opportunity.pk in applied_ids,
        })
    return _no_store(JsonResponse({"opportunities": rows}))


@login_required
@require_GET
def api_applications(request):
    role = _role_for(request.user)
    profile = Profile.objects.filter(user=request.user).first()

    applications = Application.objects.select_related(
        "student__profile__user",
        "opportunity__organization",
    )
    if role == "student":
        student = Student.objects.filter(profile=profile).first()
        if not student:
            return HttpResponseForbidden()
        applications = applications.filter(student=student)
    elif role == "recruiter":
        if not profile:
            return HttpResponseForbidden()
        organization_ids = profile.organization_memberships.values_list(
            "organization_id", flat=True
        )
        applications = applications.filter(
            opportunity__organization_id__in=organization_ids
        )
    elif role not in ("coordinator", "admin"):
        return HttpResponseForbidden()

    rows = []
    for application in applications.order_by("-applied_at"):
        rows.append({
            "id": application.pk,
            "status": application.status,
            "status_label": application.get_status_display(),
            "cover_letter": application.cover_letter,
            "rejection_reason": application.rejection_reason,
            "applied_at": application.applied_at.isoformat(),
            "student": {
                "id": application.student.pk,
                "name": (
                    application.student.profile.user.get_full_name()
                    or application.student.profile.user.email
                ),
                "student_number": application.student.student_number,
            },
            "opportunity": {
                "id": application.opportunity.pk,
                "title": application.opportunity.title,
                "organization": application.opportunity.organization.name,
            },
        })
    return _no_store(JsonResponse({"applications": rows}))


@login_required
@require_GET
def api_placements(request):
    role = _role_for(request.user)
    profile = Profile.objects.filter(user=request.user).first()

    placements = Placement.objects.select_related(
        "application__student__profile__user",
        "application__opportunity__organization",
    )
    if role == "student":
        student = Student.objects.filter(profile=profile).first()
        if not student:
            return HttpResponseForbidden()
        placements = placements.filter(application__student=student)
    elif role == "recruiter":
        if not profile:
            return HttpResponseForbidden()
        organization_ids = profile.organization_memberships.values_list(
            "organization_id", flat=True
        )
        placements = placements.filter(
            application__opportunity__organization_id__in=organization_ids
        )
    elif role not in ("coordinator", "admin"):
        return HttpResponseForbidden()

    rows = []
    for placement in placements.order_by("-created_at"):
        rows.append({
            "id": placement.pk,
            "status": placement.status,
            "status_label": placement.get_status_display(),
            "start_date": placement.start_date.isoformat() if placement.start_date else None,
            "end_date": placement.end_date.isoformat() if placement.end_date else None,
            "student": {
                "id": placement.application.student.pk,
                "name": (
                    placement.application.student.profile.user.get_full_name()
                    or placement.application.student.profile.user.email
                ),
            },
            "opportunity": {
                "id": placement.application.opportunity.pk,
                "title": placement.application.opportunity.title,
                "organization": placement.application.opportunity.organization.name,
            },
        })
    return _no_store(JsonResponse({"placements": rows}))
