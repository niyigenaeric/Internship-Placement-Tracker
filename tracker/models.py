import secrets

from django.conf import settings
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify


class Profile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        COORDINATOR = "coordinator", "Coordinator"
        RECRUITER = "recruiter", "Organization recruiter"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"


class Student(models.Model):
    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    profile = models.OneToOneField(
        Profile,
        on_delete=models.CASCADE,
        related_name="student",
    )
    school = models.CharField(max_length=200, blank=True)
    student_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
    )
    program = models.CharField(max_length=150, blank=True)
    cohort = models.CharField(max_length=100, blank=True)
    system_code = models.CharField(
        max_length=16,
        unique=True,
        null=True,
        blank=True,
    )
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_students",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.student_number or str(self.profile)

    def generate_system_code(self):
        while True:
            code = f"STU-{secrets.token_hex(6).upper()}"
            if not type(self).objects.filter(system_code=code).exists():
                return code


class Organization(models.Model):
    name = models.CharField(max_length=200)
    contact_name = models.CharField(max_length=150, blank=True)
    address = models.CharField(max_length=255, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    activation_code = models.CharField(
        max_length=32,
        unique=True,
        blank=True,
        null=True,
    )
    website = models.URLField(blank=True)
    industry = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_organizations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def generate_activation_code(self):
        prefix = slugify(self.name).replace("-", "").upper()[:10] or "COMPANY"
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        while True:
            suffix = "".join(secrets.choice(alphabet) for _ in range(8))
            code = f"{prefix}-{suffix}"
            if not type(self).objects.filter(activation_code=code).exists():
                return code

    def save(self, *args, **kwargs):
        if not self.activation_code:
            self.activation_code = self.generate_activation_code()
        super().save(*args, **kwargs)


class OrganizationMembership(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="organization_memberships",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "profile"],
                name="unique_organization_recruiter",
            )
        ]


class RecruiterInvite(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="recruiter_invites",
    )
    code_hash = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_recruiter_invites",
    )
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="used_recruiter_invites",
    )
    created_at = models.DateTimeField(auto_now_add=True)


class Opportunity(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending coordinator approval"
        OPEN = "open", "Open"
        HIDDEN = "hidden", "Hidden from students"
        CLOSED = "closed", "Closed"
        REJECTED = "rejected", "Rejected"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="opportunities",
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    slots = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    location = models.CharField(max_length=200, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    is_archived = models.BooleanField(default=False, db_index=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_opportunities",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_opportunities",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


def application_cover_letter_upload_path(instance, filename):
    return (
        f"applications/opportunity-{instance.opportunity_id}/"
        f"student-{instance.student_id}/cover-letter/{filename}"
    )


def application_recommendation_upload_path(instance, filename):
    return (
        f"applications/opportunity-{instance.opportunity_id}/"
        f"student-{instance.student_id}/recommendation-letter/{filename}"
    )


def application_decision_letter_upload_path(instance, filename):
    return (
        f"applications/opportunity-{instance.opportunity_id}/"
        f"student-{instance.student_id}/decision-letter/{filename}"
    )


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        SHORTLISTED = "shortlisted", "Shortlisted"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    cover_letter = models.TextField(blank=True)
    cover_letter_file = models.FileField(
        upload_to=application_cover_letter_upload_path,
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        blank=True,
    )
    recommendation_letter = models.FileField(
        upload_to=application_recommendation_upload_path,
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        blank=True,
    )
    acceptance_letter = models.TextField(blank=True)
    decision_letter_file = models.FileField(
        upload_to=application_decision_letter_upload_path,
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        blank=True,
    )
    rejection_reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "opportunity"],
                name="unique_student_opportunity_application",
            )
        ]

    def __str__(self):
        return f"{self.student} — {self.opportunity}"


class InternshipQuestion(models.Model):
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="internship_questions",
    )
    question = models.TextField(max_length=2000)
    answer = models.TextField(blank=True)
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="answered_internship_questions",
    )
    asked_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["asked_at"]


class InternshipRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting recruiter response"
        INVITED = "invited", "Invited to apply"
        DECLINED = "declined", "Declined"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="internship_requests",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="internship_requests",
    )
    message = models.TextField(max_length=2000)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    response = models.TextField(blank=True)
    invited_opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="internship_request_invitations",
    )
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="responded_internship_requests",
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class ApplicationStatusHistory(models.Model):
    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    old_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, choices=Application.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="application_status_changes",
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Placement(models.Model):
    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        TERMINATED = "terminated", "Terminated"

    application = models.OneToOneField(
        Application,
        on_delete=models.PROTECT,
        related_name="placement",
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.UPCOMING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(start_date__isnull=True)
                    | models.Q(end_date__isnull=True)
                    | models.Q(end_date__gte=models.F("start_date"))
                ),
                name="placement_end_after_start",
            )
        ]

    def __str__(self):
        return f"{self.application.student} — {self.application.opportunity}"


def document_upload_path(instance, filename):
    return f"documents/{instance.owner.user_id}/{filename}"


class ProgressReport(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        REVIEWED = "reviewed", "Reviewed"

    placement = models.ForeignKey(
        Placement,
        on_delete=models.CASCADE,
        related_name="progress_reports",
    )
    title = models.CharField(max_length=200)
    content = models.TextField()
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(period_start__isnull=True)
                    | models.Q(period_end__isnull=True)
                    | models.Q(period_end__gte=models.F("period_start"))
                ),
                name="report_period_end_after_start",
            )
        ]

    def __str__(self):
        return self.title


class Document(models.Model):
    class Type(models.TextChoices):
        GENERAL = "general", "General document"
        SCHOOL_CHANGE_PROOF = "school_change_proof", "School change proof"

    owner = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    placement = models.ForeignKey(
        Placement,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="documents",
    )
    document_type = models.CharField(
        max_length=30,
        choices=Type.choices,
        default=Type.GENERAL,
    )
    file = models.FileField(
        upload_to=document_upload_path,
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.file.name.rsplit("/", 1)[-1]


class Notification(models.Model):
    recipient = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title
