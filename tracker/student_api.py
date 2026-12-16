import json
from datetime import timedelta

from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from tracker.api import api_login_required
from tracker.forms import (
    ApplicationForm,
    InternshipQuestionForm,
    InternshipRequestForm,
    StudentProfileSettingsForm,
    StudentProgressReportForm,
)
from tracker.models import (
    Application,
    ApplicationStatusHistory,
    Document,
    InternshipQuestion,
    InternshipRequest,
    Notification,
    Organization,
    Placement,
    Profile,
    ProgressReport,
    Student,
)
from tracker.views import _available_opportunities


def _student_for_request(request, require_verified=False):
    profile = Profile.objects.filter(user=request.user).first()
    if (
        request.user.is_superuser
        or not profile
        or profile.role != Profile.Role.STUDENT
    ):
        return None, JsonResponse({"detail": "Student access is required."}, status=403)

    student = Student.objects.filter(profile=profile).first()
    if not student:
        return None, JsonResponse({"detail": "Student profile was not found."}, status=404)
    if (
        require_verified
        and student.verification_status != Student.VerificationStatus.VERIFIED
    ):
        return None, JsonResponse(
            {"detail": "Student account verification is required."},
            status=403,
        )
    return student, None


def _request_data(request):
    if request.content_type != "application/json":
        return request.POST, None
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({"detail": "Request body must be valid JSON."}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({"detail": "Request body must be a JSON object."}, status=400)
    return data, None


def _invalid_form(form):
    return JsonResponse({"errors": form.errors.get_json_data()}, status=400)


def _serialize_notification(notification):
    return {
        "id": notification.pk,
        "title": notification.title,
        "body": notification.body,
        "read_at": notification.read_at.isoformat() if notification.read_at else None,
        "created_at": notification.created_at.isoformat(),
    }


def _serialize_opportunity(opportunity, applied_opportunity_ids):
    return {
        "id": opportunity.pk,
        "title": opportunity.title,
        "description": opportunity.description,
        "location": opportunity.location,
        "slots": opportunity.slots,
        "closes_at": opportunity.closes_at.isoformat() if opportunity.closes_at else None,
        "organization": {
            "id": opportunity.organization_id,
            "name": opportunity.organization.name,
            "industry": opportunity.organization.industry,
        },
        "applied": opportunity.pk in applied_opportunity_ids,
    }


def _serialize_request(internship_request):
    invited = internship_request.invited_opportunity
    return {
        "id": internship_request.pk,
        "organization": {
            "id": internship_request.organization_id,
            "name": internship_request.organization.name,
        },
        "message": internship_request.message,
        "status": internship_request.status,
        "status_label": internship_request.get_status_display(),
        "response": internship_request.response,
        "invited_opportunity": {
            "id": invited.pk,
            "title": invited.title,
        } if invited else None,
        "created_at": internship_request.created_at.isoformat(),
    }


def _serialize_application(application, request):
    history = [
        {
            "status": item.new_status,
            "status_label": item.get_new_status_display(),
            "note": item.note,
            "created_at": item.created_at.isoformat(),
        }
        for item in application.status_history.all()
    ]
    documents = {}
    for key, field, document_type in (
        ("cover_letter", application.cover_letter_file, "cover-letter"),
        ("recommendation_letter", application.recommendation_letter, "recommendation-letter"),
        ("decision_letter", application.decision_letter_file, "decision-letter"),
    ):
        documents[key] = (
            request.build_absolute_uri(
                reverse(
                    "download_application_document",
                    args=[application.pk, document_type],
                )
            )
            if field and field.name
            else None
        )
    return {
        "id": application.pk,
        "status": application.status,
        "status_label": application.get_status_display(),
        "cover_letter": application.cover_letter,
        "acceptance_letter": application.acceptance_letter,
        "rejection_reason": application.rejection_reason,
        "applied_at": application.applied_at.isoformat(),
        "updated_at": application.updated_at.isoformat(),
        "opportunity": {
            "id": application.opportunity_id,
            "title": application.opportunity.title,
            "organization": application.opportunity.organization.name,
        },
        "documents": documents,
        "status_history": history,
    }


def _serialize_placement(placement):
    return {
        "id": placement.pk,
        "status": placement.status,
        "status_label": placement.get_status_display(),
        "start_date": placement.start_date.isoformat() if placement.start_date else None,
        "end_date": placement.end_date.isoformat() if placement.end_date else None,
        "opportunity": {
            "id": placement.application.opportunity_id,
            "title": placement.application.opportunity.title,
            "organization": placement.application.opportunity.organization.name,
        },
    }


def _serialize_report(report):
    return {
        "id": report.pk,
        "title": report.title,
        "content": report.content,
        "period_start": report.period_start.isoformat() if report.period_start else None,
        "period_end": report.period_end.isoformat() if report.period_end else None,
        "status": report.status,
        "status_label": report.get_status_display(),
        "submitted_at": report.submitted_at.isoformat(),
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "placement": {
            "id": report.placement_id,
            "opportunity": report.placement.application.opportunity.title,
        },
    }


@api_login_required
@require_GET
def student_dashboard_api(request):
    student, error = _student_for_request(request)
    if error:
        return error

    profile = student.profile
    applications = Application.objects.filter(student=student).select_related(
        "opportunity__organization"
    )
    placements = Placement.objects.filter(
        application__student=student,
    ).select_related("application__opportunity__organization")
    reports = ProgressReport.objects.filter(placement__application__student=student)
    notifications = profile.notifications.all()
    unread_count = notifications.filter(read_at__isnull=True).count()
    verified = student.verification_status == Student.VerificationStatus.VERIFIED
    open_opportunities = _available_opportunities() if verified else None
    recent_opportunities = (
        list(
            open_opportunities.select_related("organization").order_by("title")[:5]
        )
        if open_opportunities is not None
        else []
    )
    applied_opportunity_ids = set(
        applications.filter(
            opportunity_id__in=[item.pk for item in recent_opportunities]
        ).values_list("opportunity_id", flat=True)
    )

    return JsonResponse({
        "student": {
            "id": student.pk,
            "school": student.school,
            "student_number": student.student_number,
            "program": student.program,
            "cohort": student.cohort,
            "system_code": student.system_code,
            "verification_status": student.verification_status,
            "verification_status_label": student.get_verification_status_display(),
        },
        "summary": {
            "open_opportunities": open_opportunities.count() if verified else 0,
            "applications": applications.count(),
            "pending_applications": applications.filter(
                status__in=[
                    Application.Status.SUBMITTED,
                    Application.Status.UNDER_REVIEW,
                    Application.Status.SHORTLISTED,
                ]
            ).count(),
            "placements": placements.count(),
            "reports": reports.count(),
            "unread_notifications": unread_count,
        },
        "notifications": [
            _serialize_notification(item) for item in notifications[:50]
        ],
        "opportunities": [
            _serialize_opportunity(item, applied_opportunity_ids)
            for item in recent_opportunities
        ],
        "applications": [
            {
                "id": item.pk,
                "status": item.status,
                "status_label": item.get_status_display(),
                "applied_at": item.applied_at.isoformat(),
                "opportunity": item.opportunity.title,
                "organization": item.opportunity.organization.name,
            }
            for item in applications[:5]
        ],
        "placements": [
            _serialize_placement(item) for item in placements[:5]
        ],
    })


@api_login_required
@require_GET
def student_opportunities_api(request):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error

    opportunities = list(
        _available_opportunities().select_related("organization")
    )
    applied_opportunity_ids = set(
        Application.objects.filter(
            student=student,
            opportunity_id__in=[item.pk for item in opportunities],
        ).values_list("opportunity_id", flat=True)
    )
    organizations = Organization.objects.filter(
        memberships__profile__role=Profile.Role.RECRUITER
    ).distinct().order_by("name")
    recent_requests = InternshipRequest.objects.filter(
        student=student,
        created_at__gte=timezone.now() - timedelta(days=7),
    ).count()
    requests = InternshipRequest.objects.filter(
        student=student
    ).select_related("organization", "invited_opportunity")
    return JsonResponse({
        "opportunities": [
            _serialize_opportunity(item, applied_opportunity_ids)
            for item in opportunities
        ],
        "organizations": [
            {"id": item.pk, "name": item.name, "industry": item.industry}
            for item in organizations
        ],
        "requests_remaining": max(0, 3 - recent_requests),
        "requests": [_serialize_request(item) for item in requests],
    })


@api_login_required
@require_GET
def student_opportunity_detail_api(request, opportunity_id):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error

    opportunity = get_object_or_404(
        _available_opportunities().select_related("organization"),
        pk=opportunity_id,
    )
    application = Application.objects.filter(
        student=student,
        opportunity=opportunity,
    ).first()
    return JsonResponse({
        "opportunity": _serialize_opportunity(
            opportunity,
            {opportunity.pk} if application else set(),
        ),
        "application": _serialize_application(application, request) if application else None,
        "questions": [
            {
                "id": item.pk,
                "question": item.question,
                "answer": item.answer,
                "asked_at": item.asked_at.isoformat(),
                "answered_at": item.answered_at.isoformat() if item.answered_at else None,
            }
            for item in opportunity.questions.all()
        ],
    })


@api_login_required
@require_POST
def student_question_api(request, opportunity_id):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    opportunity = get_object_or_404(
        _available_opportunities(),
        pk=opportunity_id,
    )
    data, error = _request_data(request)
    if error:
        return error
    form = InternshipQuestionForm(data)
    if not form.is_valid():
        return _invalid_form(form)
    question = InternshipQuestion.objects.create(
        opportunity=opportunity,
        student=student,
        question=form.cleaned_data["question"],
    )
    return JsonResponse(
        {
            "id": question.pk,
            "question": question.question,
            "answer": question.answer,
            "asked_at": question.asked_at.isoformat(),
        },
        status=201,
    )


@api_login_required
@require_POST
def student_apply_api(request, opportunity_id):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    opportunity = get_object_or_404(
        _available_opportunities(),
        pk=opportunity_id,
    )
    form = ApplicationForm(request.POST, request.FILES)
    if not form.is_valid():
        return _invalid_form(form)

    with transaction.atomic():
        application, created = Application.objects.get_or_create(
            student=student,
            opportunity=opportunity,
            defaults={
                "cover_letter": form.cleaned_data["cover_letter"],
                "cover_letter_file": form.cleaned_data["cover_letter_file"] or "",
                "recommendation_letter": (
                    form.cleaned_data["recommendation_letter"] or ""
                ),
            },
        )
        if created:
            ApplicationStatusHistory.objects.create(
                application=application,
                old_status="",
                new_status=Application.Status.SUBMITTED,
                changed_by=request.user,
                note="Application submitted.",
            )
    return JsonResponse(
        {
            "application": _serialize_application(application, request),
            "created": created,
        },
        status=201 if created else 200,
    )


@api_login_required
@require_GET
def student_applications_api(request):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    applications = Application.objects.filter(student=student).select_related(
        "opportunity__organization"
    ).prefetch_related("status_history")
    return JsonResponse({
        "applications": [
            _serialize_application(item, request) for item in applications
        ],
    })


@api_login_required
@require_GET
def student_placements_api(request):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    placements = Placement.objects.filter(
        application__student=student,
    ).select_related("application__opportunity__organization")
    reports = ProgressReport.objects.filter(
        placement__application__student=student,
    ).select_related("placement__application__opportunity")
    return JsonResponse({
        "placements": [_serialize_placement(item) for item in placements],
        "reports": [_serialize_report(item) for item in reports],
    })


@api_login_required
@require_http_methods(["GET", "POST"])
def student_reports_api(request):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    reports = ProgressReport.objects.filter(
        placement__application__student=student,
    ).select_related("placement__application__opportunity")
    if request.method == "GET":
        active_placements = Placement.objects.filter(
            application__student=student,
            status=Placement.Status.ACTIVE,
        ).select_related("application__opportunity")
        return JsonResponse({
            "reports": [_serialize_report(item) for item in reports],
            "active_placements": [
                {
                    "id": item.pk,
                    "opportunity": item.application.opportunity.title,
                }
                for item in active_placements
            ],
        })

    data, error = _request_data(request)
    if error:
        return error
    form = StudentProgressReportForm(data, student=student)
    if not form.is_valid():
        return _invalid_form(form)
    report = form.save()
    return JsonResponse({"report": _serialize_report(report)}, status=201)


@api_login_required
@require_http_methods(["GET", "POST"])
def student_settings_api(request):
    student, error = _student_for_request(request)
    if error:
        return error
    if request.method == "GET":
        documents = Document.objects.filter(
            owner=student.profile,
            document_type=Document.Type.SCHOOL_CHANGE_PROOF,
        ).order_by("-created_at")
        return JsonResponse({
            "student": {
                "school": student.school,
                "student_number": student.student_number,
                "program": student.program,
                "cohort": student.cohort,
                "verification_status": student.verification_status,
                "verification_status_label": student.get_verification_status_display(),
            },
            "documents": [
                {
                    "id": item.pk,
                    "filename": item.file.name.rsplit("/", 1)[-1],
                    "created_at": item.created_at.isoformat(),
                    "download_url": request.build_absolute_uri(
                        reverse("download_student_document", args=[item.pk])
                    ),
                }
                for item in documents
            ],
        })

    form = StudentProfileSettingsForm(
        request.POST,
        request.FILES,
        instance=student,
    )
    if not form.is_valid():
        return _invalid_form(form)
    with transaction.atomic():
        student = form.save()
        supporting_document = form.cleaned_data.get("supporting_document")
        if supporting_document:
            Document.objects.create(
                owner=student.profile,
                document_type=Document.Type.SCHOOL_CHANGE_PROOF,
                file=supporting_document,
            )
    return JsonResponse({
        "student": {
            "school": student.school,
            "student_number": student.student_number,
            "program": student.program,
            "cohort": student.cohort,
            "verification_status": student.verification_status,
            "verification_status_label": student.get_verification_status_display(),
        },
    })


@api_login_required
@require_POST
def student_internship_request_api(request):
    student, error = _student_for_request(request, require_verified=True)
    if error:
        return error
    organizations = Organization.objects.filter(
        memberships__profile__role=Profile.Role.RECRUITER
    ).distinct()
    data, error = _request_data(request)
    if error:
        return error
    form = InternshipRequestForm(data, organization_queryset=organizations)
    if not form.is_valid():
        return _invalid_form(form)

    with transaction.atomic():
        Student.objects.select_for_update().get(pk=student.pk)
        recent_count = InternshipRequest.objects.filter(
            student=student,
            created_at__gte=timezone.now() - timedelta(days=7),
        ).count()
        if recent_count >= 3:
            return JsonResponse(
                {"detail": "You can send at most 3 internship requests every 7 days."},
                status=429,
            )
        internship_request = InternshipRequest.objects.create(
            student=student,
            organization=form.cleaned_data["organization"],
            message=form.cleaned_data["message"],
        )
    return JsonResponse(
        {"request": _serialize_request(internship_request)},
        status=201,
    )


@api_login_required
@require_POST
def student_notification_read_api(request, notification_id):
    student, error = _student_for_request(request)
    if error:
        return error
    notification = Notification.objects.filter(
        pk=notification_id,
        recipient=student.profile,
    ).first()
    if not notification:
        return JsonResponse({"detail": "Notification was not found."}, status=404)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return JsonResponse({"notification": _serialize_notification(notification)})


@api_login_required
@require_POST
def student_notifications_read_all_api(request):
    student, error = _student_for_request(request)
    if error:
        return error
    updated = student.profile.notifications.filter(
        read_at__isnull=True
    ).update(read_at=timezone.now())
    return JsonResponse({"updated": updated})
