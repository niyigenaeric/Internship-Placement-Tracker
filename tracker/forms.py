import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from allauth.socialaccount.forms import SignupForm as SocialSignupForm

from tracker.models import (
    Application,
    InternshipQuestion,
    InternshipRequest,
    Opportunity,
    Organization,
    Placement,
    Profile,
    ProgressReport,
    Student,
)


EMAIL_ADDRESS_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE_NUMBER_PATTERN = re.compile(r"(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)")


def _contains_contact_details(value):
    if EMAIL_ADDRESS_PATTERN.search(value):
        return True
    return any(
        sum(character.isdigit() for character in match.group()) >= 8
        for match in PHONE_NUMBER_PATTERN.finditer(value)
    )


def _validate_no_contact_details(value):
    if _contains_contact_details(value):
        raise ValidationError(
            "Keep contact details private; email addresses and phone numbers are not allowed."
        )
    return value


def _validate_upload_size(upload, label):
    if upload and upload.size > 10 * 1024 * 1024:
        raise ValidationError(f"The {label} must be 10 MB or smaller.")
    return upload


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    def clean(self):
        username = self.cleaned_data.get("username")
        if username:
            matches = list(
                get_user_model()
                ._default_manager.filter(email__iexact=username)
                .order_by("pk")[:2]
            )
            if len(matches) == 1:
                self.cleaned_data["username"] = matches[0].get_username()
        return super().clean()


class RecruiterActivationForm(forms.Form):
    code = forms.CharField(
        max_length=128,
        label="One-time invitation code",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(max_length=254)
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Confirm password",
    )

    def clean_code(self):
        return self.cleaned_data["code"].strip()

    def clean_full_name(self):
        full_name = self.cleaned_data["full_name"].strip()
        if not full_name:
            raise ValidationError("Enter your full name.")
        return full_name

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        user_model = get_user_model()
        if (
            user_model._default_manager.filter(email__iexact=email).exists()
            or user_model._default_manager.filter(username__iexact=email).exists()
        ):
            raise ValidationError(
                "An account with this email already exists. Sign in instead."
            )
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned_data


class UnifiedAuthenticationForm(EmailOrUsernameAuthenticationForm):
    def clean(self):
        username = self.cleaned_data.get("username")
        if username:
            student = (
                Student.objects.filter(
                    system_code__iexact=username,
                    verification_status=Student.VerificationStatus.VERIFIED,
                )
                .select_related("profile__user")
                .first()
            )
            if student:
                self.cleaned_data["username"] = (
                    student.profile.user.get_username()
                )
            else:
                organization = Organization.objects.filter(
                    activation_code__iexact=username
                ).first()
                password = self.cleaned_data.get("password")
                if organization and password:
                    memberships = organization.memberships.filter(
                        profile__role=Profile.Role.RECRUITER,
                        profile__user__is_active=True,
                    ).select_related("profile__user")
                    for membership in memberships:
                        recruiter = membership.profile.user
                        if recruiter.check_password(password):
                            self.cleaned_data["username"] = (
                                recruiter.get_username()
                            )
                            break
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)


# Keep the previous import available for integrations that used the old name.
StudentPortalAuthenticationForm = UnifiedAuthenticationForm


class StudentProfileSettingsForm(forms.ModelForm):
    supporting_document = forms.FileField(
        required=False,
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.doc,.docx"}),
    )

    class Meta:
        model = Student
        fields = ["school", "student_number", "program", "cohort"]
        labels = {
            "school": "School",
            "student_number": "Student number",
            "program": "Program / class",
            "cohort": "Cohort / year",
        }

    def clean_student_number(self):
        student_number = self.cleaned_data["student_number"].strip()
        if not student_number:
            raise forms.ValidationError("Student number is required.")
        return student_number

    def clean_supporting_document(self):
        return _validate_upload_size(
            self.cleaned_data.get("supporting_document"),
            "supporting document",
        )


class CoordinatorAuthenticationForm(EmailOrUsernameAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser and not Profile.objects.filter(
            user=user,
            role=Profile.Role.COORDINATOR,
        ).exists():
            raise ValidationError("This sign-in is for coordinator accounts.")


class RecruiterAuthenticationForm(EmailOrUsernameAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not Profile.objects.filter(
            user=user,
            role=Profile.Role.RECRUITER,
        ).exists():
            raise ValidationError("This sign-in is for organization recruiters.")


class SystemAdminAuthenticationForm(EmailOrUsernameAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise ValidationError("This sign-in is for system administrators.")


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = [
            "contact_name",
            "name",
            "address",
            "contact_email",
            "contact_phone",
            "website",
            "industry",
            "description",
        ]
        labels = {
            "contact_name": "Contact full name",
            "name": "Company name",
            "address": "Company address",
            "contact_email": "Company email",
            "contact_phone": "Company phone",
        }
        widgets = {
            "address": forms.Textarea(attrs={"rows": 2}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }


class OpportunityForm(forms.ModelForm):
    closes_at = forms.DateTimeField(
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = Opportunity
        fields = [
            "organization",
            "title",
            "description",
            "slots",
            "location",
            "status",
            "closes_at",
        ]
        labels = {"slots": "Available internship slots"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def clean(self):
        cleaned_data = super().clean()
        closes_at = cleaned_data.get("closes_at")
        status = cleaned_data.get("status")
        if (
            status == Opportunity.Status.OPEN
            and closes_at
            and closes_at <= timezone.now()
        ):
            self.add_error("closes_at", "An open opportunity must close in the future.")
        return cleaned_data


class RecruiterOpportunityForm(forms.ModelForm):
    closes_at = forms.DateTimeField(
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
        help_text=(
            "Choose a future deadline. Changes to a published listing must be "
            "approved by a coordinator before they take effect."
        ),
    )

    class Meta:
        model = Opportunity
        fields = [
            "title",
            "description",
            "slots",
            "location",
            "closes_at",
        ]
        labels = {"slots": "Available internship slots"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def clean_slots(self):
        slots = self.cleaned_data["slots"]
        if self.instance.pk:
            accepted_count = self.instance.applications.filter(
                status=Application.Status.ACCEPTED
            ).count()
            if slots < accepted_count:
                raise ValidationError(
                    "Available slots cannot be fewer than candidates already accepted."
                )
        return slots

    def clean(self):
        cleaned_data = super().clean()
        closes_at = cleaned_data.get("closes_at")
        if closes_at and closes_at <= timezone.now():
            self.add_error("closes_at", "Choose a future closing date.")
        return cleaned_data


class OpportunityReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            (Opportunity.Status.OPEN, "Approve and publish"),
            (Opportunity.Status.REJECTED, "Reject"),
        ]
    )
    rejection_reason = forms.CharField(max_length=2000, required=False)

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get("decision") == Opportunity.Status.REJECTED
            and not (cleaned_data.get("rejection_reason") or "").strip()
        ):
            self.add_error(
                "rejection_reason",
                "Add a reason before rejecting this listing.",
            )
        return cleaned_data


class InternshipQuestionForm(forms.ModelForm):
    class Meta:
        model = InternshipQuestion
        fields = ["question"]
        widgets = {"question": forms.Textarea(attrs={"rows": 3})}

    def clean_question(self):
        question = self.cleaned_data["question"].strip()
        return _validate_no_contact_details(question)


class InternshipRequestForm(forms.Form):
    organization = forms.ModelChoiceField(
        queryset=Organization.objects.none(),
        label="Organization",
    )
    message = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="What kind of internship are you looking for?",
    )

    def __init__(self, *args, organization_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if organization_queryset is not None:
            self.fields["organization"].queryset = organization_queryset

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        return _validate_no_contact_details(message)


class InternshipQuestionAnswerForm(forms.Form):
    answer = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean_answer(self):
        answer = self.cleaned_data["answer"].strip()
        return _validate_no_contact_details(answer)


class InternshipRequestResponseForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            (InternshipRequest.Status.INVITED, "Invite to apply"),
            (InternshipRequest.Status.DECLINED, "Decline request"),
        ]
    )
    opportunity = forms.ModelChoiceField(
        queryset=Opportunity.objects.none(),
        required=False,
        label="Internship to invite them to",
    )
    response = forms.CharField(
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Reply to the student",
    )

    def __init__(self, *args, opportunity_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if opportunity_queryset is not None:
            self.fields["opportunity"].queryset = opportunity_queryset
            if not opportunity_queryset.exists():
                self.fields["decision"].choices = [
                    (
                        InternshipRequest.Status.DECLINED,
                        "Decline request",
                    )
                ]

    def clean_response(self):
        response = self.cleaned_data["response"].strip()
        return _validate_no_contact_details(response) if response else response

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get("decision") == InternshipRequest.Status.INVITED
            and not cleaned_data.get("opportunity")
        ):
            self.add_error(
                "opportunity",
                "Choose an open internship for the invitation.",
            )
        return cleaned_data


class RecruiterApplicationReviewForm(forms.Form):
    status = forms.ChoiceField(
        choices=[
            (Application.Status.SHORTLISTED, "Shortlist"),
            (Application.Status.ACCEPTED, "Accept"),
            (Application.Status.REJECTED, "Reject"),
        ]
    )
    rejection_reason = forms.CharField(required=False, max_length=2000)
    acceptance_letter = forms.CharField(
        required=False,
        max_length=4000,
        label="Acceptance letter and offer details",
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    decision_letter_file = forms.FileField(
        required=False,
        label="Signed decision letter (PDF, DOC, or DOCX)",
        help_text="Optional; maximum file size 10 MB.",
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        widget=forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),
    )
    placement_start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    placement_end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    placement_status = forms.ChoiceField(
        choices=Placement.Status.choices,
        required=False,
        initial=Placement.Status.UPCOMING,
    )

    def clean_acceptance_letter(self):
        return (self.cleaned_data.get("acceptance_letter") or "").strip()

    def clean_decision_letter_file(self):
        return _validate_upload_size(
            self.cleaned_data.get("decision_letter_file"),
            "decision letter",
        )

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        rejection_reason = (cleaned_data.get("rejection_reason") or "").strip()
        acceptance_letter = cleaned_data.get("acceptance_letter") or ""
        decision_letter_file = cleaned_data.get("decision_letter_file")
        if status == Application.Status.REJECTED and not rejection_reason:
            self.add_error(
                "rejection_reason",
                "Add the rejection reason that will be shared with the applicant.",
            )
        if status == Application.Status.ACCEPTED and not acceptance_letter:
            self.add_error(
                "acceptance_letter",
                "Add the acceptance letter and offer details for the applicant.",
            )
        placement_start_date = cleaned_data.get("placement_start_date")
        placement_end_date = cleaned_data.get("placement_end_date")
        if (
            status == Application.Status.ACCEPTED
            and placement_start_date
            and placement_end_date
            and placement_end_date < placement_start_date
        ):
            self.add_error(
                "placement_end_date",
                "The placement end date must be on or after the start date.",
            )
        if status not in {
            Application.Status.ACCEPTED,
            Application.Status.REJECTED,
        }:
            if acceptance_letter:
                self.add_error(
                    "acceptance_letter",
                    "Acceptance details can only be sent when accepting an applicant.",
                )
            if decision_letter_file:
                self.add_error(
                    "decision_letter_file",
                    "A signed letter can only be attached to a final decision.",
                )
            if (
                placement_start_date
                or placement_end_date
            ):
                self.add_error(
                    "placement_start_date",
                    "Placement details can only be set when accepting an applicant.",
                )
        return cleaned_data


class ApplicationForm(forms.ModelForm):
    cover_letter_file = forms.FileField(
        required=False,
        label="Cover letter file (PDF, DOC, or DOCX)",
        help_text="Optional; maximum file size 10 MB.",
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        widget=forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),
    )
    recommendation_letter = forms.FileField(
        required=False,
        label="Recommendation letter (optional, PDF, DOC, or DOCX)",
        help_text="Maximum file size 10 MB.",
        validators=[FileExtensionValidator(["pdf", "doc", "docx"])],
        widget=forms.FileInput(attrs={"accept": ".pdf,.doc,.docx"}),
    )

    class Meta:
        model = Application
        fields = ["cover_letter", "cover_letter_file", "recommendation_letter"]
        labels = {"cover_letter": "Cover letter"}
        widgets = {
            "cover_letter": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "Tell the organization why you are interested.",
                }
            ),
        }

    def clean_cover_letter_file(self):
        return _validate_upload_size(
            self.cleaned_data.get("cover_letter_file"),
            "cover letter file",
        )

    def clean_recommendation_letter(self):
        return _validate_upload_size(
            self.cleaned_data.get("recommendation_letter"),
            "recommendation letter",
        )


class ApplicationReviewForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["status", "rejection_reason"]

    def clean_status(self):
        status = self.cleaned_data["status"]
        if (
            self.instance.pk
            and self.instance.status == Application.Status.ACCEPTED
            and Placement.objects.filter(application=self.instance).exists()
            and status != Application.Status.ACCEPTED
        ):
            raise ValidationError(
                "This application has a placement. Update the placement instead."
            )
        return status

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get("status") == Application.Status.REJECTED
            and not (cleaned_data.get("rejection_reason") or "").strip()
        ):
            self.add_error("rejection_reason", "Add a short reason before rejecting.")
        return cleaned_data


class PlacementForm(forms.ModelForm):
    class Meta:
        model = Placement
        fields = ["application", "start_date", "end_date", "status"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, application_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if application_queryset is not None:
            self.fields["application"].queryset = application_queryset

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if start_date and end_date and end_date < start_date:
            self.add_error("end_date", "The end date must be on or after the start date.")
        return cleaned_data


class RecruiterPlacementForm(PlacementForm):
    class Meta(PlacementForm.Meta):
        fields = ["start_date", "end_date", "status"]


class StudentProgressReportForm(forms.ModelForm):
    class Meta:
        model = ProgressReport
        fields = ["placement", "title", "content", "period_start", "period_end"]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 6}),
            "period_start": forms.DateInput(attrs={"type": "date"}),
            "period_end": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["placement"].queryset = Placement.objects.filter(
            application__student=student,
            status=Placement.Status.ACTIVE,
        ).select_related("application__opportunity")

    def clean(self):
        cleaned_data = super().clean()
        period_start = cleaned_data.get("period_start")
        period_end = cleaned_data.get("period_end")
        if period_start and period_end and period_end < period_start:
            self.add_error("period_end", "The period end must be on or after the start.")
        return cleaned_data


class GoogleStudentSignupForm(SocialSignupForm):
    school = forms.CharField(max_length=200)
    student_number = forms.CharField(max_length=50)
    program = forms.CharField(max_length=150, label="Program / class")
    cohort = forms.CharField(max_length=100, label="Cohort / year")

    def clean_student_number(self):
        student_number = self.cleaned_data["student_number"].strip()
        if Student.objects.filter(student_number=student_number).exists():
            raise forms.ValidationError(
                "An account with this student number already exists."
            )
        return student_number

    def custom_signup(self, request, user):
        student, _ = Student.objects.get_or_create(profile=user.profile)
        student.school = self.cleaned_data["school"].strip()
        student.student_number = self.cleaned_data["student_number"]
        student.program = self.cleaned_data["program"].strip()
        student.cohort = self.cleaned_data["cohort"].strip()
        student.save(
            update_fields=[
                "school",
                "student_number",
                "program",
                "cohort",
                "updated_at",
            ]
        )
