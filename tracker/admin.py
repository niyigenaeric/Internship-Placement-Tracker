from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils import timezone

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
    RecruiterInvite,
    Student,
)
from tracker.recruiter_activation import (
    generate_recruiter_invite_code,
    hash_recruiter_invite_code,
)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = (
        "student_number",
        "system_code",
        "profile",
        "school",
        "program",
        "cohort",
        "verification_status",
    )
    list_filter = ("verification_status", "school")
    search_fields = (
        "student_number",
        "system_code",
        "profile__user__username",
        "school",
        "program",
    )


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "industry", "created_at")
    search_fields = ("name", "industry")


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):
    list_display = ("organization", "profile", "created_at")
    list_filter = ("organization",)
    search_fields = ("organization__name", "profile__user__email")


@admin.register(RecruiterInvite)
class RecruiterInviteAdmin(admin.ModelAdmin):
    class InviteForm(forms.ModelForm):
        class Meta:
            model = RecruiterInvite
            fields = ("organization", "expires_at")

        def clean_expires_at(self):
            expires_at = self.cleaned_data["expires_at"]
            if expires_at <= timezone.now():
                raise ValidationError("Choose a future expiration date and time.")
            return expires_at

    form = InviteForm
    list_display = ("organization", "created_by", "expires_at", "used_at", "used_by")
    list_filter = ("organization", "used_at")
    fields = (
        "organization",
        "expires_at",
        "created_by",
        "created_at",
        "code_hash",
        "used_at",
        "used_by",
    )
    readonly_fields = (
        "code_hash",
        "created_by",
        "created_at",
        "used_at",
        "used_by",
    )

    def save_model(self, request, obj, form, change):
        invite_code = None
        if not change:
            invite_code = generate_recruiter_invite_code()
            obj.code_hash = hash_recruiter_invite_code(invite_code)
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if invite_code:
            self.message_user(
                request,
                (
                    "One-time recruiter activation code: "
                    f"{invite_code}. Share it securely at /recruiter/activate/; "
                    "it will not be shown again."
                ),
                level=messages.SUCCESS,
            )


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("application", "old_status", "new_status", "changed_by", "created_at")
    list_filter = ("new_status",)
    readonly_fields = ("application", "old_status", "new_status", "changed_by", "note", "created_at")


@admin.register(Opportunity)
class OpportunityAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "organization",
        "status",
        "created_by",
        "reviewed_by",
        "closes_at",
    )
    list_filter = ("status", "organization")
    search_fields = ("title", "organization__name")


@admin.register(InternshipQuestion)
class InternshipQuestionAdmin(admin.ModelAdmin):
    list_display = ("opportunity", "student", "asked_at", "answered_at")
    list_filter = ("answered_at",)
    search_fields = (
        "question",
        "answer",
        "opportunity__title",
        "student__student_number",
    )
    readonly_fields = ("asked_at",)


@admin.register(InternshipRequest)
class InternshipRequestAdmin(admin.ModelAdmin):
    list_display = ("organization", "student", "status", "created_at", "responded_at")
    list_filter = ("status", "organization")
    search_fields = (
        "message",
        "response",
        "organization__name",
        "student__student_number",
    )
    readonly_fields = ("created_at", "updated_at", "responded_at")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("student", "opportunity", "status", "applied_at")
    list_filter = ("status",)
    search_fields = ("student__student_number", "opportunity__title")


@admin.register(Placement)
class PlacementAdmin(admin.ModelAdmin):
    list_display = ("application", "status", "start_date", "end_date")
    list_filter = ("status",)


@admin.register(ProgressReport)
class ProgressReportAdmin(admin.ModelAdmin):
    list_display = ("title", "placement", "status", "submitted_at")
    list_filter = ("status",)
    search_fields = ("title", "placement__application__student__student_number")


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("file", "document_type", "owner", "placement", "created_at")
    list_filter = ("document_type",)
    search_fields = ("owner__user__username", "file")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "read_at", "created_at")
    search_fields = ("title", "recipient__user__username")
