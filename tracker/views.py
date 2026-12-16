from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Count, F, Q
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from tracker.coordinator_helpers import (
    filtered_applications,
    filtered_students,
    paginate,
)
from tracker.forms import (
    ApplicationForm,
    ApplicationReviewForm,
    InternshipQuestionAnswerForm,
    InternshipQuestionForm,
    InternshipRequestForm,
    InternshipRequestResponseForm,
    OpportunityForm,
    OpportunityReviewForm,
    OrganizationForm,
    PlacementForm,
    RecruiterActivationForm,
    RecruiterApplicationReviewForm,
    RecruiterOpportunityForm,
    RecruiterPlacementForm,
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
    Opportunity,
    Organization,
    OrganizationMembership,
    Placement,
    Profile,
    ProgressReport,
    Student,
)
from tracker.recruiter_activation import activate_recruiter_invite


class SignupForm(forms.Form):
    account_type = forms.ChoiceField(
        choices=[("student", "Student"), ("recruiter", "Recruiter")],
        initial="student",
    )
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    school = forms.CharField(max_length=200, required=False)
    student_number = forms.CharField(max_length=50, required=False)
    program = forms.CharField(max_length=150, required=False, label="Program / class")
    cohort = forms.CharField(max_length=100, required=False, label="Cohort / year")
    company_name = forms.CharField(
        max_length=200,
        required=False,
        label="Company name",
    )
    company_address = forms.CharField(
        max_length=255,
        required=False,
        label="Company address",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    company_phone = forms.CharField(
        max_length=40,
        required=False,
        label="Company phone",
    )
    company_industry = forms.CharField(
        max_length=120,
        required=False,
        label="Industry",
    )
    company_website = forms.URLField(
        required=False,
        label="Company website",
    )
    password = forms.CharField(widget=forms.PasswordInput)
    confirm_password = forms.CharField(widget=forms.PasswordInput)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        validate_email(email)
        return email

    def clean_student_number(self):
        student_number = self.cleaned_data["student_number"].strip()
        if not student_number:
            return student_number
        if Student.objects.filter(student_number=student_number).exists():
            raise forms.ValidationError(
                "An account with this student number already exists."
            )
        return student_number

    def clean_company_name(self):
        company_name = self.cleaned_data["company_name"].strip()
        if Organization.objects.filter(name__iexact=company_name).exists():
            raise forms.ValidationError(
                "An organization with this name already exists. "
                "Contact a coordinator to verify and link your account."
            )
        return company_name

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        account_type = cleaned_data.get("account_type")
        if account_type == "student":
            for field in ("school", "student_number", "program", "cohort"):
                if not cleaned_data.get(field):
                    self.add_error(field, "This field is required for student accounts.")
        elif account_type == "recruiter":
            for field in ("company_name", "company_address"):
                if not cleaned_data.get(field, "").strip():
                    self.add_error(field, "This field is required for company accounts.")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "Passwords do not match.")
        if password and len(password) < 8:
            self.add_error("password", "Password must be at least 8 characters.")
        return cleaned_data


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = SignupForm(
        request.POST or None,
        initial={"account_type": request.GET.get("account_type", "student")},
    )
    if request.method == "POST" and form.is_valid():
        full_name = form.cleaned_data["full_name"].strip()
        email = form.cleaned_data["email"]
        name_parts = full_name.split(None, 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""
        if form.cleaned_data["account_type"] == "recruiter":
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=form.cleaned_data["password"],
                    first_name=first_name,
                    last_name=last_name,
                )
                profile = user.profile
                profile.role = Profile.Role.RECRUITER
                profile.save(update_fields=["role", "updated_at"])
                organization = Organization.objects.create(
                    name=form.cleaned_data["company_name"].strip(),
                    contact_name=full_name,
                    address=form.cleaned_data["company_address"].strip(),
                    contact_email=email,
                    contact_phone=form.cleaned_data["company_phone"].strip(),
                    industry=form.cleaned_data["company_industry"].strip(),
                    website=form.cleaned_data["company_website"],
                    created_by=user,
                )
                OrganizationMembership.objects.create(
                    organization=organization,
                    profile=profile,
                )
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(
                request,
                f"Your organization account is ready. Your login code is "
                f"{organization.activation_code}.",
            )
            return redirect("recruiter_dashboard")
        else:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=form.cleaned_data["password"],
                    first_name=first_name,
                    last_name=last_name,
                )
                Student.objects.create(
                    profile=user.profile,
                    school=form.cleaned_data["school"].strip(),
                    student_number=form.cleaned_data["student_number"],
                    program=form.cleaned_data["program"].strip(),
                    cohort=form.cleaned_data["cohort"].strip(),
                )
            login(
                request,
                user,
                backend="django.contrib.auth.backends.ModelBackend",
            )
            return redirect("student_dashboard")

    return render(request, "registration/signup.html", {"form": form})


def recruiter_activate(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = RecruiterActivationForm()
    if request.method == "POST":
        user, form = activate_recruiter_invite(request.POST)
        if user:
            organization = user.profile.organization_memberships.select_related(
                "organization"
            ).get().organization
            login(
                request,
                user,
                backend="django.contrib.auth.backends.ModelBackend",
            )
            messages.success(
                request,
                "Your recruiter account is active. Your organization login code is "
                f"{organization.activation_code}.",
            )
            return redirect("recruiter_dashboard")

    return render(
        request,
        "registration/recruiter_activate.html",
        {"form": form},
    )


def _is_coordinator(user):
    return user.is_superuser or Profile.objects.filter(
        user=user,
        role=Profile.Role.COORDINATOR,
    ).exists()


def _is_recruiter(user):
    return Profile.objects.filter(
        user=user,
        role=Profile.Role.RECRUITER,
    ).exists()


def _recruiter_organization_ids(user):
    return OrganizationMembership.objects.filter(
        profile__user=user,
        profile__role=Profile.Role.RECRUITER,
    ).values_list("organization_id", flat=True)


def _recruiter_organizations(user):
    return Organization.objects.filter(
        memberships__profile__user=user,
        memberships__profile__role=Profile.Role.RECRUITER,
    ).distinct()


def _recruiter_account_organization(user):
    organizations = list(_recruiter_organizations(user).order_by("pk")[:2])
    return organizations[0] if len(organizations) == 1 else None


def _close_expired_opportunities():
    now = timezone.now()
    Opportunity.objects.filter(
        status__in=[Opportunity.Status.OPEN, Opportunity.Status.HIDDEN],
        closes_at__lte=now,
    ).update(status=Opportunity.Status.CLOSED, updated_at=now)


def _available_opportunities():
    _close_expired_opportunities()
    return Opportunity.objects.filter(
        status=Opportunity.Status.OPEN,
        is_archived=False,
    ).filter(
        Q(closes_at__isnull=True) | Q(closes_at__gt=timezone.now())
    ).annotate(
        accepted_count=Count(
            "applications",
            filter=Q(applications__status=Application.Status.ACCEPTED),
        )
    ).filter(accepted_count__lt=F("slots"))


def _update_application_status(
    application_id,
    status,
    changed_by,
    note="",
    acceptance_letter="",
    decision_letter_file=None,
    placement_start_date=None,
    placement_end_date=None,
    placement_status=None,
):
    with transaction.atomic():
        application = get_object_or_404(
            Application.objects.select_for_update(),
            pk=application_id,
        )
        opportunity = Opportunity.objects.select_for_update().get(
            pk=application.opportunity_id
        )
        old_status = application.status
        terminal_statuses = {
            Application.Status.ACCEPTED,
            Application.Status.REJECTED,
            Application.Status.WITHDRAWN,
        }
        if old_status in terminal_statuses and status != old_status:
            raise ValidationError("This application already has a final decision.")
        if (
            status == Application.Status.ACCEPTED
            and old_status != Application.Status.ACCEPTED
        ):
            accepted_count = Application.objects.filter(
                opportunity=opportunity,
                status=Application.Status.ACCEPTED,
            ).exclude(pk=application.pk).count()
            if accepted_count >= opportunity.slots:
                raise ValidationError("All internship slots have been filled.")

        application.status = status
        application.rejection_reason = (
            note.strip() if status == Application.Status.REJECTED else ""
        )
        application.acceptance_letter = (
            acceptance_letter.strip()
            if status == Application.Status.ACCEPTED
            else ""
        )
        update_fields = [
            "status",
            "rejection_reason",
            "acceptance_letter",
            "updated_at",
        ]
        if decision_letter_file:
            application.decision_letter_file = decision_letter_file
            update_fields.append("decision_letter_file")
        application.save(update_fields=update_fields)

        if old_status != status:
            ApplicationStatusHistory.objects.create(
                application=application,
                old_status=old_status,
                new_status=status,
                changed_by=changed_by,
                note=application.rejection_reason or application.acceptance_letter,
            )
        if status == Application.Status.ACCEPTED:
            placement, _ = Placement.objects.get_or_create(application=application)
            if placement_status:
                placement.start_date = placement_start_date
                placement.end_date = placement_end_date
                placement.status = placement_status
                placement.save(
                    update_fields=[
                        "start_date",
                        "end_date",
                        "status",
                        "updated_at",
                    ]
                )
            accepted_count = Application.objects.filter(
                opportunity=opportunity,
                status=Application.Status.ACCEPTED,
            ).count()
            if accepted_count >= opportunity.slots:
                opportunity.status = Opportunity.Status.CLOSED
                opportunity.save(update_fields=["status", "updated_at"])

        if old_status != status:
            display_status = application.get_status_display()
            body = f"Your application for {opportunity.title} is now {display_status.lower()}."
            if application.rejection_reason:
                body = f"{body} Reason: {application.rejection_reason}"
            if application.acceptance_letter:
                body = f"{body} View the acceptance letter in My Applications."
            if application.decision_letter_file:
                body = f"{body} A signed decision letter is available to download there."
            Notification.objects.create(
                recipient=application.student.profile,
                title=f"Application {display_status.lower()}",
                body=body,
            )
        return application


def _verified_student_or_redirect(request):
    if _is_coordinator(request.user):
        return None, redirect("coordinator_dashboard")
    if _is_recruiter(request.user):
        return None, redirect("recruiter_dashboard")

    student = Student.objects.filter(profile__user=request.user).first()
    if not student or student.verification_status != Student.VerificationStatus.VERIFIED:
        return None, redirect("student_verification")
    return student, None


@login_required
@require_POST
def portal_logout(request):
    if request.user.is_superuser:
        destination = "admin_login"
    elif _is_coordinator(request.user):
        destination = "coordinator_login"
    elif _is_recruiter(request.user):
        destination = "recruiter_login"
    else:
        destination = "login"
    auth_logout(request)
    return redirect(destination)


@login_required
def student_verification(request):
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")
    if _is_recruiter(request.user):
        return redirect("recruiter_dashboard")

    student = Student.objects.filter(profile__user=request.user).first()
    if student and student.verification_status == Student.VerificationStatus.VERIFIED:
        return redirect("dashboard")

    return render(
        request,
        "registration/student_verification.html",
        {"student": student},
    )


@login_required
def coordinator_students(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    students = Student.objects.filter(
        verification_status=Student.VerificationStatus.PENDING
    ).select_related("profile__user").order_by("created_at")
    return render(
        request,
        "tracker/coordinator_students.html",
        {
            "students": students,
            "pending_student_count": students.count(),
            "school_change_documents": Document.objects.filter(
                document_type=Document.Type.SCHOOL_CHANGE_PROOF
            ).select_related("owner__user", "owner__student"),
        },
    )


@login_required
def coordinator_student_directory(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    page_obj, query_string = paginate(request, filtered_students(request.GET))
    return render(
        request,
        "tracker/coordinator_student_directory.html",
        {
            "students": page_obj,
            "page_obj": page_obj,
            "query_string": query_string,
            "status_choices": Student.VerificationStatus.choices,
            "filters": {
                "q": request.GET.get("q", "").strip(),
                "status": request.GET.get("status", "").strip(),
            },
        },
    )


@login_required
@require_POST
def review_student(request, student_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    with transaction.atomic():
        student = get_object_or_404(
            Student.objects.select_for_update().select_related("profile__user"),
            pk=student_id,
            verification_status=Student.VerificationStatus.PENDING,
        )
        action = request.POST.get("action")
        if action not in {"approve", "reject"}:
            messages.error(request, "Choose approve or reject to review this student.")
            return redirect("coordinator_students")

        approved = action == "approve"
        student.verification_status = (
            Student.VerificationStatus.VERIFIED
            if approved
            else Student.VerificationStatus.REJECTED
        )
        student.reviewed_by = request.user
        student.reviewed_at = timezone.now()
        if approved and not student.system_code:
            student.system_code = student.generate_system_code()

        if approved:
            notification_title = "Student account approved"
            notification_body = (
                f"Your student account has been approved. Your system login code is "
                f"{student.system_code}. You can sign in with this code or your email "
                "address and your existing password."
            )
        else:
            notification_title = "Student account review update"
            notification_body = (
                "Your student details were not approved. Please contact your school "
                "coordinator for help."
            )

        student.save(
            update_fields=[
                "verification_status",
                "system_code",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )
        Notification.objects.create(
            recipient=student.profile,
            title=notification_title,
            body=notification_body,
        )
    messages.success(
        request,
        f"{student.profile.user.get_full_name() or student.profile.user.email} "
        f"was {student.get_verification_status_display().lower()}.",
    )
    return redirect("coordinator_students")


@login_required
def dashboard(request):
    if request.user.is_superuser:
        return redirect("admin_dashboard")
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")
    if _is_recruiter(request.user):
        return redirect("recruiter_dashboard")
    return redirect("student_dashboard")


@login_required
def student_dashboard(request):
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")
    if _is_recruiter(request.user):
        return redirect("recruiter_dashboard")

    profile, _ = Profile.objects.get_or_create(user=request.user)
    student = Student.objects.filter(profile=profile).first()
    if not student:
        return redirect("student_verification")

    notifications = student.profile.notifications.all()
    active_notification = notifications.filter(
        read_at__isnull=True
    ).first()

    applications = (
        Application.objects.filter(student=student)
        .select_related("opportunity__organization")
    )
    placements = Placement.objects.filter(
        application__student=student
    ).select_related("application__opportunity__organization")
    reports = ProgressReport.objects.filter(
        placement__application__student=student
    )

    available_opportunities = _available_opportunities()
    open_opportunities = (
        available_opportunities.select_related("organization").order_by("title")
        if student.verification_status == Student.VerificationStatus.VERIFIED
        else Opportunity.objects.none()
    )
    applied_opportunity_ids = set(
        applications.values_list("opportunity_id", flat=True)
    )

    context = {
        "student": student,
        "active_notification": active_notification,
        "notifications": notifications,
        "unread_notification_count": notifications.filter(
            read_at__isnull=True
        ).count(),
        "open_opportunity_count": available_opportunities.count(),
        "open_opportunities": open_opportunities,
        "applied_opportunity_ids": applied_opportunity_ids,
        "application_count": applications.count(),
        "placement_count": placements.count(),
        "progress_report_count": reports.count(),
        "applications": applications[:5],
        "placements": placements[:5],
    }
    context["pending_application_count"] = applications.filter(
        status__in=[
            Application.Status.SUBMITTED,
            Application.Status.UNDER_REVIEW,
            Application.Status.SHORTLISTED,
        ]
    ).count()

    return render(request, "tracker/dashboard.html", context)


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")

    profile = Profile.objects.filter(user=request.user).first()
    if not profile or not Student.objects.filter(profile=profile).exists():
        return redirect("student_verification")

    notification = get_object_or_404(
        Notification,
        pk=notification_id,
        recipient=profile,
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return redirect(f"{reverse('student_dashboard')}#notification-panel")


@login_required
@require_POST
def mark_all_notifications_read(request):
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")

    profile = Profile.objects.filter(user=request.user).first()
    if not profile or not Student.objects.filter(profile=profile).exists():
        return redirect("student_verification")

    profile.notifications.filter(read_at__isnull=True).update(
        read_at=timezone.now()
    )
    return redirect(f"{reverse('student_dashboard')}#notification-panel")


@login_required
def student_settings(request):
    if _is_coordinator(request.user):
        return redirect("coordinator_dashboard")

    student = Student.objects.filter(profile__user=request.user).first()
    if not student:
        return redirect("student_verification")

    form = StudentProfileSettingsForm(
        request.POST or None,
        request.FILES or None,
        instance=student,
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            student = form.save()
            supporting_document = form.cleaned_data.get("supporting_document")
            if supporting_document:
                Document.objects.create(
                    owner=student.profile,
                    document_type=Document.Type.SCHOOL_CHANGE_PROOF,
                    file=supporting_document,
                )
        messages.success(
            request,
            "Your student details have been updated. Your verification status is unchanged.",
        )
        return redirect("student_settings")

    return render(
        request,
        "tracker/student_settings.html",
        {"student": student, "form": form},
    )


@login_required
def download_student_document(request, document_id):
    document = get_object_or_404(
        Document.objects.select_related("owner__user"),
        pk=document_id,
        document_type=Document.Type.SCHOOL_CHANGE_PROOF,
    )
    if (
        document.owner.user_id != request.user.pk
        and not _is_coordinator(request.user)
    ):
        return HttpResponseForbidden()

    return FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.file.name.rsplit("/", 1)[-1],
    )


@login_required
@require_GET
def download_application_document(request, application_id, document_type):
    application = get_object_or_404(
        Application.objects.select_related(
            "student__profile__user",
            "opportunity__organization",
        ),
        pk=application_id,
    )
    is_student = application.student.profile.user_id == request.user.pk
    is_recruiter = application.opportunity.organization.memberships.filter(
        profile__user=request.user,
        profile__role=Profile.Role.RECRUITER,
    ).exists()
    if not (is_student or _is_coordinator(request.user) or is_recruiter):
        return HttpResponseForbidden()

    documents = {
        "cover-letter": application.cover_letter_file,
        "recommendation-letter": application.recommendation_letter,
        "decision-letter": application.decision_letter_file,
    }
    document = documents.get(document_type)
    if not document or not document.name:
        raise Http404

    return FileResponse(
        document.open("rb"),
        as_attachment=True,
        filename=document.name.rsplit("/", 1)[-1],
    )


@login_required
def coordinator_dashboard(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    applications = Application.objects.select_related(
        "student__profile__user",
        "opportunity__organization",
        "placement",
    )
    placements = Placement.objects.select_related(
        "application__student__profile__user",
        "application__opportunity__organization",
    )
    pending_student_count = Student.objects.filter(
        verification_status=Student.VerificationStatus.PENDING
    ).count()
    pending_application_count = applications.filter(
        status__in=[
            Application.Status.SUBMITTED,
            Application.Status.UNDER_REVIEW,
            Application.Status.SHORTLISTED,
        ]
    ).count()
    pending_report_count = ProgressReport.objects.filter(
        status=ProgressReport.Status.SUBMITTED
    ).count()
    pending_opportunity_count = Opportunity.objects.filter(
        status=Opportunity.Status.PENDING,
        is_archived=False,
    ).count()
    organization_count = Organization.objects.count()
    application_count = applications.count()
    placement_count = placements.filter(
        status__in=[Placement.Status.UPCOMING, Placement.Status.ACTIVE]
    ).count()
    open_opportunity_count = _available_opportunities().count()
    document_count = Document.objects.filter(
        document_type=Document.Type.SCHOOL_CHANGE_PROOF
    ).count()
    context = {
        "pending_student_count": pending_student_count,
        "pending_application_count": pending_application_count,
        "pending_report_count": pending_report_count,
        "pending_opportunity_count": pending_opportunity_count,
        "organization_count": organization_count,
        "application_count": application_count,
        "active_placement_count": placement_count,
        "open_opportunity_count": open_opportunity_count,
        "school_change_document_count": document_count,
        "applications": applications[:5],
    }

    return render(request, "tracker/coordinator_dashboard.html", context)


def _recruiter_application_queryset(user):
    return Application.objects.filter(
        opportunity__organization__memberships__profile__user=user,
        opportunity__organization__memberships__profile__role=Profile.Role.RECRUITER,
    ).select_related(
        "student__profile__user",
        "opportunity__organization",
        "placement",
    ).distinct()


@login_required
def recruiter_dashboard(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()

    memberships = OrganizationMembership.objects.filter(
        profile=request.user.profile
    ).select_related("organization")
    if not memberships.exists():
        return HttpResponseForbidden()
    organization_ids = memberships.values_list("organization_id", flat=True)
    opportunities = Opportunity.objects.filter(
        organization_id__in=organization_ids,
        is_archived=False,
    ).select_related("organization").annotate(
        application_count=Count("applications"),
        accepted_count=Count(
            "applications",
            filter=Q(applications__status=Application.Status.ACCEPTED),
        ),
    )
    applications = _recruiter_application_queryset(request.user)
    context = {
        "organizations": [item.organization for item in memberships],
        "opportunities": opportunities,
        "recent_applications": applications[:6],
        "opportunity_count": opportunities.count(),
        "open_opportunity_count": _available_opportunities().filter(
            organization_id__in=organization_ids
        ).count(),
        "application_count": applications.count(),
        "pending_application_count": applications.filter(
            status__in=[
                Application.Status.SUBMITTED,
                Application.Status.UNDER_REVIEW,
                Application.Status.SHORTLISTED,
            ]
        ).count(),
        "accepted_application_count": applications.filter(
            status=Application.Status.ACCEPTED
        ).count(),
        "pending_question_count": InternshipQuestion.objects.filter(
            opportunity__organization_id__in=organization_ids,
            answered_at__isnull=True,
        ).count(),
        "pending_request_count": InternshipRequest.objects.filter(
            organization_id__in=organization_ids,
            status=InternshipRequest.Status.PENDING,
        ).count(),
    }
    return render(request, "tracker/recruiter_dashboard.html", context)


@login_required
def recruiter_settings(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()

    memberships = OrganizationMembership.objects.filter(
        profile=request.user.profile,
        profile__role=Profile.Role.RECRUITER,
    ).select_related("organization").order_by("organization__name")
    if not memberships.exists():
        return HttpResponseForbidden()

    return render(
        request,
        "tracker/recruiter_settings.html",
        {
            "organizations": [
                membership.organization for membership in memberships
            ],
        },
    )


@login_required
def recruiter_create_opportunity(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organization = _recruiter_account_organization(request.user)
    if organization is None:
        return HttpResponseForbidden()

    form = RecruiterOpportunityForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        opportunity = form.save(commit=False)
        opportunity.organization = organization
        opportunity.status = Opportunity.Status.PENDING
        opportunity.created_by = request.user
        opportunity.reviewed_by = None
        opportunity.reviewed_at = None
        opportunity.rejection_reason = ""
        opportunity.save()
        messages.success(
            request,
            "Your internship listing was submitted for coordinator approval.",
        )
        return redirect("recruiter_opportunities")

    return render(
        request,
        "tracker/recruiter_opportunity_form.html",
        {
            "form": form,
            "form_title": "Create internship listing",
            "submit_label": "Submit for approval",
        },
    )


@login_required
def recruiter_edit_opportunity(request, opportunity_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organization = _recruiter_account_organization(request.user)
    if organization is None:
        return HttpResponseForbidden()
    opportunity = get_object_or_404(
        Opportunity.objects.filter(organization=organization),
        pk=opportunity_id,
    )
    _close_expired_opportunities()
    form = RecruiterOpportunityForm(
        request.POST if request.method == "POST" else None,
        instance=opportunity,
    )
    if request.method == "POST" and form.is_valid():
        opportunity = form.save(commit=False)
        opportunity.status = Opportunity.Status.PENDING
        opportunity.reviewed_by = None
        opportunity.reviewed_at = None
        opportunity.rejection_reason = ""
        opportunity.save()
        messages.success(
            request,
            "Your changes were submitted for coordinator approval.",
        )
        return redirect("recruiter_opportunities")

    return render(
        request,
        "tracker/recruiter_opportunity_form.html",
        {
            "form": form,
            "form_title": "Edit internship listing",
            "submit_label": "Resubmit for approval",
            "opportunity": opportunity,
        },
    )


@login_required
@require_POST
def recruiter_archive_opportunity(request, opportunity_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return HttpResponseForbidden()
    opportunity = get_object_or_404(
        Opportunity.objects.filter(organization__in=organizations),
        pk=opportunity_id,
    )
    if opportunity.is_archived:
        messages.info(request, "This internship position is already archived.")
    else:
        opportunity.is_archived = True
        opportunity.save(update_fields=["is_archived", "updated_at"])
        messages.success(
            request,
            "The position was archived. It is no longer available to students; "
            "existing applications and their review history have been preserved.",
        )
    return redirect("recruiter_opportunities")


@login_required
@require_POST
def recruiter_restore_opportunity(request, opportunity_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return HttpResponseForbidden()
    opportunity = get_object_or_404(
        Opportunity.objects.filter(organization__in=organizations),
        pk=opportunity_id,
    )
    if not opportunity.is_archived:
        messages.info(request, "This internship position is not archived.")
    else:
        opportunity.is_archived = False
        opportunity.save(update_fields=["is_archived", "updated_at"])
        messages.success(
            request,
            "The position was restored to your active listings. Its current "
            "publication status is unchanged.",
        )
    return redirect("recruiter_opportunities")


@login_required
def recruiter_opportunities(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    _close_expired_opportunities()
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return HttpResponseForbidden()
    opportunities = Opportunity.objects.filter(
        organization__in=organizations
    ).select_related("organization").order_by("organization__name", "title")
    opportunities = opportunities.annotate(
        application_count=Count("applications"),
        accepted_count=Count(
            "applications",
            filter=Q(applications__status=Application.Status.ACCEPTED),
        ),
    )
    current_opportunities = opportunities.filter(is_archived=False)
    archived_opportunities = opportunities.filter(is_archived=True)
    return render(
        request,
        "tracker/recruiter_opportunities.html",
        {
            "current_opportunities": current_opportunities,
            "archived_opportunities": archived_opportunities,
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
        },
    )


@login_required
def recruiter_applications(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    applications = _recruiter_application_queryset(request.user)
    status = request.GET.get("status", "")
    valid_statuses = {value for value, _ in Application.Status.choices}
    if status in valid_statuses:
        applications = applications.filter(status=status)
    else:
        status = ""
    selected_internship = request.GET.get("internship", "")
    allowed_opportunity_ids = set(
        Opportunity.objects.filter(
            organization__memberships__profile=request.user.profile,
            organization__memberships__profile__role=Profile.Role.RECRUITER,
        ).values_list("id", flat=True)
    )
    if selected_internship.isdigit() and int(selected_internship) in allowed_opportunity_ids:
        applications = applications.filter(opportunity_id=int(selected_internship))
    else:
        selected_internship = ""
    opportunities = Opportunity.objects.filter(
        organization__memberships__profile=request.user.profile,
        organization__memberships__profile__role=Profile.Role.RECRUITER,
    ).distinct()
    return render(
        request,
        "tracker/recruiter_applications.html",
        {
            "applications": applications,
            "opportunities": opportunities,
            "status_choices": Application.Status.choices,
            "placement_status_choices": Placement.Status.choices,
            "selected_status": status,
            "selected_internship": selected_internship,
        },
    )


@login_required
@require_POST
def recruiter_review_application(request, application_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    application = get_object_or_404(
        _recruiter_application_queryset(request.user),
        pk=application_id,
    )
    form = RecruiterApplicationReviewForm(request.POST, request.FILES)
    if not form.is_valid():
        errors = (
            form.errors.get("rejection_reason")
            or form.errors.get("acceptance_letter")
            or form.errors.get("decision_letter_file")
            or form.errors.get("placement_end_date")
            or form.errors.get("placement_start_date")
            or form.errors.get("status")
        )
        messages.error(
            request,
            errors[0] if errors else "Choose a valid decision and letter details.",
        )
        return redirect("recruiter_applications")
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
        messages.error(request, error.messages[0])
        return redirect("recruiter_applications")
    messages.success(
        request,
        f"{updated_application.student.profile.user.get_full_name() or updated_application.student.profile.user.email}: "
        f"{updated_application.get_status_display().lower()}.",
    )
    return redirect("recruiter_applications")


@login_required
@require_POST
def recruiter_edit_placement(request, placement_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    accepted_applications = _recruiter_application_queryset(request.user).filter(
        status=Application.Status.ACCEPTED,
    )
    placement = get_object_or_404(
        Placement.objects.filter(application__in=accepted_applications),
        pk=placement_id,
    )
    form = RecruiterPlacementForm(request.POST, instance=placement)
    if form.is_valid():
        form.save()
        messages.success(request, "Placement dates and status updated.")
    else:
        messages.error(request, form.errors.as_text())
    return redirect("recruiter_applications")


def _recruiter_questions_queryset(user):
    return InternshipQuestion.objects.filter(
        opportunity__organization__memberships__profile__user=user,
        opportunity__organization__memberships__profile__role=Profile.Role.RECRUITER,
    ).select_related(
        "opportunity__organization",
        "student__profile__user",
    ).distinct()


@login_required
def recruiter_questions(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return HttpResponseForbidden()

    questions = _recruiter_questions_queryset(request.user)
    question_rows = [
        {
            "question": question,
            "form": InternshipQuestionAnswerForm(
                initial={"answer": question.answer}
            ),
        }
        for question in questions
    ]
    return render(
        request,
        "tracker/recruiter_questions.html",
        {
            "question_rows": question_rows,
            "pending_question_count": questions.filter(
                answered_at__isnull=True
            ).count(),
            "pending_request_count": InternshipRequest.objects.filter(
                organization__in=organizations,
                status=InternshipRequest.Status.PENDING,
            ).count(),
        },
    )


@login_required
@require_POST
def recruiter_answer_question(request, question_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    question = get_object_or_404(
        _recruiter_questions_queryset(request.user),
        pk=question_id,
    )
    form = InternshipQuestionAnswerForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect("recruiter_questions")

    question.answer = form.cleaned_data["answer"]
    question.answered_by = request.user
    question.answered_at = timezone.now()
    question.save(
        update_fields=["answer", "answered_by", "answered_at"]
    )
    Notification.objects.create(
        recipient=question.student.profile,
        title="Your internship question was answered",
        body=f"A recruiter answered your question about {question.opportunity.title}.",
    )
    messages.success(request, "Your answer was published.")
    return redirect("recruiter_questions")


@login_required
def recruiter_requests(request):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organizations = _recruiter_organizations(request.user)
    if not organizations.exists():
        return HttpResponseForbidden()

    requests = InternshipRequest.objects.filter(
        organization__in=organizations
    ).select_related(
        "organization",
        "student__profile__user",
        "invited_opportunity",
    )
    request_rows = []
    for internship_request in requests:
        form = None
        if internship_request.status == InternshipRequest.Status.PENDING:
            eligible_opportunities = (
                _available_opportunities()
                .filter(organization=internship_request.organization)
                .exclude(applications__student=internship_request.student)
                .distinct()
            )
            form = InternshipRequestResponseForm(
                opportunity_queryset=eligible_opportunities
            )
        request_rows.append(
            {
                "request": internship_request,
                "form": form,
            }
        )

    return render(
        request,
        "tracker/recruiter_requests.html",
        {
            "request_rows": request_rows,
            "pending_request_count": requests.filter(
                status=InternshipRequest.Status.PENDING
            ).count(),
            "pending_question_count": InternshipQuestion.objects.filter(
                opportunity__organization__in=organizations,
                answered_at__isnull=True,
            ).count(),
        },
    )


@login_required
@require_POST
def recruiter_respond_internship_request(request, request_id):
    if not _is_recruiter(request.user):
        return HttpResponseForbidden()
    organizations = _recruiter_organizations(request.user)
    internship_request = get_object_or_404(
        InternshipRequest.objects.filter(organization__in=organizations),
        pk=request_id,
        status=InternshipRequest.Status.PENDING,
    )
    eligible_opportunities = (
        _available_opportunities()
        .filter(organization=internship_request.organization)
        .exclude(applications__student=internship_request.student)
        .distinct()
    )
    form = InternshipRequestResponseForm(
        request.POST,
        opportunity_queryset=eligible_opportunities,
    )
    if not form.is_valid():
        messages.error(request, form.errors.as_text())
        return redirect("recruiter_requests")

    decision = form.cleaned_data["decision"]
    response_text = form.cleaned_data["response"]
    with transaction.atomic():
        internship_request = InternshipRequest.objects.select_for_update().get(
            pk=internship_request.pk
        )
        if internship_request.status != InternshipRequest.Status.PENDING:
            messages.error(request, "This request has already been answered.")
            return redirect("recruiter_requests")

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
                ).count()
                >= opportunity.slots
            ):
                messages.error(
                    request,
                    "That internship is no longer available for an invitation.",
                )
                return redirect("recruiter_requests")
            application, created = Application.objects.get_or_create(
                student=internship_request.student,
                opportunity=opportunity,
                defaults={"cover_letter": internship_request.message},
            )
            if not created:
                messages.error(
                    request,
                    "This student already has an application for that internship.",
                )
                return redirect("recruiter_requests")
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

    messages.success(request, "Your response was sent to the student.")
    return redirect("recruiter_requests")


@login_required
def admin_dashboard(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden()

    pending_application_statuses = [
        Application.Status.SUBMITTED,
        Application.Status.UNDER_REVIEW,
        Application.Status.SHORTLISTED,
    ]
    context = {
        "user_count": User.objects.count(),
        "superuser_count": User.objects.filter(is_superuser=True).count(),
        "coordinator_count": Profile.objects.filter(
            role=Profile.Role.COORDINATOR
        ).count(),
        "recruiter_count": Profile.objects.filter(
            role=Profile.Role.RECRUITER
        ).count(),
        "student_count": Student.objects.count(),
        "pending_student_count": Student.objects.filter(
            verification_status=Student.VerificationStatus.PENDING
        ).count(),
        "organization_count": Organization.objects.count(),
        "opportunity_count": Opportunity.objects.count(),
        "pending_opportunity_count": Opportunity.objects.filter(
            status=Opportunity.Status.PENDING,
            is_archived=False,
        ).count(),
        "open_opportunity_count": _available_opportunities().count(),
        "application_count": Application.objects.count(),
        "pending_application_count": Application.objects.filter(
            status__in=pending_application_statuses
        ).count(),
        "accepted_application_count": Application.objects.filter(
            status=Application.Status.ACCEPTED
        ).count(),
        "placement_count": Placement.objects.count(),
        "active_placement_count": Placement.objects.filter(
            status__in=[Placement.Status.UPCOMING, Placement.Status.ACTIVE]
        ).count(),
        "pending_report_count": ProgressReport.objects.filter(
            status=ProgressReport.Status.SUBMITTED
        ).count(),
    }
    return render(request, "tracker/admin_dashboard.html", context)


@login_required
def coordinator_organizations(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    form = OrganizationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        organization = form.save(commit=False)
        organization.created_by = request.user
        organization.save()
        messages.success(request, "Organization created.")
        return redirect("coordinator_organizations")

    context = {
        "form": form,
        "organizations": Organization.objects.prefetch_related(
            "memberships__profile__user"
        ).order_by("name"),
    }
    return render(request, "tracker/coordinator_organizations.html", context)


@login_required
def coordinator_edit_organization(request, organization_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    organization = get_object_or_404(Organization, pk=organization_id)
    form = OrganizationForm(request.POST or None, instance=organization)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Organization updated.")
        return redirect("coordinator_organizations")

    return render(
        request,
        "tracker/coordinator_manage_form.html",
        {
            "form": form,
            "form_title": "Edit organization",
            "submit_label": "Save organization",
            "cancel_url": "coordinator_organizations",
        },
    )


@login_required
def coordinator_opportunities(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    _close_expired_opportunities()
    form = OpportunityForm(request.POST or None)
    if (
        request.method == "POST"
        and form.is_valid()
        and form.cleaned_data["status"] == Opportunity.Status.REJECTED
    ):
        form.add_error(
            "status",
            "Use the review action to reject a recruiter-submitted listing with a reason.",
        )
    if request.method == "POST" and form.is_valid():
        opportunity = form.save(commit=False)
        opportunity.created_by = request.user
        opportunity.save()
        messages.success(request, "Internship opportunity created.")
        return redirect("coordinator_opportunities")

    context = {
        "form": form,
        "opportunities": Opportunity.objects.select_related(
            "organization"
        ).order_by("-created_at"),
        "pending_opportunities": Opportunity.objects.filter(
            status=Opportunity.Status.PENDING,
            is_archived=False,
        ).select_related("organization", "created_by"),
        "pending_opportunity_count": Opportunity.objects.filter(
            status=Opportunity.Status.PENDING,
            is_archived=False,
        ).count(),
    }
    return render(request, "tracker/coordinator_opportunities.html", context)


@login_required
def coordinator_edit_opportunity(request, opportunity_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    opportunity = get_object_or_404(Opportunity, pk=opportunity_id)
    form = OpportunityForm(request.POST or None, instance=opportunity)
    if request.method == "POST" and form.is_valid():
        requested_status = form.cleaned_data["status"]
        if requested_status == Opportunity.Status.REJECTED:
            form.add_error(
                "status",
                "Use the review action to reject a recruiter-submitted listing with a reason.",
            )
        elif (
            opportunity.status == Opportunity.Status.PENDING
            and requested_status != Opportunity.Status.PENDING
        ):
            form.add_error(
                "status",
                "Use the review queue to approve or reject a pending listing.",
            )
        else:
            form.save()
            messages.success(request, "Internship opportunity updated.")
            return redirect("coordinator_opportunities")

    return render(
        request,
        "tracker/coordinator_manage_form.html",
        {
            "form": form,
            "form_title": "Edit internship opportunity",
            "submit_label": "Save opportunity",
            "cancel_url": "coordinator_opportunities",
        },
    )


@login_required
@require_POST
def coordinator_delete_opportunity(request, opportunity_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    try:
        with transaction.atomic():
            opportunity = get_object_or_404(
                Opportunity.objects.select_for_update(),
                pk=opportunity_id,
            )
            has_student_activity = (
                opportunity.applications.exists()
                or opportunity.questions.exists()
                or opportunity.internship_request_invitations.exists()
            )
            if has_student_activity:
                deleted = False
            else:
                opportunity.delete()
                deleted = True
    except ProtectedError:
        deleted = False

    if deleted:
        messages.success(request, "Internship listing deleted.")
    else:
        messages.error(
            request,
            "This listing has student activity and cannot be deleted. Hide it instead.",
        )
    return redirect("coordinator_opportunities")


@login_required
@require_POST
def coordinator_hide_opportunity(request, opportunity_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    opportunity = get_object_or_404(Opportunity, pk=opportunity_id)
    if opportunity.status != Opportunity.Status.OPEN:
        messages.error(request, "Only published listings can be hidden.")
    else:
        opportunity.status = Opportunity.Status.HIDDEN
        opportunity.save(update_fields=["status", "updated_at"])
        messages.success(request, "Internship listing hidden from students.")
    return redirect("coordinator_opportunities")


@login_required
@require_POST
def coordinator_unhide_opportunity(request, opportunity_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    with transaction.atomic():
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update(),
            pk=opportunity_id,
        )
        if opportunity.status != Opportunity.Status.HIDDEN:
            messages.error(request, "Only hidden listings can be unhidden.")
        elif opportunity.closes_at and opportunity.closes_at <= timezone.now():
            opportunity.status = Opportunity.Status.CLOSED
            opportunity.save(update_fields=["status", "updated_at"])
            messages.error(request, "This listing's closing date has passed.")
        elif opportunity.applications.filter(
            status=Application.Status.ACCEPTED
        ).count() >= opportunity.slots:
            opportunity.status = Opportunity.Status.CLOSED
            opportunity.save(update_fields=["status", "updated_at"])
            messages.error(request, "All internship slots have been filled.")
        else:
            opportunity.status = Opportunity.Status.OPEN
            opportunity.save(update_fields=["status", "updated_at"])
            messages.success(request, "Internship listing is visible to students.")
    return redirect("coordinator_opportunities")


@login_required
@require_POST
def coordinator_review_opportunity(request, opportunity_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    opportunity = get_object_or_404(
        Opportunity,
        pk=opportunity_id,
        status=Opportunity.Status.PENDING,
        is_archived=False,
    )
    form = OpportunityReviewForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            form.errors.get("rejection_reason", ["Choose a valid decision."])[0],
        )
        return redirect("coordinator_opportunities")

    decision = form.cleaned_data["decision"]
    if (
        decision == Opportunity.Status.OPEN
        and opportunity.closes_at
        and opportunity.closes_at <= timezone.now()
    ):
        messages.error(request, "This listing's closing date has passed.")
        return redirect("coordinator_opportunities")

    opportunity.status = decision
    opportunity.rejection_reason = (
        form.cleaned_data["rejection_reason"].strip()
        if decision == Opportunity.Status.REJECTED
        else ""
    )
    opportunity.reviewed_by = request.user
    opportunity.reviewed_at = timezone.now()
    opportunity.save(
        update_fields=[
            "status",
            "rejection_reason",
            "reviewed_by",
            "reviewed_at",
            "updated_at",
        ]
    )
    display_status = opportunity.get_status_display()
    messages.success(request, f"Internship listing {display_status.lower()}.")
    return redirect("coordinator_opportunities")


@login_required
def coordinator_applications(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    applications = filtered_applications(request.GET).prefetch_related(
        "status_history__changed_by"
    )
    page_obj, query_string = paginate(request, applications)
    return render(
        request,
        "tracker/coordinator_applications.html",
        {
            "applications": page_obj,
            "page_obj": page_obj,
            "query_string": query_string,
            "status_choices": Application.Status.choices,
            "filters": {
                "q": request.GET.get("q", "").strip(),
                "status": request.GET.get("status", "").strip(),
            },
        },
    )


@login_required
@require_POST
def coordinator_review_application(request, application_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    application = get_object_or_404(Application, pk=application_id)
    form = ApplicationReviewForm(request.POST, instance=application)
    if not form.is_valid():
        status_errors = form.errors.get("rejection_reason") or form.errors.get("status")
        messages.error(
            request,
            status_errors[0] if status_errors else "Choose a valid application status.",
        )
        return redirect("coordinator_applications")

    try:
        application = _update_application_status(
            application.pk,
            form.cleaned_data["status"],
            request.user,
            form.cleaned_data.get("rejection_reason", ""),
        )
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("coordinator_applications")
    messages.success(
        request,
        f"Application status updated to {application.get_status_display()}.",
    )
    return redirect("coordinator_applications")


@login_required
def coordinator_placements(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    eligible_applications = Application.objects.filter(
        status=Application.Status.ACCEPTED,
        placement__isnull=True,
    ).select_related("student__profile__user", "opportunity__organization")
    form = PlacementForm(
        request.POST or None,
        application_queryset=eligible_applications,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Placement created.")
        return redirect("coordinator_placements")

    placements, query_string = paginate(
        request,
        Placement.objects.select_related(
            "application__student__profile__user",
            "application__opportunity__organization",
        ),
    )
    return render(
        request,
        "tracker/coordinator_placements.html",
        {
            "form": form,
            "placements": placements,
            "page_obj": placements,
            "query_string": query_string,
            "can_create_placement": eligible_applications.exists(),
        },
    )


@login_required
def coordinator_edit_placement(request, placement_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    placement = get_object_or_404(
        Placement.objects.select_related("application"),
        pk=placement_id,
    )
    eligible_applications = Application.objects.filter(
        Q(placement__isnull=True) | Q(placement=placement),
        status=Application.Status.ACCEPTED,
    )
    form = PlacementForm(
        request.POST or None,
        instance=placement,
        application_queryset=eligible_applications,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Placement updated.")
        return redirect("coordinator_placements")

    return render(
        request,
        "tracker/coordinator_manage_form.html",
        {
            "form": form,
            "form_title": "Edit placement",
            "submit_label": "Save placement",
            "cancel_url": "coordinator_placements",
        },
    )


@login_required
def coordinator_reports(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    reports, query_string = paginate(
        request,
        ProgressReport.objects.select_related(
            "placement__application__student__profile__user",
            "placement__application__opportunity",
        ),
    )
    return render(
        request,
        "tracker/coordinator_reports.html",
        {"reports": reports, "page_obj": reports, "query_string": query_string},
    )


@login_required
def coordinator_analytics(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    applications = Application.objects.all()
    opportunities = _available_opportunities()
    context = {
        "student_count": Student.objects.count(),
        "verified_student_count": Student.objects.filter(
            verification_status=Student.VerificationStatus.VERIFIED
        ).count(),
        "pending_student_count": Student.objects.filter(
            verification_status=Student.VerificationStatus.PENDING
        ).count(),
        "organization_count": Organization.objects.count(),
        "open_opportunity_count": opportunities.count(),
        "application_count": applications.count(),
        "submitted_application_count": applications.filter(
            status=Application.Status.SUBMITTED
        ).count(),
        "review_application_count": applications.filter(
            status=Application.Status.UNDER_REVIEW
        ).count(),
        "accepted_application_count": applications.filter(
            status=Application.Status.ACCEPTED
        ).count(),
        "placement_count": Placement.objects.count(),
        "active_placement_count": Placement.objects.filter(
            status__in=[Placement.Status.UPCOMING, Placement.Status.ACTIVE]
        ).count(),
        "progress_report_count": ProgressReport.objects.count(),
        "pending_report_count": ProgressReport.objects.filter(
            status=ProgressReport.Status.SUBMITTED
        ).count(),
    }
    return render(request, "tracker/coordinator_analytics.html", context)


@login_required
def coordinator_guidance(request):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()
    return render(request, "tracker/coordinator_guidance.html")


@login_required
@require_POST
def coordinator_review_report(request, report_id):
    if not _is_coordinator(request.user):
        return HttpResponseForbidden()

    report = get_object_or_404(
        ProgressReport,
        pk=report_id,
        status=ProgressReport.Status.SUBMITTED,
    )
    report.status = ProgressReport.Status.REVIEWED
    report.reviewed_at = timezone.now()
    report.save(update_fields=["status", "reviewed_at", "updated_at"])
    messages.success(request, "Progress report marked as reviewed.")
    return redirect("coordinator_reports")


@login_required
def student_opportunities(request):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    return render(
        request,
        "tracker/student_opportunities.html",
        _student_opportunities_context(student),
    )


def _student_opportunities_context(student, request_form=None):
    organizations = Organization.objects.filter(
        memberships__profile__role=Profile.Role.RECRUITER
    ).distinct().order_by("name")
    opportunities = _available_opportunities().select_related("organization")
    applied_opportunity_ids = set(
        Application.objects.filter(student=student).values_list(
            "opportunity_id",
            flat=True,
        )
    )
    request_count = InternshipRequest.objects.filter(
        student=student,
        created_at__gte=timezone.now() - timedelta(days=7),
    ).count()
    return {
        "opportunities": opportunities,
        "applied_opportunity_ids": applied_opportunity_ids,
        "request_form": request_form
        or InternshipRequestForm(organization_queryset=organizations),
        "internship_requests": InternshipRequest.objects.filter(
            student=student
        ).select_related("organization", "invited_opportunity"),
        "requests_remaining": max(0, 3 - request_count),
    }


@login_required
@require_POST
def student_request_internship(request):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    organizations = Organization.objects.filter(
        memberships__profile__role=Profile.Role.RECRUITER
    ).distinct().order_by("name")
    form = InternshipRequestForm(
        request.POST,
        organization_queryset=organizations,
    )
    if not form.is_valid():
        return render(
            request,
            "tracker/student_opportunities.html",
            _student_opportunities_context(student, request_form=form),
        )

    limit_reached = False
    with transaction.atomic():
        Student.objects.select_for_update().get(pk=student.pk)
        recent_request_count = InternshipRequest.objects.filter(
            student=student,
            created_at__gte=timezone.now() - timedelta(days=7),
        ).count()
        if recent_request_count >= 3:
            form.add_error(
                None,
                "You can send at most 3 internship requests every 7 days.",
            )
            limit_reached = True
        else:
            InternshipRequest.objects.create(
                student=student,
                organization=form.cleaned_data["organization"],
                message=form.cleaned_data["message"],
            )
    if limit_reached:
        return render(
            request,
            "tracker/student_opportunities.html",
            _student_opportunities_context(student, request_form=form),
        )
    messages.success(request, "Your internship request was sent to the organization.")
    return redirect("student_opportunities")


def _student_opportunity_detail_context(
    student,
    opportunity,
    application=None,
    form=None,
    question_form=None,
):
    if application is None:
        application = Application.objects.filter(
            student=student,
            opportunity=opportunity,
        ).first()
    return {
        "opportunity": opportunity,
        "application": application,
        "form": form or ApplicationForm(),
        "question_form": question_form or InternshipQuestionForm(),
        "questions": opportunity.questions.all(),
    }


@login_required
def student_opportunity_detail(request, opportunity_id):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    opportunity = get_object_or_404(
        _available_opportunities().select_related("organization"),
        pk=opportunity_id,
    )
    return render(
        request,
        "tracker/student_opportunity_detail.html",
        _student_opportunity_detail_context(student, opportunity),
    )


@login_required
@require_POST
def student_ask_question(request, opportunity_id):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    opportunity = get_object_or_404(
        _available_opportunities().select_related("organization"),
        pk=opportunity_id,
    )
    question_form = InternshipQuestionForm(request.POST)
    if not question_form.is_valid():
        return render(
            request,
            "tracker/student_opportunity_detail.html",
            _student_opportunity_detail_context(
                student,
                opportunity,
                question_form=question_form,
            ),
        )

    question = InternshipQuestion.objects.create(
        opportunity=opportunity,
        student=student,
        question=question_form.cleaned_data["question"],
    )
    messages.success(request, "Your question was sent to the recruiter.")
    return redirect("student_opportunity_detail", opportunity_id=opportunity.pk)


@login_required
@require_POST
def student_apply(request, opportunity_id):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    opportunity = get_object_or_404(
        _available_opportunities(),
        pk=opportunity_id,
    )
    form = ApplicationForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(
            request,
            "tracker/student_opportunity_detail.html",
            _student_opportunity_detail_context(
                student,
                opportunity,
                form=form,
            ),
        )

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
    if created:
        messages.success(
            request,
            f"Your application for {opportunity.title} was submitted successfully. "
            "The coordinator and recruiter for this internship can now review "
            "your application and attached documents. Visit My Applications to "
            "follow its status.",
        )
    else:
        messages.info(
            request,
            f"You have already applied for {opportunity.title}. Visit My "
            "Applications to review your application status.",
        )
    return redirect("student_opportunity_detail", opportunity_id=opportunity.pk)


@login_required
def student_applications(request):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    applications = Application.objects.filter(student=student).select_related(
        "opportunity__organization"
    )
    return render(
        request,
        "tracker/student_applications.html",
        {"applications": applications},
    )


@login_required
def student_placements(request):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    placements = Placement.objects.filter(
        application__student=student
    ).select_related("application__opportunity__organization")
    reports = ProgressReport.objects.filter(
        placement__application__student=student
    ).select_related("placement__application__opportunity")
    return render(
        request,
        "tracker/student_placements.html",
        {"placements": placements, "reports": reports},
    )


@login_required
def student_reports(request):
    student, response = _verified_student_or_redirect(request)
    if response:
        return response

    form = StudentProgressReportForm(
        request.POST or None,
        student=student,
    )
    if request.method == "POST" and form.is_valid():
        report = form.save(commit=False)
        report.save()
        messages.success(request, "Progress report submitted.")
        return redirect("student_reports")

    reports = ProgressReport.objects.filter(
        placement__application__student=student
    ).select_related("placement__application__opportunity")
    return render(
        request,
        "tracker/student_reports.html",
        {
            "form": form,
            "reports": reports,
            "has_active_placement": form.fields["placement"].queryset.exists(),
        },
    )
