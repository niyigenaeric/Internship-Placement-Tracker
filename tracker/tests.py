from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from allauth.socialaccount.models import SocialAccount, SocialLogin

from tracker.adapters import GoogleStudentSocialAccountAdapter
from tracker.forms import (
    ApplicationForm,
    GoogleStudentSignupForm,
    RecruiterApplicationReviewForm,
    RecruiterOpportunityForm,
)
from tracker.models import (
    Application,
    InternshipQuestion,
    InternshipRequest,
    Document,
    Notification,
    Opportunity,
    Organization,
    OrganizationMembership,
    Placement,
    Profile,
    ProgressReport,
    Student,
)


GOOGLE_TEST_SETTINGS = {
    "GOOGLE_OAUTH_ENABLED": True,
    "SOCIALACCOUNT_PROVIDERS": {
        "google": {
            "APP": {
                "client_id": "test-client-id",
                "secret": "test-client-secret",
                "key": "",
            },
            "SCOPE": ["profile", "email"],
        }
    },
}


class GoogleOAuthTests(TestCase):
    @override_settings(**GOOGLE_TEST_SETTINGS)
    def test_google_buttons_render_on_login_and_signup(self):
        login_response = self.client.get("/accounts/login/")
        signup_response = self.client.get("/accounts/signup/")

        self.assertContains(login_response, "/accounts/google/login/")
        self.assertContains(signup_response, "/accounts/google/login/")

    @override_settings(**GOOGLE_TEST_SETTINGS)
    def test_google_login_starts_oauth_redirect(self):
        response = self.client.post("/accounts/google/login/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("accounts.google.com", response["Location"])

    def test_new_google_user_receives_student_record(self):
        user = get_user_model()(username="google-user", email="google@example.com")
        sociallogin = SocialLogin(
            user=user,
            account=SocialAccount(provider="google", uid="google-user-id"),
        )
        adapter = GoogleStudentSocialAccountAdapter()
        request = RequestFactory().get("/accounts/google/login/callback/")
        SessionMiddleware(lambda request: None).process_request(request)

        saved_user = adapter.save_user(request, sociallogin)

        self.assertTrue(Student.objects.filter(profile=saved_user.profile).exists())
        self.assertEqual(saved_user.profile.role, Profile.Role.STUDENT)
        self.assertEqual(
            saved_user.profile.student.verification_status,
            Student.VerificationStatus.PENDING,
        )

    @override_settings(**GOOGLE_TEST_SETTINGS)
    def test_google_signup_collects_student_details_before_review(self):
        user_model = get_user_model()
        sociallogin = SocialLogin(
            user=user_model(username="google-review", email="google@example.com"),
            account=SocialAccount(provider="google", uid="google-review-id"),
        )
        form = GoogleStudentSignupForm(
            data={
                "username": "google-review",
                "email": "google@example.com",
                "school": "Example University",
                "student_number": "S-GOOGLE",
                "program": "Computer Science",
                "cohort": "2026",
            },
            sociallogin=sociallogin,
        )

        adapter = GoogleStudentSocialAccountAdapter()
        request = RequestFactory().post("/accounts/3rdparty/signup/")
        self.assertFalse(adapter.is_auto_signup_allowed(request, sociallogin))
        self.assertTrue(form.is_valid(), form.errors)
        saved_user = user_model.objects.create_user(
            username="google-review",
            email="google@example.com",
        )
        form.custom_signup(request, saved_user)

        student = Student.objects.get(profile=saved_user.profile)
        self.assertEqual(student.school, "Example University")
        self.assertEqual(student.student_number, "S-GOOGLE")
        self.assertEqual(
            student.verification_status,
            Student.VerificationStatus.PENDING,
        )
        self.assertIsNone(student.system_code)


class SignupTests(TestCase):
    def test_signup_creates_student_and_logs_in(self):
        response = self.client.post(
            "/accounts/signup/",
            {
                "account_type": "student",
                "full_name": "Jane Student",
                "email": "jane@example.com",
                "school": "Example University",
                "student_number": "S-100",
                "program": "Computer Science",
                "cohort": "2026",
                "password": "test-password-123",
                "confirm_password": "test-password-123",
            },
        )

        self.assertRedirects(response, "/student/")
        user = get_user_model().objects.get(email="jane@example.com")
        student = Student.objects.get(profile=user.profile)
        self.assertEqual(student.school, "Example University")
        self.assertEqual(student.student_number, "S-100")
        self.assertEqual(student.program, "Computer Science")
        self.assertEqual(student.cohort, "2026")
        self.assertEqual(
            student.verification_status,
            Student.VerificationStatus.PENDING,
        )
        self.assertIsNone(student.system_code)
        self.assertEqual(user.profile.role, Profile.Role.STUDENT)
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_public_signup_cannot_create_coordinator(self):
        response = self.client.post(
            "/accounts/signup/",
            {
                "account_type": "student",
                "role": "coordinator",
                "full_name": "Alex Coordinator",
                "email": "alex@example.com",
                "school": "Example University",
                "student_number": "S-101",
                "program": "Business",
                "cohort": "2026",
                "password": "test-password-123",
                "confirm_password": "test-password-123",
            },
        )

        self.assertRedirects(response, "/student/")
        user = get_user_model().objects.get(email="alex@example.com")
        self.assertEqual(user.profile.role, Profile.Role.STUDENT)
        self.assertTrue(Student.objects.filter(profile=user.profile).exists())

    def test_student_number_must_be_unique(self):
        user = get_user_model().objects.create_user(
            username="existing-student",
            password="test-password-123",
        )
        Student.objects.create(profile=user.profile, student_number="S-102")

        response = self.client.post(
            "/accounts/signup/",
            {
                "full_name": "Duplicate Student",
                "email": "duplicate@example.com",
                "school": "Example University",
                "student_number": "S-102",
                "program": "Business",
                "cohort": "2026",
                "password": "test-password-123",
                "confirm_password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account with this student number already exists.")
        self.assertFalse(
            get_user_model().objects.filter(email="duplicate@example.com").exists()
        )


class StudentVerificationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student_user = user_model.objects.create_user(
            username="pending-student",
            email="pending@example.com",
            password="test-password-123",
        )
        self.student = Student.objects.create(
            profile=self.student_user.profile,
            school="Example University",
            student_number="S-200",
            program="Computer Science",
            cohort="2026",
        )
        self.coordinator = user_model.objects.create_user(
            username="coordinator",
            password="test-password-123",
        )
        self.coordinator.profile.role = Profile.Role.COORDINATOR
        self.coordinator.profile.save(update_fields=["role", "updated_at"])

    def test_pending_student_can_access_dashboard_with_unverified_status(self):
        self.client.force_login(self.student_user)

        portal_response = self.client.get("/")
        self.assertEqual(portal_response.status_code, 302)
        self.assertEqual(portal_response["Location"], "/student/")

        response = self.client.get("/student/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/dashboard.html")
        self.assertContains(response, "Unverified · Pending review")
        self.assertContains(response, 'class="verification-notice pending-notice"')
        self.assertContains(response, "Pending review")
        self.assertContains(response, "Example University")
        self.assertNotContains(response, "Browse internships")

        restricted_response = self.client.get("/student/opportunities/")
        self.assertRedirects(restricted_response, "/accounts/verification/")
        verification_response = self.client.get("/accounts/verification/")
        self.assertContains(verification_response, "Go to dashboard")
        self.assertContains(verification_response, "Example University")

    def test_student_cannot_access_coordinator_review_queue(self):
        self.client.force_login(self.student_user)

        response = self.client.get("/coordinator/students/")

        self.assertEqual(response.status_code, 403)

    def test_coordinator_can_approve_pending_student(self):
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/students/{self.student.pk}/review/",
            {"action": "approve"},
        )

        self.assertRedirects(response, "/coordinator/students/")
        self.student.refresh_from_db()
        self.assertEqual(
            self.student.verification_status,
            Student.VerificationStatus.VERIFIED,
        )
        self.assertEqual(self.student.reviewed_by, self.coordinator)
        self.assertIsNotNone(self.student.reviewed_at)
        self.assertTrue(self.student.system_code.startswith("STU-"))
        notification = Notification.objects.get(recipient=self.student.profile)
        self.assertIn(self.student.system_code, notification.body)

        self.client.force_login(self.student_user)
        dashboard_response = self.client.get("/student/")
        self.assertContains(dashboard_response, "Notifications")
        self.assertContains(
            dashboard_response,
            '<section class="notification-panel" id="notification-panel" aria-labelledby="notification-panel-title" hidden>',
        )
        self.assertNotContains(dashboard_response, 'class="activity-card notification-card"')
        self.assertNotContains(dashboard_response, 'data-open-notification-panel')
        self.assertContains(dashboard_response, self.student.system_code)
        self.assertContains(dashboard_response, 'id="notification-popup"')
        self.assertContains(dashboard_response, ">Hide</button>")
        self.assertContains(dashboard_response, "Mark all as read")
        notification.refresh_from_db()
        self.assertIsNone(notification.read_at)

        subsequent_response = self.client.get("/student/")
        self.assertContains(subsequent_response, 'id="notification-popup"')
        self.assertContains(subsequent_response, "Student account approved")

    def test_student_can_mark_one_or_all_notifications_as_read(self):
        first_notification = Notification.objects.create(
            recipient=self.student_user.profile,
            title="First update",
            body="First body",
        )
        second_notification = Notification.objects.create(
            recipient=self.student_user.profile,
            title="Second update",
            body="Second body",
        )
        self.client.force_login(self.student_user)

        response = self.client.post(
            f"/student/notifications/{first_notification.pk}/read/"
        )
        self.assertRedirects(
            response,
            "/student/#notification-panel",
            fetch_redirect_response=False,
        )
        first_notification.refresh_from_db()
        second_notification.refresh_from_db()
        self.assertIsNotNone(first_notification.read_at)
        self.assertIsNone(second_notification.read_at)

        panel_response = self.client.get("/student/")
        self.assertContains(panel_response, "Read")
        self.assertContains(panel_response, "Mark as read")
        self.assertContains(panel_response, "1 unread")

        response = self.client.post("/student/notifications/read-all/")
        self.assertRedirects(
            response,
            "/student/#notification-panel",
            fetch_redirect_response=False,
        )
        first_notification.refresh_from_db()
        second_notification.refresh_from_db()
        self.assertIsNotNone(first_notification.read_at)
        self.assertIsNotNone(second_notification.read_at)

    def test_student_cannot_mark_another_students_notification_as_read(self):
        other_user = get_user_model().objects.create_user(
            username="other-student",
            password="test-password-123",
        )
        other_notification = Notification.objects.create(
            recipient=other_user.profile,
            title="Private update",
        )
        self.client.force_login(self.student_user)

        response = self.client.post(
            f"/student/notifications/{other_notification.pk}/read/"
        )

        self.assertEqual(response.status_code, 404)
        other_notification.refresh_from_db()
        self.assertIsNone(other_notification.read_at)

    def test_approved_student_can_sign_in_with_system_code_or_email(self):
        self.student.verification_status = Student.VerificationStatus.VERIFIED
        self.student.system_code = "STU-ABC123DEF456"
        self.student.save(update_fields=["verification_status", "system_code"])

        for identifier in (self.student.system_code, self.student_user.email):
            self.client.logout()
            response = self.client.post(
                "/accounts/login/",
                {
                    "username": identifier,
                    "password": "test-password-123",
                },
            )

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response["Location"], "/")


class StudentSettingsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student_user = user_model.objects.create_user(
            username="settings-student",
            email="settings@example.com",
            password="test-password-123",
        )
        self.student = Student.objects.create(
            profile=self.student_user.profile,
            school="Old University",
            student_number="S-SETTINGS",
            program="Computer Science",
            cohort="2026",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.coordinator = user_model.objects.create_user(
            username="settings-coordinator",
            password="test-password-123",
        )
        self.coordinator.profile.role = Profile.Role.COORDINATOR
        self.coordinator.profile.save(update_fields=["role", "updated_at"])
        self.other_user = user_model.objects.create_user(
            username="other-student",
            password="test-password-123",
        )
        Student.objects.create(profile=self.other_user.profile)

    def test_student_can_edit_school_details_without_changing_verification(self):
        self.client.force_login(self.student_user)

        response = self.client.post(
            "/student/settings/",
            {
                "school": "New University",
                "student_number": "S-SETTINGS-NEW",
                "program": "Biology",
                "cohort": "2027",
            },
        )

        self.assertRedirects(response, "/student/settings/")
        self.student.refresh_from_db()
        self.assertEqual(self.student.school, "New University")
        self.assertEqual(self.student.student_number, "S-SETTINGS-NEW")
        self.assertEqual(self.student.program, "Biology")
        self.assertEqual(self.student.cohort, "2027")
        self.assertEqual(
            self.student.verification_status,
            Student.VerificationStatus.VERIFIED,
        )

    def test_supporting_document_is_visible_to_coordinator_and_private(self):
        document_content = b"%PDF-1.7 supporting document"
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.student_user)
                response = self.client.post(
                    "/student/settings/",
                    {
                        "school": "Transferred University",
                        "student_number": "S-SETTINGS",
                        "program": "Computer Science",
                        "cohort": "2026",
                        "supporting_document": SimpleUploadedFile(
                            "school-transfer.pdf",
                            document_content,
                            content_type="application/pdf",
                        ),
                    },
                )

                self.assertRedirects(response, "/student/settings/")
                document = Document.objects.get(
                    document_type=Document.Type.SCHOOL_CHANGE_PROOF
                )

                owner_response = self.client.get(
                    f"/student/documents/{document.pk}/download/"
                )
                self.assertEqual(owner_response.status_code, 200)
                owner_content = b"".join(owner_response.streaming_content)
                owner_response.close()
                self.assertEqual(owner_content, document_content)

                self.client.force_login(self.coordinator)
                coordinator_response = self.client.get("/coordinator/students/")
                self.assertContains(coordinator_response, "Transferred University")
                self.assertContains(coordinator_response, "school-transfer.pdf")
                coordinator_download = self.client.get(
                    f"/student/documents/{document.pk}/download/"
                )
                coordinator_download_status = coordinator_download.status_code
                coordinator_download.close()
                self.assertEqual(coordinator_download_status, 200)

                self.client.force_login(self.other_user)
                denied_response = self.client.get(
                    f"/student/documents/{document.pk}/download/"
                )
                self.assertEqual(denied_response.status_code, 403)


class DashboardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student_user = user_model.objects.create_user(
            username="student-one",
            password="test-password-123",
        )
        self.student = Student.objects.create(
            profile=self.student_user.profile,
            student_number="S-001",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.other_user = user_model.objects.create_user(
            username="student-two",
            password="test-password-123",
        )
        self.other_student = Student.objects.create(
            profile=self.other_user.profile,
            student_number="S-002",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.organization = Organization.objects.create(name="Example Company")
        self.own_opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="My placement",
            description="A placement for testing.",
            status=Opportunity.Status.OPEN,
        )
        self.other_opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Another placement",
            description="Another placement for testing.",
            status=Opportunity.Status.OPEN,
        )
        Application.objects.create(
            student=self.student,
            opportunity=self.own_opportunity,
        )
        Application.objects.create(
            student=self.other_student,
            opportunity=self.other_opportunity,
        )

    def test_dashboard_requires_login(self):
        response = self.client.get("/")

        self.assertRedirects(response, "/accounts/login/?next=/")

    def test_root_routes_student_to_student_portal(self):
        self.client.force_login(self.student_user)

        response = self.client.get("/")

        self.assertRedirects(response, "/student/")

    def test_student_only_sees_their_own_applications(self):
        self.client.force_login(self.student_user)

        response = self.client.get("/student/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tracker/dashboard.html")
        self.assertContains(response, "Student Portal")
        self.assertContains(response, "> Home</a>")
        self.assertContains(response, "Currently available internships")
        self.assertNotContains(response, "Coordinator workspace")
        self.assertContains(response, "My placement")
        self.assertContains(response, "Another placement")
        self.assertEqual(response.context["application_count"], 1)
        application_titles = {
            application.opportunity.title
            for application in response.context["applications"]
        }
        self.assertEqual(application_titles, {"My placement"})
        self.assertEqual(
            set(
                response.context["open_opportunities"].values_list(
                    "title",
                    flat=True,
                )
            ),
            {"My placement", "Another placement"},
        )

    def test_student_home_lists_only_current_available_opportunities(self):
        closed = Opportunity.objects.create(
            organization=self.organization,
            title="Closed internship",
            description="Not currently available.",
            status=Opportunity.Status.CLOSED,
        )
        hidden = Opportunity.objects.create(
            organization=self.organization,
            title="Hidden internship",
            description="Not visible to students.",
            status=Opportunity.Status.HIDDEN,
        )
        full = Opportunity.objects.create(
            organization=self.organization,
            title="Full internship",
            description="No slots remain.",
            status=Opportunity.Status.OPEN,
            slots=1,
        )
        Application.objects.create(
            student=self.other_student,
            opportunity=full,
            status=Application.Status.ACCEPTED,
        )
        expired = Opportunity.objects.create(
            organization=self.organization,
            title="Expired internship",
            description="The deadline has passed.",
            status=Opportunity.Status.OPEN,
            closes_at=timezone.now() - timedelta(minutes=1),
        )
        self.client.force_login(self.student_user)

        response = self.client.get("/student/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My placement")
        self.assertContains(response, "Another placement")
        self.assertNotContains(response, closed.title)
        self.assertNotContains(response, hidden.title)
        self.assertNotContains(response, full.title)
        self.assertNotContains(response, expired.title)

    def test_student_cannot_access_coordinator_portal(self):
        self.client.force_login(self.student_user)

        response = self.client.get("/coordinator/")

        self.assertEqual(response.status_code, 403)

    def test_coordinator_is_routed_to_coordinator_portal(self):
        self.student_user.profile.role = Profile.Role.COORDINATOR
        self.student_user.profile.save(update_fields=["role", "updated_at"])
        self.client.force_login(self.student_user)

        response = self.client.get("/")

        self.assertRedirects(response, "/coordinator/")

    def test_coordinator_can_see_all_applications(self):
        self.student_user.profile.role = Profile.Role.COORDINATOR
        self.student_user.profile.save(update_fields=["role", "updated_at"])
        self.client.force_login(self.student_user)

        response = self.client.get("/coordinator/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "tracker/coordinator_dashboard.html",
        )
        self.assertContains(response, "Coordinator workspace")
        self.assertContains(response, "My placement")
        self.assertContains(response, "Another placement")
        self.assertEqual(response.context["application_count"], 2)

    def test_coordinator_sees_prominent_pending_student_review(self):
        pending_user = get_user_model().objects.create_user(
            username="pending-review-student",
            password="test-password-123",
        )
        Student.objects.create(
            profile=pending_user.profile,
            student_number="S-PENDING",
        )
        self.student_user.profile.role = Profile.Role.COORDINATOR
        self.student_user.profile.save(update_fields=["role", "updated_at"])
        self.client.force_login(self.student_user)

        dashboard_response = self.client.get("/coordinator/")
        self.assertContains(dashboard_response, "Student verification pending")
        self.assertContains(dashboard_response, "1 student account awaiting review")
        self.assertContains(dashboard_response, "Review pending students")

        queue_response = self.client.get("/coordinator/students/")
        self.assertContains(queue_response, "Pending review")

    def test_coordinator_cannot_open_student_portal(self):
        self.student_user.profile.role = Profile.Role.COORDINATOR
        self.student_user.profile.save(update_fields=["role", "updated_at"])
        self.client.force_login(self.student_user)

        response = self.client.get("/student/")

        self.assertRedirects(response, "/coordinator/")

    def test_coordinator_has_a_separate_login_page(self):
        response = self.client.get("/coordinator/login/")

        self.assertContains(response, "Coordinator Portal")
        self.assertContains(response, "Coordinator access is assigned by an administrator.")
        self.assertNotContains(response, "Continue with Google")

    def test_coordinator_logout_returns_to_coordinator_sign_in(self):
        self.student_user.profile.role = Profile.Role.COORDINATOR
        self.student_user.profile.save(update_fields=["role", "updated_at"])
        self.client.force_login(self.student_user)

        response = self.client.post("/accounts/logout/")

        self.assertRedirects(response, "/coordinator/login/")
        self.assertNotIn("_auth_user_id", self.client.session)


class PortalWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student_user = user_model.objects.create_user(
            username="verified-student",
            password="test-password-123",
        )
        self.student = Student.objects.create(
            profile=self.student_user.profile,
            student_number="S-WORKFLOW",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.coordinator = user_model.objects.create_user(
            username="workflow-coordinator",
            password="test-password-123",
        )
        self.coordinator.profile.role = Profile.Role.COORDINATOR
        self.coordinator.profile.save(update_fields=["role", "updated_at"])
        self.organization = Organization.objects.create(name="Workflow Company")
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Software Intern",
            description="Work with the engineering team.",
            status=Opportunity.Status.OPEN,
            created_by=self.coordinator,
        )

    def create_recruiter(self, username="workflow-recruiter", organization=None):
        recruiter = get_user_model().objects.create_user(
            username=username,
            email=f"{username}@workflow.example",
            password="test-password-123",
        )
        recruiter.profile.role = Profile.Role.RECRUITER
        recruiter.profile.save(update_fields=["role", "updated_at"])
        OrganizationMembership.objects.create(
            organization=organization or self.organization,
            profile=recruiter.profile,
        )
        return recruiter

    def test_coordinator_management_pages_render(self):
        self.client.force_login(self.coordinator)

        for path in [
            "/coordinator/",
            "/coordinator/students/registry/",
            "/coordinator/students/",
            "/coordinator/organizations/",
            "/coordinator/opportunities/",
            "/coordinator/applications/",
            "/coordinator/placements/",
            "/coordinator/reports/",
            "/coordinator/analytics/",
            "/coordinator/guidance/",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_coordinator_navigation_has_live_links_for_all_prototype_sections(self):
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/")

        for label, url in [
            ("Students", "/coordinator/students/registry/"),
            ("Organizations", "/coordinator/organizations/"),
            ("Internship opportunities", "/coordinator/opportunities/"),
            ("Student approvals", "/coordinator/students/"),
            ("Applications", "/coordinator/applications/"),
            ("Placements", "/coordinator/placements/"),
            ("Progress reports", "/coordinator/reports/"),
            ("Reports &amp; analytics", "/coordinator/analytics/"),
            ("Settings &amp; guidance", "/coordinator/guidance/"),
        ]:
            with self.subTest(label=label):
                self.assertContains(response, f'href="{url}"')
                self.assertContains(response, label)

    def test_coordinator_directory_and_analytics_use_live_records(self):
        self.client.force_login(self.coordinator)

        directory_response = self.client.get("/coordinator/students/registry/")
        self.assertContains(directory_response, "S-WORKFLOW")
        self.assertContains(directory_response, "verified-student")
        analytics_response = self.client.get("/coordinator/analytics/")
        self.assertEqual(analytics_response.context["student_count"], 1)
        self.assertEqual(analytics_response.context["verified_student_count"], 1)
        self.assertEqual(analytics_response.context["organization_count"], 1)
        self.assertEqual(analytics_response.context["open_opportunity_count"], 1)

    def test_student_workflow_pages_render(self):
        self.client.force_login(self.student_user)

        for path in [
            "/student/",
            "/student/opportunities/",
            "/student/applications/",
            "/student/placements/",
            "/student/reports/",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_student_opportunity_card_can_reveal_full_description(self):
        complete_description = (
            " ".join(["Internship responsibilities include team meetings"] * 12)
            + " Final detail beyond the preview."
        )
        self.opportunity.description = complete_description
        self.opportunity.save(update_fields=["description", "updated_at"])
        self.client.force_login(self.student_user)

        response = self.client.get("/student/opportunities/")

        self.assertContains(response, 'id="opportunity-search"')
        self.assertContains(response, 'id="opportunity-location-filter"')
        self.assertContains(response, 'id="opportunity-organization-filter"')
        self.assertContains(response, "Clear filters")
        self.assertContains(response, "Request an internship")
        self.assertContains(response, "Read full description")
        self.assertContains(response, "Show less")
        self.assertContains(response, "Final detail beyond the preview.")
        self.assertContains(response, "1 slot")

    def test_coordinator_can_create_organization_and_opportunity(self):
        self.client.force_login(self.coordinator)

        organization_response = self.client.post(
            "/coordinator/organizations/",
            {
                "contact_name": "Ari Manager",
                "name": "New Partner",
                "address": "12 Kigali Avenue",
                "contact_email": "contact@newpartner.example",
                "contact_phone": "+250 780 000 000",
                "industry": "Technology",
            },
        )
        self.assertRedirects(organization_response, "/coordinator/organizations/")
        organization = Organization.objects.get(name="New Partner")
        self.assertEqual(organization.created_by, self.coordinator)
        self.assertEqual(organization.contact_name, "Ari Manager")
        self.assertEqual(organization.address, "12 Kigali Avenue")
        self.assertEqual(organization.contact_email, "contact@newpartner.example")
        self.assertEqual(organization.contact_phone, "+250 780 000 000")

        opportunity_response = self.client.post(
            "/coordinator/opportunities/",
            {
                "organization": organization.pk,
                "title": "Design Intern",
                "description": "Help the design team.",
                "slots": 2,
                "location": "Kigali",
                "status": Opportunity.Status.OPEN,
                "closes_at": "",
            },
        )
        self.assertRedirects(opportunity_response, "/coordinator/opportunities/")
        opportunity = Opportunity.objects.get(title="Design Intern")
        self.assertEqual(opportunity.created_by, self.coordinator)

    def test_recruiter_self_signup_generates_code_and_code_login_works(self):
        signup_response = self.client.post(
            "/accounts/signup/",
            {
                "account_type": "recruiter",
                "full_name": "Taylor Recruiter",
                "email": "taylor@workflow.example",
                "company_name": "Taylor Tech",
                "company_address": "25 Kigali Avenue",
                "company_phone": "+250 780 123 456",
                "company_industry": "Technology",
                "company_website": "https://taylor.example",
                "password": "test-password-123",
                "confirm_password": "test-password-123",
            },
            follow=True,
        )

        self.assertRedirects(signup_response, "/recruiter/")
        recruiter = get_user_model().objects.get(email="taylor@workflow.example")
        self.assertEqual(recruiter.profile.role, Profile.Role.RECRUITER)
        membership = OrganizationMembership.objects.get(profile=recruiter.profile)
        organization = membership.organization
        self.assertEqual(organization.name, "Taylor Tech")
        self.assertEqual(organization.address, "25 Kigali Avenue")
        self.assertEqual(organization.contact_email, "taylor@workflow.example")
        self.assertEqual(organization.contact_name, "Taylor Recruiter")
        self.assertEqual(organization.created_by, recruiter)
        self.assertTrue(organization.activation_code.startswith("TAYLORTECH-"))
        self.assertContains(signup_response, organization.activation_code)
        self.assertTrue(signup_response.wsgi_request.user.is_authenticated)
        settings_response = self.client.get("/recruiter/settings/")
        self.assertContains(settings_response, organization.activation_code)
        self.assertContains(
            settings_response,
            f'readonly value="{organization.activation_code}"',
        )

        self.client.logout()
        login_response = self.client.post(
            "/accounts/login/",
            {
                "portal_type": "recruiter",
                "username": organization.activation_code.lower(),
                "password": "test-password-123",
            },
            follow=True,
        )
        self.assertRedirects(login_response, "/recruiter/")
        self.assertEqual(login_response.wsgi_request.user, recruiter)

    def test_unified_login_routes_each_account_type_to_its_workspace(self):
        self.student_user.email = "student@workflow.example"
        self.student_user.save(update_fields=["email"])
        self.coordinator.email = "coordinator@workflow.example"
        self.coordinator.save(update_fields=["email"])
        self.create_recruiter()
        admin = get_user_model().objects.create_superuser(
            username="workflow-admin",
            email="admin@workflow.example",
            password="test-password-123",
        )
        login_cases = [
            (self.student_user.email, "/student/"),
            (self.coordinator.email, "/coordinator/"),
            (self.organization.activation_code.lower(), "/recruiter/"),
            (admin.email, "/admin-dashboard/"),
        ]

        for identifier, workspace in login_cases:
            with self.subTest(workspace=workspace):
                self.client.logout()
                login_response = self.client.post(
                    "/accounts/login/",
                    {
                        "username": identifier,
                        "password": "test-password-123",
                    },
                )
                self.assertEqual(login_response.status_code, 302)
                self.assertRedirects(self.client.get("/"), workspace)

    def test_coordinator_sees_recruiter_contact_and_login_code_not_password(self):
        recruiter = get_user_model().objects.create_user(
            username="listed-recruiter",
            email="listed@workflow.example",
            password="secret-recruiter-password",
            first_name="Casey",
            last_name="Recruiter",
        )
        recruiter.profile.role = Profile.Role.RECRUITER
        recruiter.profile.save(update_fields=["role", "updated_at"])
        OrganizationMembership.objects.create(
            organization=self.organization,
            profile=recruiter.profile,
        )
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/organizations/")

        self.assertContains(response, self.organization.activation_code)
        self.assertContains(response, "listed@workflow.example")
        self.assertContains(response, "Casey Recruiter")
        self.assertNotContains(response, "secret-recruiter-password")

    def test_self_signup_does_not_claim_an_existing_organization_by_name(self):
        response = self.client.post(
            "/accounts/signup/",
            {
                "account_type": "recruiter",
                "full_name": "Jordan Recruiter",
                "email": "jordan@workflow.example",
                "company_name": self.organization.name.lower(),
                "company_address": "26 Kigali Avenue",
                "password": "test-password-123",
                "confirm_password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An organization with this name already exists.")
        self.assertFalse(
            get_user_model().objects.filter(email="jordan@workflow.example").exists()
        )

    def test_ambiguous_organization_code_does_not_select_a_recruiter(self):
        user_model = get_user_model()
        for index in range(2):
            recruiter = user_model.objects.create_user(
                username=f"ambiguous-recruiter-{index}",
                email=f"ambiguous-{index}@workflow.example",
                password="test-password-123",
            )
            recruiter.profile.role = Profile.Role.RECRUITER
            recruiter.profile.save(update_fields=["role", "updated_at"])
            OrganizationMembership.objects.create(
                organization=self.organization,
                profile=recruiter.profile,
            )

        code_response = self.client.post(
            "/accounts/login/",
            {
                "portal_type": "recruiter",
                "username": self.organization.activation_code,
                "password": "test-password-123",
            },
        )

        self.assertEqual(code_response.status_code, 200)
        self.assertFalse(code_response.wsgi_request.user.is_authenticated)

        email_response = self.client.post(
            "/accounts/login/",
            {
                "portal_type": "recruiter",
                "username": "ambiguous-0@workflow.example",
                "password": "test-password-123",
            },
            follow=True,
        )

        self.assertRedirects(email_response, "/recruiter/")
        self.assertEqual(
            email_response.wsgi_request.user.email,
            "ambiguous-0@workflow.example",
        )

    def test_student_cannot_manage_opportunities(self):
        self.client.force_login(self.student_user)

        for path in [
            "/coordinator/opportunities/",
            "/coordinator/students/registry/",
            "/coordinator/analytics/",
            "/coordinator/guidance/",
            "/recruiter/settings/",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 403)

    def test_recruiter_listing_waits_for_coordinator_approval(self):
        recruiter = self.create_recruiter()
        self.client.force_login(recruiter)

        form_response = self.client.get("/recruiter/internships/create/")
        self.assertNotContains(form_response, 'name="organization"')
        other_organization = Organization.objects.create(name="Unrelated Company")

        create_response = self.client.post(
            "/recruiter/internships/create/",
            {
                "organization": other_organization.pk,
                "title": "Community Data Intern",
                "description": "Help analyze community health data.",
                "slots": 2,
                "location": "Musanze",
                "closes_at": "",
                "status": Opportunity.Status.OPEN,
            },
        )

        self.assertRedirects(create_response, "/recruiter/internships/")
        opportunity = Opportunity.objects.get(title="Community Data Intern")
        self.assertEqual(opportunity.status, Opportunity.Status.PENDING)
        self.assertEqual(opportunity.created_by, recruiter)
        self.assertEqual(opportunity.organization, self.organization)

        self.client.force_login(self.student_user)
        browse_response = self.client.get("/student/opportunities/")
        self.assertNotContains(browse_response, "Community Data Intern")

        self.client.force_login(self.coordinator)
        approval_response = self.client.post(
            f"/coordinator/opportunities/{opportunity.pk}/review/",
            {"decision": Opportunity.Status.OPEN},
        )
        self.assertRedirects(approval_response, "/coordinator/opportunities/")
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.status, Opportunity.Status.OPEN)
        self.assertEqual(opportunity.reviewed_by, self.coordinator)
        self.assertIsNotNone(opportunity.reviewed_at)

        self.client.force_login(self.student_user)
        self.assertContains(
            self.client.get("/student/opportunities/"),
            "Community Data Intern",
        )

    def test_recruiter_edits_require_approval_again(self):
        recruiter = self.create_recruiter()
        self.opportunity.reviewed_by = self.coordinator
        self.opportunity.save(update_fields=["reviewed_by", "updated_at"])
        self.client.force_login(recruiter)

        response = self.client.post(
            f"/recruiter/internships/{self.opportunity.pk}/edit/",
            {
                "title": "Updated Software Internship",
                "description": "Updated role details.",
                "slots": 1,
                "location": "Kigali",
                "closes_at": "",
            },
        )

        self.assertRedirects(response, "/recruiter/internships/")
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.title, "Updated Software Internship")
        self.assertEqual(self.opportunity.status, Opportunity.Status.PENDING)
        self.assertIsNone(self.opportunity.reviewed_by)

    def test_recruiter_can_extend_deadline_of_a_closed_listing(self):
        recruiter = self.create_recruiter()
        closed_opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Closed Software Internship",
            description="A listing whose deadline passed.",
            status=Opportunity.Status.CLOSED,
            closes_at=timezone.now() - timedelta(days=1),
            created_by=recruiter,
        )
        self.client.force_login(recruiter)

        listing_response = self.client.get("/recruiter/internships/")
        self.assertContains(
            listing_response,
            f'href="/recruiter/internships/{closed_opportunity.pk}/edit/"',
        )
        self.assertContains(listing_response, "Edit details or extend the deadline")
        self.assertContains(
            self.client.get(
                f"/recruiter/internships/{closed_opportunity.pk}/edit/"
            ),
            "Changes to a published listing must be approved by a coordinator",
        )

        new_deadline = timezone.localtime(
            timezone.now() + timedelta(days=14)
        ).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(
            f"/recruiter/internships/{closed_opportunity.pk}/edit/",
            {
                "title": closed_opportunity.title,
                "description": closed_opportunity.description,
                "slots": closed_opportunity.slots,
                "location": closed_opportunity.location,
                "closes_at": new_deadline,
            },
        )

        self.assertRedirects(response, "/recruiter/internships/")
        closed_opportunity.refresh_from_db()
        self.assertEqual(closed_opportunity.status, Opportunity.Status.PENDING)
        self.assertGreater(closed_opportunity.closes_at, timezone.now())

    def test_recruiter_can_archive_and_restore_without_losing_applications(self):
        recruiter = self.create_recruiter()
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
        )
        self.client.force_login(recruiter)

        archive_response = self.client.post(
            f"/recruiter/internships/{self.opportunity.pk}/archive/",
            follow=True,
        )

        self.assertContains(archive_response, "Archived positions")
        self.assertContains(archive_response, "Restore position")
        self.opportunity.refresh_from_db()
        self.assertTrue(self.opportunity.is_archived)
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())

        self.client.force_login(self.student_user)
        self.assertNotContains(
            self.client.get("/student/opportunities/"),
            self.opportunity.title,
        )
        self.assertEqual(
            self.client.get(
                f"/student/opportunities/{self.opportunity.pk}/"
            ).status_code,
            404,
        )

        self.client.force_login(recruiter)
        restore_response = self.client.post(
            f"/recruiter/internships/{self.opportunity.pk}/restore/",
            follow=True,
        )

        self.assertContains(restore_response, "Current listings")
        self.opportunity.refresh_from_db()
        self.assertFalse(self.opportunity.is_archived)
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())
        self.client.force_login(self.student_user)
        self.assertContains(
            self.client.get("/student/opportunities/"),
            self.opportunity.title,
        )

    def test_archived_pending_listing_leaves_coordinator_review_queue(self):
        recruiter = self.create_recruiter()
        pending_opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Pending Archived Internship",
            description="This listing has been archived by the recruiter.",
            status=Opportunity.Status.PENDING,
            created_by=recruiter,
        )
        self.client.force_login(recruiter)
        self.client.post(
            f"/recruiter/internships/{pending_opportunity.pk}/archive/"
        )

        self.client.force_login(self.coordinator)
        response = self.client.get("/coordinator/opportunities/")

        pending_ids = {
            opportunity.pk
            for opportunity in response.context["pending_opportunities"]
        }
        self.assertNotIn(pending_opportunity.pk, pending_ids)
        self.assertContains(
            response,
            "Archived (Pending coordinator approval)",
        )

    def test_recruiter_with_multiple_organizations_cannot_create_listing(self):
        recruiter = self.create_recruiter()
        second_organization = Organization.objects.create(name="Second Company")
        OrganizationMembership.objects.create(
            organization=second_organization,
            profile=recruiter.profile,
        )
        self.client.force_login(recruiter)

        response = self.client.get("/recruiter/internships/create/")

        self.assertEqual(response.status_code, 403)

    def test_expired_open_listing_is_closed_and_hidden_from_students(self):
        expired_opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Expired Internship",
            description="This deadline has passed.",
            status=Opportunity.Status.OPEN,
            closes_at=timezone.now() - timedelta(minutes=1),
        )
        self.client.force_login(self.student_user)

        response = self.client.get("/student/opportunities/")

        self.assertNotContains(response, "Expired Internship")
        expired_opportunity.refresh_from_db()
        self.assertEqual(expired_opportunity.status, Opportunity.Status.CLOSED)

    def test_recruiter_closing_time_uses_kigali_timezone(self):
        form = RecruiterOpportunityForm(
            data={
                "title": "Kigali Deadline Test",
                "description": "A test listing.",
                "slots": 1,
                "location": "Kigali",
                "closes_at": "2099-06-01T10:30",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["closes_at"].utcoffset(),
            timedelta(hours=2),
        )

    def test_coordinator_rejection_requires_a_reason(self):
        recruiter = self.create_recruiter()
        opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Pending Listing",
            description="Awaiting review.",
            status=Opportunity.Status.PENDING,
            created_by=recruiter,
        )
        self.client.force_login(self.coordinator)

        invalid_response = self.client.post(
            f"/coordinator/opportunities/{opportunity.pk}/review/",
            {"decision": Opportunity.Status.REJECTED},
        )
        self.assertRedirects(invalid_response, "/coordinator/opportunities/")
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.status, Opportunity.Status.PENDING)

        rejection_response = self.client.post(
            f"/coordinator/opportunities/{opportunity.pk}/review/",
            {
                "decision": Opportunity.Status.REJECTED,
                "rejection_reason": "Please include the work schedule.",
            },
        )
        self.assertRedirects(rejection_response, "/coordinator/opportunities/")
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.status, Opportunity.Status.REJECTED)
        self.assertEqual(
            opportunity.rejection_reason,
            "Please include the work schedule.",
        )

    def test_coordinator_sees_full_recruiter_listing_details_and_edit_button(self):
        recruiter = self.create_recruiter()
        description = (
            "This complete listing description should be visible without opening "
            "an edit page. It includes all of the role details for review."
        )
        opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Full Details Internship",
            description=description,
            location="Kigali",
            slots=2,
            status=Opportunity.Status.PENDING,
            created_by=recruiter,
            closes_at=timezone.now() + timedelta(days=4),
        )
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/opportunities/")

        self.assertContains(response, description)
        self.assertContains(response, "Available slots")
        self.assertContains(response, "Kigali")
        self.assertContains(response, "Submitted by")
        self.assertContains(response, "Edit listing")
        self.assertContains(
            response,
            f'href="/coordinator/opportunities/{opportunity.pk}/edit/"',
        )
        self.assertNotContains(response, "Review details")

    def test_coordinator_can_hide_published_listing_from_students(self):
        self.client.force_login(self.coordinator)
        listing_response = self.client.get("/coordinator/opportunities/")
        self.assertContains(
            listing_response,
            "Hide this internship listing from students?",
        )
        self.assertContains(
            listing_response,
            "Delete this internship listing permanently?",
        )

        response = self.client.post(
            f"/coordinator/opportunities/{self.opportunity.pk}/hide/",
            follow=True,
        )

        self.assertContains(response, "Internship listing hidden from students.")
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.status, Opportunity.Status.HIDDEN)
        self.assertContains(response, "Unhide")
        self.client.force_login(self.student_user)
        self.assertNotContains(
            self.client.get("/student/opportunities/"),
            self.opportunity.title,
        )

        self.client.force_login(self.coordinator)
        unhide_response = self.client.post(
            f"/coordinator/opportunities/{self.opportunity.pk}/unhide/",
            follow=True,
        )
        self.assertContains(
            unhide_response,
            "Internship listing is visible to students.",
        )
        self.opportunity.refresh_from_db()
        self.assertEqual(self.opportunity.status, Opportunity.Status.OPEN)
        self.client.force_login(self.student_user)
        self.assertContains(
            self.client.get("/student/opportunities/"),
            self.opportunity.title,
        )

    def test_expired_hidden_listing_cannot_be_unhidden(self):
        opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Expired Hidden Listing",
            description="Its closing date has passed.",
            status=Opportunity.Status.HIDDEN,
            closes_at=timezone.now() - timedelta(minutes=1),
        )
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/opportunities/{opportunity.pk}/unhide/",
            follow=True,
        )

        self.assertContains(response, "closing date has passed")
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.status, Opportunity.Status.CLOSED)

    def test_coordinator_can_delete_listing_without_student_activity(self):
        opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Unused Listing",
            description="No applicants or questions.",
            status=Opportunity.Status.PENDING,
        )
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/opportunities/{opportunity.pk}/delete/",
            follow=True,
        )

        self.assertContains(response, "Internship listing deleted.")
        self.assertContains(response, "flash-message-success")
        self.assertContains(response, "Completed successfully")
        self.assertFalse(Opportunity.objects.filter(pk=opportunity.pk).exists())

    def test_coordinator_cannot_delete_listing_with_applications(self):
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
        )
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/opportunities/{self.opportunity.pk}/delete/",
            follow=True,
        )

        self.assertContains(
            response,
            "This listing has student activity and cannot be deleted.",
        )
        self.assertTrue(Opportunity.objects.filter(pk=self.opportunity.pk).exists())
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())

    def test_non_coordinator_cannot_hide_or_delete_listing(self):
        self.client.force_login(self.student_user)

        for action in ["hide", "unhide", "delete"]:
            with self.subTest(action=action):
                response = self.client.post(
                    f"/coordinator/opportunities/{self.opportunity.pk}/{action}/"
                )
                self.assertEqual(response.status_code, 403)

    def test_recruiter_cannot_edit_another_organizations_listing(self):
        other_organization = Organization.objects.create(name="Other Company")
        recruiter = self.create_recruiter(
            username="other-company-recruiter",
            organization=other_organization,
        )
        self.client.force_login(recruiter)

        response = self.client.get(
            f"/recruiter/internships/{self.opportunity.pk}/edit/"
        )

        self.assertEqual(response.status_code, 404)
        for action in ["archive", "restore"]:
            with self.subTest(action=action):
                response = self.client.post(
                    f"/recruiter/internships/{self.opportunity.pk}/{action}/"
                )
                self.assertEqual(response.status_code, 404)

    def test_students_can_ask_questions_and_recruiters_answer_publicly(self):
        recruiter = self.create_recruiter()
        self.client.force_login(self.student_user)

        question_response = self.client.post(
            f"/student/opportunities/{self.opportunity.pk}/questions/",
            {"question": "Can this internship be done remotely?"},
        )
        self.assertRedirects(
            question_response,
            f"/student/opportunities/{self.opportunity.pk}/",
        )
        question = InternshipQuestion.objects.get(opportunity=self.opportunity)
        self.assertEqual(question.student, self.student)

        invalid_question_response = self.client.post(
            f"/student/opportunities/{self.opportunity.pk}/questions/",
            {"question": "Please email me at student@example.com"},
        )
        self.assertEqual(invalid_question_response.status_code, 200)
        self.assertContains(
            invalid_question_response,
            "email addresses and phone numbers are not allowed",
        )
        self.assertEqual(InternshipQuestion.objects.count(), 1)

        viewer_user = get_user_model().objects.create_user(
            username="public-question-viewer",
            password="test-password-123",
        )
        Student.objects.create(
            profile=viewer_user.profile,
            student_number="S-PUBLIC-VIEWER",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.client.force_login(recruiter)
        self.assertContains(
            self.client.get("/recruiter/questions/"),
            "Can this internship be done remotely?",
        )
        invalid_answer_response = self.client.post(
            f"/recruiter/questions/{question.pk}/answer/",
            {"answer": "Email me at recruiter@example.com"},
        )
        self.assertRedirects(
            invalid_answer_response,
            "/recruiter/questions/",
        )
        question.refresh_from_db()
        self.assertFalse(question.answer)

        answer_response = self.client.post(
            f"/recruiter/questions/{question.pk}/answer/",
            {"answer": "Yes, this role can be done remotely."},
        )
        self.assertRedirects(answer_response, "/recruiter/questions/")
        question.refresh_from_db()
        self.assertEqual(question.answer, "Yes, this role can be done remotely.")
        self.assertEqual(question.answered_by, recruiter)
        self.assertIsNotNone(question.answered_at)

        self.client.force_login(viewer_user)
        public_detail = self.client.get(
            f"/student/opportunities/{self.opportunity.pk}/"
        )
        self.assertContains(public_detail, "Can this internship be done remotely?")
        self.assertContains(public_detail, "Yes, this role can be done remotely.")
        self.assertNotContains(public_detail, "verified-student")

    def test_internship_request_can_be_invited_into_normal_application(self):
        recruiter = self.create_recruiter()
        self.client.force_login(self.student_user)

        request_response = self.client.post(
            "/student/internship-requests/",
            {
                "organization": self.organization.pk,
                "message": "I am looking for a software engineering internship.",
            },
        )

        self.assertRedirects(request_response, "/student/opportunities/")
        internship_request = InternshipRequest.objects.get(student=self.student)
        self.assertEqual(internship_request.status, InternshipRequest.Status.PENDING)
        self.assertEqual(internship_request.organization, self.organization)

        self.client.force_login(recruiter)
        self.assertContains(
            self.client.get("/recruiter/requests/"),
            "software engineering internship",
        )
        response = self.client.post(
            f"/recruiter/requests/{internship_request.pk}/respond/",
            {
                "decision": InternshipRequest.Status.INVITED,
                "opportunity": self.opportunity.pk,
                "response": "We would like to invite you to apply.",
            },
        )

        self.assertRedirects(response, "/recruiter/requests/")
        internship_request.refresh_from_db()
        self.assertEqual(internship_request.status, InternshipRequest.Status.INVITED)
        self.assertEqual(
            internship_request.invited_opportunity,
            self.opportunity,
        )
        application = Application.objects.get(
            student=self.student,
            opportunity=self.opportunity,
        )
        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertEqual(
            application.cover_letter,
            internship_request.message,
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student.profile,
                title="Internship invitation",
            ).exists()
        )

    def test_students_cannot_send_contact_details_or_more_than_three_requests(self):
        self.create_recruiter()
        self.client.force_login(self.student_user)
        for index in range(3):
            InternshipRequest.objects.create(
                student=self.student,
                organization=self.organization,
                message=f"Request {index}",
            )

        contact_response = self.client.post(
            "/student/internship-requests/",
            {
                "organization": self.organization.pk,
                "message": "Call me at 0781234567 about an internship.",
            },
        )
        self.assertEqual(contact_response.status_code, 200)
        self.assertContains(
            contact_response,
            "email addresses and phone numbers are not allowed",
        )
        self.assertEqual(InternshipRequest.objects.count(), 3)

        limit_response = self.client.post(
            "/student/internship-requests/",
            {
                "organization": self.organization.pk,
                "message": "I am looking for a software internship.",
            },
        )
        self.assertEqual(limit_response.status_code, 200)
        self.assertContains(limit_response, "at most 3 internship requests")
        self.assertEqual(InternshipRequest.objects.count(), 3)

    def test_pending_student_cannot_browse_or_apply(self):
        pending_user = get_user_model().objects.create_user(
            username="pending-applicant",
            password="test-password-123",
        )
        Student.objects.create(profile=pending_user.profile)
        self.client.force_login(pending_user)

        response = self.client.get("/student/opportunities/")

        self.assertRedirects(response, "/accounts/verification/")
        question_response = self.client.post(
            f"/student/opportunities/{self.opportunity.pk}/questions/",
            {"question": "Can I apply?"},
        )
        request_response = self.client.post(
            "/student/internship-requests/",
            {
                "organization": self.organization.pk,
                "message": "I am looking for an internship.",
            },
        )
        self.assertRedirects(question_response, "/accounts/verification/")
        self.assertRedirects(request_response, "/accounts/verification/")
        self.assertFalse(InternshipQuestion.objects.exists())
        self.assertFalse(InternshipRequest.objects.exists())
        self.assertFalse(
            Application.objects.filter(
                student__profile__user=pending_user
            ).exists()
        )

    def test_verified_student_can_browse_and_apply_once(self):
        self.client.force_login(self.student_user)

        browse_response = self.client.get("/student/opportunities/")
        self.assertContains(browse_response, "Software Intern")
        self.assertContains(browse_response, 'class="opportunity-calendar"')
        self.assertContains(browse_response, "Closing date")
        self.assertContains(browse_response, "Workflow Company")

        application_url = f"/student/opportunities/{self.opportunity.pk}/apply/"
        first_response = self.client.post(
            application_url,
            {"cover_letter": "I am interested in this role."},
        )
        self.assertRedirects(
            first_response,
            f"/student/opportunities/{self.opportunity.pk}/",
        )
        second_response = self.client.post(
            application_url,
            {"cover_letter": "A duplicate application."},
        )
        self.assertRedirects(
            second_response,
            f"/student/opportunities/{self.opportunity.pk}/",
        )
        self.assertEqual(
            Application.objects.filter(
                student=self.student,
                opportunity=self.opportunity,
            ).count(),
            1,
        )

    def test_application_submission_message_explains_next_steps(self):
        self.client.force_login(self.student_user)

        response = self.client.post(
            f"/student/opportunities/{self.opportunity.pk}/apply/",
            {"cover_letter": "I am interested in this role."},
            follow=True,
        )

        self.assertContains(response, "flash-message-success")
        self.assertContains(response, "Completed successfully")
        self.assertContains(response, "Software Intern was submitted successfully.")
        self.assertContains(response, "coordinator and recruiter")
        self.assertContains(response, "Visit My Applications to follow its status.")

    def test_application_documents_are_grouped_and_shared_with_authorized_users(self):
        cover_content = b"cover letter file"
        recommendation_content = b"recommendation letter file"
        self.student_user.email = "applicant@workflow.example"
        self.student_user.first_name = "Workflow"
        self.student_user.last_name = "Applicant"
        self.student_user.save(update_fields=["email", "first_name", "last_name"])
        self.student.school = "Workflow University"
        self.student.program = "Software Engineering"
        self.student.cohort = "2026"
        self.student.save(update_fields=["school", "program", "cohort"])
        recruiter = self.create_recruiter()

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.student_user)
                response = self.client.post(
                    f"/student/opportunities/{self.opportunity.pk}/apply/",
                    {
                        "cover_letter": "I am interested in this role.",
                        "cover_letter_file": SimpleUploadedFile(
                            "cover-letter.pdf",
                            cover_content,
                            content_type="application/pdf",
                        ),
                        "recommendation_letter": SimpleUploadedFile(
                            "recommendation.docx",
                            recommendation_content,
                            content_type=(
                                "application/vnd.openxmlformats-officedocument."
                                "wordprocessingml.document"
                            ),
                        ),
                    },
                )
                self.assertRedirects(
                    response,
                    f"/student/opportunities/{self.opportunity.pk}/",
                )
                application = Application.objects.get(
                    student=self.student,
                    opportunity=self.opportunity,
                )
                self.assertIn(
                    f"opportunity-{self.opportunity.pk}",
                    application.cover_letter_file.name,
                )
                self.assertTrue(
                    application.cover_letter_file.storage.exists(
                        application.cover_letter_file.name
                    )
                )

                self.client.logout()
                self.client.force_login(self.coordinator)
                coordinator_response = self.client.get(
                    "/coordinator/applications/"
                )
                self.assertContains(
                    coordinator_response,
                    "applicant@workflow.example",
                )
                self.assertContains(
                    coordinator_response,
                    "Workflow University",
                )
                self.assertContains(
                    coordinator_response,
                    "Download recommendation letter",
                )
                cover_download = self.client.get(
                    f"/applications/{application.pk}/documents/cover-letter/"
                )
                self.assertEqual(cover_download.status_code, 200)
                self.assertEqual(
                    b"".join(cover_download.streaming_content),
                    cover_content,
                )
                cover_download.close()

                self.client.logout()
                self.client.force_login(recruiter)
                recruiter_response = self.client.get("/recruiter/applicants/")
                self.assertContains(
                    recruiter_response,
                    "applicant@workflow.example",
                )
                self.assertContains(
                    recruiter_response,
                    "Workflow University",
                )
                recommendation_download = self.client.get(
                    f"/applications/{application.pk}/documents/"
                    "recommendation-letter/"
                )
                self.assertEqual(recommendation_download.status_code, 200)
                self.assertEqual(
                    b"".join(recommendation_download.streaming_content),
                    recommendation_content,
                )
                recommendation_download.close()

                other_organization = Organization.objects.create(
                    name="Other Workflow Company"
                )
                other_recruiter = self.create_recruiter(
                    username="other-workflow-recruiter",
                    organization=other_organization,
                )
                self.client.logout()
                self.client.force_login(other_recruiter)
                denied_response = self.client.get(
                    f"/applications/{application.pk}/documents/cover-letter/"
                )
                self.assertEqual(denied_response.status_code, 403)

    def test_application_file_uploads_validate_extension_and_size(self):
        unsupported_file_form = ApplicationForm(
            data={"cover_letter": "Interested"},
            files={
                "cover_letter_file": SimpleUploadedFile(
                    "cover-letter.txt",
                    b"not an allowed file type",
                )
            },
        )
        self.assertFalse(unsupported_file_form.is_valid())
        self.assertIn("cover_letter_file", unsupported_file_form.errors)

        oversized_file_form = ApplicationForm(
            data={"cover_letter": "Interested"},
            files={
                "recommendation_letter": SimpleUploadedFile(
                    "recommendation.pdf",
                    b"x" * (10 * 1024 * 1024 + 1),
                )
            },
        )
        self.assertFalse(oversized_file_form.is_valid())
        self.assertIn("recommendation_letter", oversized_file_form.errors)

    def test_recruiter_decision_requires_rejection_reason_or_acceptance_letter(self):
        rejection_form = RecruiterApplicationReviewForm(
            data={
                "status": Application.Status.REJECTED,
                "rejection_reason": " ",
            },
        )
        self.assertFalse(rejection_form.is_valid())
        self.assertIn("rejection_reason", rejection_form.errors)

        acceptance_form = RecruiterApplicationReviewForm(
            data={
                "status": Application.Status.ACCEPTED,
                "acceptance_letter": " ",
            },
        )
        self.assertFalse(acceptance_form.is_valid())
        self.assertIn("acceptance_letter", acceptance_form.errors)

        invalid_placement_dates_form = RecruiterApplicationReviewForm(
            data={
                "status": Application.Status.ACCEPTED,
                "acceptance_letter": "Offer details.",
                "placement_start_date": "2027-03-01",
                "placement_end_date": "2027-02-01",
                "placement_status": Placement.Status.UPCOMING,
            },
        )
        self.assertFalse(invalid_placement_dates_form.is_valid())
        self.assertIn("placement_end_date", invalid_placement_dates_form.errors)

    def test_recruiter_decision_letter_file_validates_type_and_size(self):
        data = {
            "status": Application.Status.ACCEPTED,
            "acceptance_letter": "Offer details.",
        }
        unsupported_file_form = RecruiterApplicationReviewForm(
            data=data,
            files={
                "decision_letter_file": SimpleUploadedFile(
                    "offer.txt",
                    b"not an allowed file type",
                )
            },
        )
        self.assertFalse(unsupported_file_form.is_valid())
        self.assertIn("decision_letter_file", unsupported_file_form.errors)

        oversized_file_form = RecruiterApplicationReviewForm(
            data=data,
            files={
                "decision_letter_file": SimpleUploadedFile(
                    "offer.pdf",
                    b"x" * (10 * 1024 * 1024 + 1),
                )
            },
        )
        self.assertFalse(oversized_file_form.is_valid())
        self.assertIn("decision_letter_file", oversized_file_form.errors)

    def test_recruiter_acceptance_letter_and_file_reach_applicant(self):
        recruiter = self.create_recruiter()
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
        )
        offer_details = (
            "Start date: 1 February 2027. Duration: three months. "
            "Location: Kigali. Reply by 15 January 2027."
        )
        letter_content = b"Signed internship offer"

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(recruiter)
                missing_details_response = self.client.post(
                    f"/recruiter/applicants/{application.pk}/review/",
                    {"status": Application.Status.ACCEPTED},
                    follow=True,
                )
                self.assertContains(
                    missing_details_response,
                    "Add the acceptance letter and offer details",
                )
                application.refresh_from_db()
                self.assertEqual(application.status, Application.Status.SUBMITTED)

                recruiter_response = self.client.post(
                    f"/recruiter/applicants/{application.pk}/review/",
                    {
                        "status": Application.Status.ACCEPTED,
                        "acceptance_letter": offer_details,
                        "placement_start_date": "2027-02-01",
                        "placement_end_date": "2027-04-30",
                        "placement_status": Placement.Status.UPCOMING,
                        "decision_letter_file": SimpleUploadedFile(
                            "signed-offer.pdf",
                            letter_content,
                            content_type="application/pdf",
                        ),
                    },
                    follow=True,
                )
                self.assertContains(recruiter_response, offer_details)
                self.assertContains(recruiter_response, "Download signed decision letter")

                application.refresh_from_db()
                self.assertEqual(application.acceptance_letter, offer_details)
                self.assertEqual(
                    application.placement.start_date.isoformat(),
                    "2027-02-01",
                )
                self.assertEqual(
                    application.placement.end_date.isoformat(),
                    "2027-04-30",
                )
                self.assertEqual(
                    application.placement.status,
                    Placement.Status.UPCOMING,
                )
                self.assertTrue(
                    application.decision_letter_file.storage.exists(
                        application.decision_letter_file.name
                    )
                )
                notification = Notification.objects.get(
                    recipient=self.student.profile,
                    title="Application accepted",
                )
                self.assertIn("acceptance letter", notification.body.lower())
                self.assertIn("signed decision letter", notification.body.lower())

                self.client.force_login(self.student_user)
                student_response = self.client.get("/student/applications/")
                self.assertContains(student_response, offer_details)
                download_response = self.client.get(
                    f"/applications/{application.pk}/documents/decision-letter/"
                )
                self.assertEqual(download_response.status_code, 200)
                self.assertEqual(
                    b"".join(download_response.streaming_content),
                    letter_content,
                )
                download_response.close()

                other_organization = Organization.objects.create(
                    name="Other Decision Letter Company"
                )
                other_recruiter = self.create_recruiter(
                    username="other-decision-letter-recruiter",
                    organization=other_organization,
                )
                self.client.force_login(other_recruiter)
                denied_response = self.client.get(
                    f"/applications/{application.pk}/documents/decision-letter/"
                )
                self.assertEqual(denied_response.status_code, 403)

    def test_recruiter_rejection_reason_is_shared_with_applicant(self):
        recruiter = self.create_recruiter()
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
        )
        rejection_reason = (
            "We selected candidates whose prior experience more closely matches "
            "the current project requirements."
        )
        self.client.force_login(recruiter)

        response = self.client.post(
            f"/recruiter/applicants/{application.pk}/review/",
            {
                "status": Application.Status.REJECTED,
                "rejection_reason": rejection_reason,
            },
            follow=True,
        )

        self.assertContains(response, rejection_reason)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.REJECTED)
        self.assertEqual(application.rejection_reason, rejection_reason)
        notification = Notification.objects.get(
            recipient=self.student.profile,
            title="Application rejected",
        )
        self.assertIn(rejection_reason, notification.body)

        self.client.force_login(self.student_user)
        student_response = self.client.get("/student/applications/")
        self.assertContains(student_response, rejection_reason)

    def test_recruiter_can_update_owned_placement_dates_and_status(self):
        recruiter = self.create_recruiter()
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
            status=Application.Status.ACCEPTED,
        )
        placement = Placement.objects.create(application=application)
        edit_url = f"/recruiter/placements/{placement.pk}/edit/"
        self.client.force_login(recruiter)

        page_response = self.client.get("/recruiter/applicants/")
        self.assertContains(page_response, "Save placement dates and status")

        invalid_response = self.client.post(
            edit_url,
            {
                "start_date": "2027-03-01",
                "end_date": "2027-02-01",
                "status": Placement.Status.ACTIVE,
            },
            follow=True,
        )
        self.assertContains(
            invalid_response,
            "The end date must be on or after the start date.",
        )
        placement.refresh_from_db()
        self.assertIsNone(placement.start_date)
        self.assertEqual(placement.status, Placement.Status.UPCOMING)

        update_response = self.client.post(
            edit_url,
            {
                "start_date": "2027-02-01",
                "end_date": "2027-04-30",
                "status": Placement.Status.ACTIVE,
            },
            follow=True,
        )
        self.assertContains(update_response, "Placement dates and status updated.")
        placement.refresh_from_db()
        self.assertEqual(placement.start_date.isoformat(), "2027-02-01")
        self.assertEqual(placement.end_date.isoformat(), "2027-04-30")
        self.assertEqual(placement.status, Placement.Status.ACTIVE)

        other_organization = Organization.objects.create(
            name="Other Placement Company",
        )
        other_recruiter = self.create_recruiter(
            username="other-placement-recruiter",
            organization=other_organization,
        )
        self.client.force_login(other_recruiter)
        denied_response = self.client.post(
            edit_url,
            {
                "start_date": "2027-02-01",
                "end_date": "2027-04-30",
                "status": Placement.Status.ACTIVE,
            },
        )
        self.assertEqual(denied_response.status_code, 404)

    def test_accepting_application_creates_upcoming_placement(self):
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
        )
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/applications/{application.pk}/review/",
            {"status": Application.Status.ACCEPTED},
        )

        self.assertRedirects(response, "/coordinator/applications/")
        placement = Placement.objects.get(application=application)
        self.assertEqual(placement.status, Placement.Status.UPCOMING)

    def test_accepted_application_cannot_be_rejected_after_placement_creation(self):
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
            status=Application.Status.ACCEPTED,
        )
        Placement.objects.create(application=application)
        self.client.force_login(self.coordinator)

        response = self.client.post(
            f"/coordinator/applications/{application.pk}/review/",
            {"status": Application.Status.REJECTED},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Update the placement instead")
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.ACCEPTED)

    def test_student_submits_report_for_active_placement(self):
        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
            status=Application.Status.ACCEPTED,
        )
        placement = Placement.objects.create(
            application=application,
            status=Placement.Status.ACTIVE,
        )
        self.client.force_login(self.student_user)

        response = self.client.post(
            "/student/reports/",
            {
                "placement": placement.pk,
                "title": "Week one",
                "content": "Completed onboarding.",
                "period_start": "2026-01-01",
                "period_end": "2026-01-07",
            },
        )

        self.assertRedirects(response, "/student/reports/")
        report = ProgressReport.objects.get(placement=placement)
        self.assertEqual(report.status, ProgressReport.Status.SUBMITTED)

        self.client.force_login(self.coordinator)
        review_response = self.client.post(
            f"/coordinator/reports/{report.pk}/review/"
        )
        self.assertRedirects(review_response, "/coordinator/reports/")
        report.refresh_from_db()
        self.assertEqual(report.status, ProgressReport.Status.REVIEWED)
        self.assertIsNotNone(report.reviewed_at)

    def test_superuser_has_separate_admin_dashboard(self):
        user_model = get_user_model()
        admin_user = user_model.objects.create_superuser(
            username="system-admin",
            email="admin@example.com",
            password="test-password-123",
        )
        self.create_recruiter()
        self.client.force_login(admin_user)

        root_response = self.client.get("/")
        self.assertRedirects(root_response, "/admin-dashboard/")
        response = self.client.get("/admin-dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "System administration")
        self.assertContains(response, "Accounts and roles")
        self.assertContains(response, "Organization recruiters")
        self.assertContains(response, "Operational overview")
        self.assertContains(response, "/admin/auth/user/add/")
        self.assertContains(response, "/admin/tracker/organization/add/")
        self.assertEqual(self.client.get("/coordinator/").status_code, 200)

    def test_admin_login_page_is_separate(self):
        response = self.client.get("/admin-portal/login/")

        self.assertContains(response, "System Admin Portal")
        self.assertContains(response, "System administrator access is reserved for superuser accounts.")
        self.assertNotContains(response, "Continue with Google")

    def test_coordinator_login_rejects_student_account(self):
        response = self.client.post(
            "/coordinator/login/",
            {
                "username": self.student_user.username,
                "password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_coordinator_can_sign_in_to_its_portal(self):
        response = self.client.post(
            "/coordinator/login/",
            {
                "username": self.coordinator.username,
                "password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/coordinator/").status_code, 200)

    def test_admin_login_rejects_coordinator_account(self):
        response = self.client.post(
            "/admin-portal/login/",
            {
                "username": self.coordinator.username,
                "password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_superuser_can_sign_in_to_admin_portal(self):
        admin_user = get_user_model().objects.create_superuser(
            username="portal-admin",
            email="portal-admin@example.com",
            password="test-password-123",
        )

        response = self.client.post(
            "/admin-portal/login/",
            {
                "username": admin_user.email,
                "password": "test-password-123",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/admin-dashboard/").status_code, 200)

    def test_coordinator_cannot_access_superuser_dashboard(self):
        self.client.force_login(self.coordinator)

        response = self.client.get("/admin-dashboard/")

        self.assertEqual(response.status_code, 403)
