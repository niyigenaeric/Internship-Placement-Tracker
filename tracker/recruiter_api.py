import json

from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from tracker.api import _no_store, _user_payload, api_login_required
from tracker.forms import (
    InternshipQuestionAnswerForm,
    InternshipRequestResponseForm,
    RecruiterApplicationReviewForm,
    RecruiterOpportunityForm,
    RecruiterPlacementForm,
)
from tracker.models import (
    Application,
    ApplicationStatusHistory,
    InternshipQuestion,
    InternshipRequest,
    Notification,
    Opportunity,
    OrganizationMembership,
    Placement,
    Profile,
)
from tracker.recruiter_activation import activate_recruiter_invite
from tracker.views import (
    _available_opportunities,
    _close_expired_opportunities,
    _recruiter_account_organization,
    _recruiter_application_queryset,
    _recruiter_organizations,
    _update_application_status,
)


def _recruiter_for_request(request):
    profile = Profile.objects.filter(user=request.user).first()
    if (
        request.user.is_superuser
        or not profile
        or profile.role != Profile.Role.RECRUITER
    ):
        return None, None, JsonResponse({"detail": "Recruiter access is required."}, status=403)
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return None, None, JsonResponse(
            {"detail": "No organization is linked to this recruiter account."},
            status=403,
        )
    return profile, organizations, None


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


@require_POST
def recruiter_activation_api(request):
    if request.user.is_authenticated:
        return _no_store(
            JsonResponse(
                {"detail": "Sign out before activating a recruiter account."},
                status=409,
            )
        )
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _no_store(
            JsonResponse({"detail": "Request body must be valid JSON."}, status=400)
        )
    if not isinstance(payload, dict):
        return _no_store(
            JsonResponse(
                {"detail": "Request body must be a JSON object."},
                status=400,
            )
        )
    fields = ("code", "full_name", "email", "password", "confirm_password")
    if not all(isinstance(payload.get(field), str) for field in fields):
        return _no_store(
            JsonResponse(
                {"detail": "All activation fields must be strings."},
                status=400,
            )
        )

    user, form = activate_recruiter_invite(payload)
    if not user:
        return _no_store(_invalid_form(form))
    login(
        request,
        user,
        backend="django.contrib.auth.backends.ModelBackend",
    )
    return _no_store(JsonResponse(_user_payload(user), status=201))


def _opportunities_queryset(organizations):
    return Opportunity.objects.filter(
        organization__in=organizations
    ).select_related("organization").annotate(
        application_count=Count("applications"),
        accepted_count=Count(
            "applications",
            filter=Q(applications__status=Application.Status.ACCEPTED),
        ),
    ).order_by("organization__name", "title")


def _serialize_opportunity(opportunity):
    return {
        "id": opportunity.pk,
        "organization": {
            "id": opportunity.organization_id,
            "name": opportunity.organization.name,
        },
        "title": opportunity.title,
        "description": opportunity.description,
        "location": opportunity.location,
        "slots": opportunity.slots,
        "status": opportunity.status,
        "status_label": opportunity.get_status_display(),
        "is_archived": opportunity.is_archived,
        "closes_at": opportunity.closes_at.isoformat() if opportunity.closes_at else None,
        "closes_at_local": (
            timezone.localtime(opportunity.closes_at).strftime("%Y-%m-%dT%H:%M")
            if opportunity.closes_at else ""
        ),
        "rejection_reason": opportunity.rejection_reason,
        "application_count": getattr(opportunity, "application_count", 0),
        "accepted_count": getattr(opportunity, "accepted_count", 0),
    }


def _serialize_application(application, request):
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
    placement = getattr(application, "placement", None)
    return {
        "id": application.pk,
        "status": application.status,
        "status_label": application.get_status_display(),
        "cover_letter": application.cover_letter,
        "acceptance_letter": application.acceptance_letter,
        "rejection_reason": application.rejection_reason,
        "applied_at": application.applied_at.isoformat(),
        "student": {
            "id": application.student_id,
            "name": (
                application.student.profile.user.get_full_name()
                or application.student.profile.user.email
            ),
            "email": application.student.profile.user.email,
            "school": application.student.school,
            "student_number": application.student.student_number,
            "program": application.student.program,
            "cohort": application.student.cohort,
        },
        "opportunity": {
            "id": application.opportunity_id,
            "title": application.opportunity.title,
            "organization": application.opportunity.organization.name,
        },
        "documents": documents,
        "status_history": [
            {
                "old_status": item.old_status,
                "new_status": item.new_status,
                "status_label": item.get_new_status_display(),
                "note": item.note,
                "changed_by": (
                    item.changed_by.get_full_name()
                    or item.changed_by.username
                ) if item.changed_by else None,
                "created_at": item.created_at.isoformat(),
            }
            for item in application.status_history.all()
        ],
        "placement": {
            "id": placement.pk,
            "start_date": placement.start_date.isoformat() if placement.start_date else None,
            "end_date": placement.end_date.isoformat() if placement.end_date else None,
            "status": placement.status,
            "status_label": placement.get_status_display(),
        } if placement else None,
    }


def _serialize_question(question):
    return {
        "id": question.pk,
        "organization": question.opportunity.organization.name,
        "opportunity": {
            "id": question.opportunity_id,
            "title": question.opportunity.title,
        },
        "student": {
            "id": question.student_id,
            "name": (
                question.student.profile.user.get_full_name()
                or question.student.profile.user.email
            ),
            "email": question.student.profile.user.email,
            "program": question.student.program,
        },
        "question": question.question,
        "answer": question.answer,
        "asked_at": question.asked_at.isoformat(),
        "answered_at": question.answered_at.isoformat() if question.answered_at else None,
    }


def _serialize_internship_request(internship_request):
    invited = internship_request.invited_opportunity
    return {
        "id": internship_request.pk,
        "organization": {
            "id": internship_request.organization_id,
            "name": internship_request.organization.name,
        },
        "student": {
            "id": internship_request.student_id,
            "name": (
                internship_request.student.profile.user.get_full_name()
                or internship_request.student.profile.user.email
            ),
            "program": internship_request.student.program,
            "cohort": internship_request.student.cohort,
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


def _serialize_question_response(question):
    return {
        "id": question.pk,
        "answer": question.answer,
        "answered_at": question.answered_at.isoformat() if question.answered_at else None,
    }


@api_login_required
@require_GET
def recruiter_dashboard_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error

    opportunities = _opportunities_queryset(organizations).filter(is_archived=False)
    applications = _recruiter_application_queryset(request.user)
    pending_applications = applications.filter(
        status__in=[
            Application.Status.SUBMITTED,
            Application.Status.UNDER_REVIEW,
            Application.Status.SHORTLISTED,
        ]
    )
    pending_questions = InternshipQuestion.objects.filter(
        opportunity__organization__in=organizations,
        answered_at__isnull=True,
    )
    pending_requests = InternshipRequest.objects.filter(
        organization__in=organizations,
        status=InternshipRequest.Status.PENDING,
    )
    recent_applications = applications.select_related(
        "student__profile__user",
        "opportunity__organization",
    )[:6]
    return JsonResponse({
        "organizations": [
            {"id": item.pk, "name": item.name}
            for item in organizations.order_by("name")
        ],
        "summary": {
            "opportunities": opportunities.count(),
            "open_opportunities": _available_opportunities().filter(
                organization__in=organizations
            ).count(),
            "applications": applications.count(),
            "pending_applications": pending_applications.count(),
            "accepted_applications": applications.filter(
                status=Application.Status.ACCEPTED
            ).count(),
            "pending_questions": pending_questions.count(),
            "pending_requests": pending_requests.count(),
        },
        "opportunities": [
            _serialize_opportunity(item) for item in opportunities[:4]
        ],
        "recent_applications": [
            {
                "id": item.pk,
                "status_label": item.get_status_display(),
                "applied_at": item.applied_at.isoformat(),
                "student_name": (
                    item.student.profile.user.get_full_name()
                    or item.student.profile.user.email
                ),
                "opportunity": item.opportunity.title,
                "organization": item.opportunity.organization.name,
            }
            for item in recent_applications
        ],
    })


@api_login_required
@require_GET
def recruiter_settings_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    memberships = OrganizationMembership.objects.filter(
        organization__in=organizations,
        profile=request.user.profile,
        profile__role=Profile.Role.RECRUITER,
    ).select_related("organization").order_by("organization__name")
    return JsonResponse({
        "organizations": [
            {
                "id": item.organization_id,
                "name": item.organization.name,
                "activation_code": item.organization.activation_code,
                "address": item.organization.address,
                "contact_email": item.organization.contact_email,
                "contact_phone": item.organization.contact_phone,
            }
            for item in memberships
        ],
    })


@api_login_required
@require_GET
def recruiter_opportunities_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    _close_expired_opportunities()
    opportunities = list(_opportunities_queryset(organizations))
    current = [item for item in opportunities if not item.is_archived]
    archived = [item for item in opportunities if item.is_archived]
    return JsonResponse({
        "current_opportunities": [_serialize_opportunity(item) for item in current],
        "archived_opportunities": [_serialize_opportunity(item) for item in archived],
        "total_application_count": Application.objects.filter(
            opportunity__organization__in=organizations
        ).count(),
        "pending_question_count": InternshipQuestion.objects.filter(
            opportunity__organization__in=organizations,
            answered_at__isnull=True,
        ).count(),
        "pending_request_count": InternshipRequest.objects.filter(
            organization__in=organizations,
            status=InternshipRequest.Status.PENDING,
        ).count(),
        "can_create": _recruiter_account_organization(request.user) is not None,
    })


@api_login_required
@require_http_methods(["GET", "POST"])
def recruiter_opportunity_create_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    organization = _recruiter_account_organization(request.user)
    if organization is None:
        return JsonResponse(
            {"detail": "Creating listings requires exactly one linked organization."},
            status=403,
        )
    if request.method == "GET":
        return JsonResponse({"organization": organization.name, "opportunity": None})

    data, error = _request_data(request)
    if error:
        return error
    form = RecruiterOpportunityForm(data)
    if not form.is_valid():
        return _invalid_form(form)
    opportunity = form.save(commit=False)
    opportunity.organization = organization
    opportunity.status = Opportunity.Status.PENDING
    opportunity.created_by = request.user
    opportunity.reviewed_by = None
    opportunity.reviewed_at = None
    opportunity.rejection_reason = ""
    opportunity.save()
    opportunity = _opportunities_queryset(organizations).get(pk=opportunity.pk)
    return JsonResponse(
        {"opportunity": _serialize_opportunity(opportunity)},
        status=201,
    )


@api_login_required
@require_http_methods(["GET", "POST"])
def recruiter_opportunity_detail_api(request, opportunity_id):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    organization = _recruiter_account_organization(request.user)
    if organization is None:
        return JsonResponse(
            {"detail": "Editing listings requires exactly one linked organization."},
            status=403,
        )
    _close_expired_opportunities()
    opportunity = get_object_or_404(
        _opportunities_queryset(organizations),
        pk=opportunity_id,
        organization=organization,
    )
    if request.method == "GET":
        return JsonResponse({"opportunity": _serialize_opportunity(opportunity)})

    data, error = _request_data(request)
    if error:
        return error
    form = RecruiterOpportunityForm(data, instance=opportunity)
    if not form.is_valid():
        return _invalid_form(form)
    opportunity = form.save(commit=False)
    opportunity.status = Opportunity.Status.PENDING
    opportunity.reviewed_by = None
    opportunity.reviewed_at = None
    opportunity.rejection_reason = ""
    opportunity.save()
    opportunity = _opportunities_queryset(organizations).get(pk=opportunity.pk)
    return JsonResponse({"opportunity": _serialize_opportunity(opportunity)})


@api_login_required
@require_POST
def recruiter_archive_opportunity_api(request, opportunity_id):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    opportunity = get_object_or_404(
        Opportunity.objects.filter(organization__in=organizations),
        pk=opportunity_id,
    )
    opportunity.is_archived = True
    opportunity.save(update_fields=["is_archived", "updated_at"])
    return JsonResponse({"opportunity": _serialize_opportunity(
        _opportunities_queryset(organizations).get(pk=opportunity.pk)
    )})


@api_login_required
@require_POST
def recruiter_restore_opportunity_api(request, opportunity_id):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    opportunity = get_object_or_404(
        Opportunity.objects.filter(organization__in=organizations),
        pk=opportunity_id,
    )
    opportunity.is_archived = False
    opportunity.save(update_fields=["is_archived", "updated_at"])
    return JsonResponse({"opportunity": _serialize_opportunity(
        _opportunities_queryset(organizations).get(pk=opportunity.pk)
    )})


@api_login_required
@require_GET
def recruiter_applications_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    applications = _recruiter_application_queryset(request.user)
    status = request.GET.get("status", "")
    valid_statuses = {value for value, _ in Application.Status.choices}
    if status in valid_statuses:
        applications = applications.filter(status=status)
    else:
        status = ""
    selected_internship = request.GET.get("internship", "")
    allowed_opportunity_ids = set(
        Opportunity.objects.filter(organization__in=organizations).values_list(
            "pk", flat=True
        )
    )
    if selected_internship.isdigit() and int(selected_internship) in allowed_opportunity_ids:
        applications = applications.filter(opportunity_id=int(selected_internship))
    else:
        selected_internship = ""
    applications = applications.select_related(
        "student__profile__user",
        "opportunity__organization",
        "placement",
    ).prefetch_related("status_history__changed_by")
    return JsonResponse({
        "applications": [
            _serialize_application(item, request) for item in applications
        ],
        "opportunities": [
            _serialize_opportunity(item)
            for item in _opportunities_queryset(organizations)
        ],
        "status_choices": [
            {"value": value, "label": label}
            for value, label in Application.Status.choices
        ],
        "placement_status_choices": [
            {"value": value, "label": label}
            for value, label in Placement.Status.choices
        ],
        "selected_status": status,
        "selected_internship": selected_internship,
    })


@api_login_required
@require_POST
def recruiter_review_application_api(request, application_id):
    _, _, error = _recruiter_for_request(request)
    if error:
        return error
    application = get_object_or_404(
        _recruiter_application_queryset(request.user),
        pk=application_id,
    )
    data, error = _request_data(request)
    if error:
        return error
    form = RecruiterApplicationReviewForm(data, request.FILES)
    if not form.is_valid():
        return _invalid_form(form)
    try:
        updated_application = _update_application_status(
            application.pk,
            form.cleaned_data["status"],
            request.user,
            form.cleaned_data.get("rejection_reason", ""),
            acceptance_letter=form.cleaned_data.get("acceptance_letter", ""),
            decision_letter_file=form.cleaned_data.get("decision_letter_file"),
            placement_start_date=form.cleaned_data.get("placement_start_date"),
            placement_end_date=form.cleaned_data.get("placement_end_date"),
            placement_status=form.cleaned_data.get("placement_status"),
        )
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=409)
    updated_application = _recruiter_application_queryset(request.user).select_related(
        "student__profile__user",
        "opportunity__organization",
        "placement",
    ).prefetch_related("status_history__changed_by").get(pk=updated_application.pk)
    return JsonResponse({"application": _serialize_application(updated_application, request)})


@api_login_required
@require_POST
def recruiter_edit_placement_api(request, placement_id):
    _, _, error = _recruiter_for_request(request)
    if error:
        return error
    accepted_applications = _recruiter_application_queryset(request.user).filter(
        status=Application.Status.ACCEPTED,
    )
    placement = get_object_or_404(
        Placement.objects.filter(application__in=accepted_applications),
        pk=placement_id,
    )
    data, error = _request_data(request)
    if error:
        return error
    form = RecruiterPlacementForm(data, instance=placement)
    if not form.is_valid():
        return _invalid_form(form)
    placement = form.save()
    return JsonResponse({
        "placement": {
            "id": placement.pk,
            "status": placement.status,
            "status_label": placement.get_status_display(),
            "start_date": placement.start_date.isoformat() if placement.start_date else None,
            "end_date": placement.end_date.isoformat() if placement.end_date else None,
        },
    })


@api_login_required
@require_GET
def recruiter_questions_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    questions = InternshipQuestion.objects.filter(
        opportunity__organization__in=organizations,
        opportunity__organization__memberships__profile__user=request.user,
        opportunity__organization__memberships__profile__role=Profile.Role.RECRUITER,
    ).select_related(
        "opportunity__organization",
        "student__profile__user",
    ).distinct()
    return JsonResponse({
        "questions": [_serialize_question(item) for item in questions],
        "pending_question_count": questions.filter(answered_at__isnull=True).count(),
    })


@api_login_required
@require_POST
def recruiter_answer_question_api(request, question_id):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    question = get_object_or_404(
        InternshipQuestion.objects.filter(
            opportunity__organization__in=organizations,
            opportunity__organization__memberships__profile__user=request.user,
            opportunity__organization__memberships__profile__role=Profile.Role.RECRUITER,
        ),
        pk=question_id,
    )
    data, error = _request_data(request)
    if error:
        return error
    form = InternshipQuestionAnswerForm(data)
    if not form.is_valid():
        return _invalid_form(form)
    question.answer = form.cleaned_data["answer"]
    question.answered_by = request.user
    question.answered_at = timezone.now()
    question.save(update_fields=["answer", "answered_by", "answered_at"])
    Notification.objects.create(
        recipient=question.student.profile,
        title="Your internship question was answered",
        body=f"A recruiter answered your question about {question.opportunity.title}.",
    )
    return JsonResponse({"question": _serialize_question_response(question)})


def _eligible_invitation_opportunities(internship_request):
    return (
        _available_opportunities()
        .filter(organization=internship_request.organization)
        .exclude(applications__student=internship_request.student)
        .distinct()
    )


@api_login_required
@require_GET
def recruiter_requests_api(request):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    requests = InternshipRequest.objects.filter(
        organization__in=organizations
    ).select_related(
        "organization",
        "student__profile__user",
        "invited_opportunity",
    )
    rows = []
    for item in requests:
        row = _serialize_internship_request(item)
        row["eligible_opportunities"] = [
            {"id": opportunity.pk, "title": opportunity.title}
            for opportunity in _eligible_invitation_opportunities(item)
        ] if item.status == InternshipRequest.Status.PENDING else []
        rows.append(row)
    return JsonResponse({
        "requests": rows,
        "pending_request_count": requests.filter(
            status=InternshipRequest.Status.PENDING
        ).count(),
    })


@api_login_required
@require_POST
def recruiter_respond_request_api(request, request_id):
    _, organizations, error = _recruiter_for_request(request)
    if error:
        return error
    internship_request = get_object_or_404(
        InternshipRequest.objects.filter(organization__in=organizations),
        pk=request_id,
        status=InternshipRequest.Status.PENDING,
    )
    eligible_opportunities = _eligible_invitation_opportunities(internship_request)
    data, error = _request_data(request)
    if error:
        return error
    form = InternshipRequestResponseForm(
        data,
        opportunity_queryset=eligible_opportunities,
    )
    if not form.is_valid():
        return _invalid_form(form)

    decision = form.cleaned_data["decision"]
    response_text = form.cleaned_data["response"]
    with transaction.atomic():
        internship_request = InternshipRequest.objects.select_for_update().get(
            pk=internship_request.pk
        )
        if internship_request.status != InternshipRequest.Status.PENDING:
            return JsonResponse({"detail": "This request has already been answered."}, status=409)

        if decision == InternshipRequest.Status.INVITED:
            selected_opportunity = form.cleaned_data["opportunity"]
            opportunity = Opportunity.objects.select_for_update().get(
                pk=selected_opportunity.pk,
                organization=internship_request.organization,
            )
            if (
                opportunity.status != Opportunity.Status.OPEN
                or (
                    opportunity.closes_at
                    and opportunity.closes_at <= timezone.now()
                )
                or Application.objects.filter(
                    opportunity=opportunity,
                    status=Application.Status.ACCEPTED,
                ).count() >= opportunity.slots
            ):
                return JsonResponse(
                    {"detail": "That internship is no longer available for an invitation."},
                    status=409,
                )
            application, created = Application.objects.get_or_create(
                student=internship_request.student,
                opportunity=opportunity,
                defaults={"cover_letter": internship_request.message},
            )
            if not created:
                return JsonResponse(
                    {"detail": "This student already has an application for that internship."},
                    status=409,
                )
            ApplicationStatusHistory.objects.create(
                application=application,
                old_status="",
                new_status=Application.Status.SUBMITTED,
                changed_by=request.user,
                note="Application created from a recruiter invitation.",
            )
            internship_request.invited_opportunity = opportunity
            response_text = response_text or (
                f"You are invited to apply for {opportunity.title}."
            )

        internship_request.status = decision
        internship_request.response = response_text
        internship_request.responded_by = request.user
        internship_request.responded_at = timezone.now()
        internship_request.save(
            update_fields=[
                "status",
                "response",
                "invited_opportunity",
                "responded_by",
                "responded_at",
                "updated_at",
            ]
        )
        Notification.objects.create(
            recipient=internship_request.student.profile,
            title=(
                "Internship invitation"
                if decision == InternshipRequest.Status.INVITED
                else "Internship request update"
            ),
            body=(
                f"{internship_request.organization.name}: "
                f"{response_text or 'Your internship request was declined.'}"
            ),
        )
    return JsonResponse({"request": _serialize_internship_request(internship_request)})
