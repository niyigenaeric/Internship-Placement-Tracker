import json
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from tracker.models import (
    Application,
    ApplicationStatusHistory,
    Document,
    InternshipRequest,
    Opportunity,
    Organization,
    OrganizationMembership,
    Placement,
    Profile,
    ProgressReport,
    Student,
)


@override_settings(
    CSRF_TRUSTED_ORIGINS=["https://app.example.test"],
    CORS_ALLOWED_ORIGINS=["https://app.example.test"],
)
class ApiAuthenticationTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.user = get_user_model().objects.create_user(
            username="student@example.test",
            email="student@example.test",
            password="secure-test-password",
            first_name="Test Student",
        )

    def test_api_returns_json_unauthorized_when_signed_out(self):
        response = self.client.get("/api/auth/me/")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Authentication credentials were not provided.")

    def test_login_requires_csrf_and_creates_session(self):
        rejected_without_csrf = self.client.post(
            "/api/auth/login/",
            data=json.dumps({
                "username": "student@example.test",
                "password": "secure-test-password",
            }),
            content_type="application/json",
            HTTP_ORIGIN="https://app.example.test",
        )
        self.assertEqual(rejected_without_csrf.status_code, 403)

        csrf_response = self.client.get(
            "/api/auth/csrf/",
            HTTP_ORIGIN="https://app.example.test",
        )
        self.assertEqual(csrf_response.status_code, 200)

        login_response = self.client.post(
            "/api/auth/login/",
            data=json.dumps({
                "username": "student@example.test",
                "password": "secure-test-password",
            }),
            content_type="application/json",
            HTTP_ORIGIN="https://app.example.test",
            HTTP_X_CSRFTOKEN=csrf_response.json()["csrfToken"],
        )

        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()["email"], self.user.email)
        self.assertEqual(login_response.json()["role"], "student")
        self.assertIn("sessionid", self.client.cookies)

        fresh_csrf = self.client.get("/api/auth/csrf/").json()["csrfToken"]
        logout_response = self.client.post(
            "/api/auth/logout/",
            HTTP_X_CSRFTOKEN=fresh_csrf,
            HTTP_ORIGIN="https://app.example.test",
        )
        self.assertEqual(logout_response.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_preflight_allows_only_the_configured_frontend_origin(self):
        response = self.client.options(
            "/api/auth/login/",
            HTTP_ORIGIN="https://app.example.test",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Access-Control-Allow-Origin"],
            "https://app.example.test",
        )
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")

    def test_login_rejects_bad_json_field_types(self):
        csrf_response = self.client.get("/api/auth/csrf/")
        response = self.client.post(
            "/api/auth/login/",
            data=json.dumps({"username": [], "password": "password"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_response.json()["csrfToken"],
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("must be strings", response.json()["detail"])

    def test_health_endpoint_is_available_without_authentication(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class StudentApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(
            username="student@example.test",
            email="student@example.test",
            password="secure-test-password",
            first_name="Test Student",
        )
        self.student = Student.objects.create(
            profile=self.user.profile,
            school="Example University",
            student_number="API-STUDENT-1",
            program="Computer Science",
            cohort="2026",
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        self.organization = Organization.objects.create(
            name="Example Organization",
        )
        recruiter = get_user_model().objects.create_user(
            username="recruiter@example.test",
            email="recruiter@example.test",
            password="secure-test-password",
        )
        recruiter.profile.role = Profile.Role.RECRUITER
        recruiter.profile.save(update_fields=["role", "updated_at"])
        OrganizationMembership.objects.create(
            organization=self.organization,
            profile=recruiter.profile,
        )
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Software Intern",
            description="Build useful software.",
            status=Opportunity.Status.OPEN,
            slots=2,
        )
        self.client.force_login(self.user)
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        storage_settings = override_settings(MEDIA_ROOT=media.name)
        storage_settings.enable()
        self.addCleanup(storage_settings.disable)

    def test_dashboard_and_student_data_are_scoped(self):
        response = self.client.get("/api/student/dashboard/")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["student"]["verification_status"], "verified")
        self.assertEqual(body["summary"]["open_opportunities"], 1)
        self.assertEqual(body["opportunities"][0]["id"], self.opportunity.pk)

    def test_pending_student_can_view_dashboard_but_not_student_features(self):
        self.student.verification_status = Student.VerificationStatus.PENDING
        self.student.save(update_fields=["verification_status", "updated_at"])

        dashboard = self.client.get("/api/student/dashboard/")
        opportunities = self.client.get("/api/student/opportunities/")

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(
            dashboard.json()["student"]["verification_status"],
            Student.VerificationStatus.PENDING,
        )
        self.assertEqual(opportunities.status_code, 403)

    def test_application_upload_and_question_use_existing_validation(self):
        response = self.client.post(
            f"/api/student/opportunities/{self.opportunity.pk}/apply/",
            {
                "cover_letter": "I am interested in this role.",
                "cover_letter_file": SimpleUploadedFile(
                    "cover.pdf",
                    b"%PDF-1.4 test document",
                    content_type="application/pdf",
                ),
            },
        )

        self.assertEqual(response.status_code, 201)
        application = Application.objects.get(student=self.student)
        self.assertEqual(application.cover_letter, "I am interested in this role.")
        self.assertTrue(application.cover_letter_file.name)
        self.assertTrue(
            ApplicationStatusHistory.objects.filter(
                application=application,
                new_status=Application.Status.SUBMITTED,
            ).exists()
        )

        duplicate = self.client.post(
            f"/api/student/opportunities/{self.opportunity.pk}/apply/",
            {"cover_letter": "Replacement text should not overwrite."},
        )
        self.assertEqual(duplicate.status_code, 200)
        self.assertFalse(duplicate.json()["created"])
        application.refresh_from_db()
        self.assertEqual(application.cover_letter, "I am interested in this role.")

        rejected_question = self.client.post(
            f"/api/student/opportunities/{self.opportunity.pk}/questions/",
            data=json.dumps({"question": "Email me at student@example.test"}),
            content_type="application/json",
        )
        self.assertEqual(rejected_question.status_code, 400)

        question = self.client.post(
            f"/api/student/opportunities/{self.opportunity.pk}/questions/",
            data=json.dumps({"question": "What skills should I highlight?"}),
            content_type="application/json",
        )
        self.assertEqual(question.status_code, 201)

    def test_request_limit_and_contact_validation_are_enforced(self):
        for _ in range(3):
            InternshipRequest.objects.create(
                student=self.student,
                organization=self.organization,
                message="Looking for an internship.",
            )

        over_limit = self.client.post(
            "/api/student/internship-requests/",
            data=json.dumps({
                "organization": self.organization.pk,
                "message": "Looking for an internship.",
            }),
            content_type="application/json",
        )
        self.assertEqual(over_limit.status_code, 429)

        blocked_contact = self.client.post(
            "/api/student/internship-requests/",
            data=json.dumps({
                "organization": self.organization.pk,
                "message": "Please call me at +250 788 123 456.",
            }),
            content_type="application/json",
        )
        self.assertEqual(blocked_contact.status_code, 400)

    def test_settings_upload_and_progress_reports_are_owner_scoped(self):
        settings_response = self.client.post(
            "/api/student/settings/",
            {
                "school": "Updated University",
                "student_number": "API-STUDENT-1",
                "program": "Information Systems",
                "cohort": "2027",
                "supporting_document": SimpleUploadedFile(
                    "school-proof.pdf",
                    b"%PDF-1.4 test document",
                    content_type="application/pdf",
                ),
            },
        )
        self.assertEqual(settings_response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.verification_status, Student.VerificationStatus.VERIFIED)
        self.assertEqual(
            self.student.school,
            "Updated University",
        )
        self.assertTrue(
            Document.objects.filter(
                owner=self.student.profile,
                document_type=Document.Type.SCHOOL_CHANGE_PROOF,
            ).exists()
        )

        application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
            status=Application.Status.ACCEPTED,
        )
        placement = Placement.objects.create(
            application=application,
            status=Placement.Status.ACTIVE,
        )
        report_response = self.client.post(
            "/api/student/reports/",
            data=json.dumps({
                "placement": placement.pk,
                "title": "First month",
                "content": "Completed onboarding and initial tasks.",
                "period_start": "2026-01-01",
                "period_end": "2026-01-31",
            }),
            content_type="application/json",
        )
        self.assertEqual(report_response.status_code, 201)
        self.assertEqual(ProgressReport.objects.count(), 1)

        invalid_report = self.client.post(
            "/api/student/reports/",
            data=json.dumps({
                "placement": placement.pk,
                "title": "Invalid period",
                "content": "This period is reversed.",
                "period_start": "2026-02-01",
                "period_end": "2026-01-31",
            }),
            content_type="application/json",
        )
        self.assertEqual(invalid_report.status_code, 400)
