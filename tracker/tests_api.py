import json
from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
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
from tracker.recruiter_activation import hash_recruiter_invite_code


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
        self.recruiter = get_user_model().objects.create_user(
            username="recruiter@example.test",
            email="recruiter@example.test",
            password="secure-test-password",
        )
        self.recruiter.profile.role = Profile.Role.RECRUITER
        self.recruiter.profile.save(update_fields=["role", "updated_at"])
        OrganizationMembership.objects.create(
            organization=self.organization,
            profile=self.recruiter.profile,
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
        self.assertIn("no-store", response["Cache-Control"])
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

    def test_non_student_role_cannot_use_student_api(self):
        self.client.force_login(self.recruiter)

        response = self.client.get("/api/student/dashboard/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "Student access is required.")

        admin = get_user_model().objects.create_superuser(
            username="admin@example.test",
            email="admin@example.test",
            password="secure-test-password",
        )
        self.client.force_login(admin)
        admin_response = self.client.get("/api/student/dashboard/")
        self.assertEqual(admin_response.status_code, 403)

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

    def test_notification_read_is_restricted_to_current_student(self):
        other_user = get_user_model().objects.create_user(
            username="other-student@example.test",
            email="other-student@example.test",
            password="secure-test-password",
        )
        notification = Notification.objects.create(
            recipient=other_user.profile,
            title="Private notice",
            body="This belongs to another account.",
        )

        response = self.client.post(
            f"/api/student/notifications/{notification.pk}/read/",
        )

        self.assertEqual(response.status_code, 404)
        notification.refresh_from_db()
        self.assertIsNone(notification.read_at)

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


class RecruiterApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.client = Client()
        self.student_user = user_model.objects.create_user(
            username="applicant@example.test",
            email="applicant@example.test",
            password="secure-test-password",
            first_name="Test Applicant",
        )
        self.student = Student.objects.create(
            profile=self.student_user.profile,
            school="Example University",
            student_number="RECRUITER-API-1",
            program="Computer Science",
            cohort="2026",
        )
        self.organization = Organization.objects.create(
            name="Recruiter API Organization",
        )
        self.recruiter = user_model.objects.create_user(
            username="recruiter-api@example.test",
            email="recruiter-api@example.test",
            password="secure-test-password",
        )
        self.recruiter.profile.role = Profile.Role.RECRUITER
        self.recruiter.profile.save(update_fields=["role", "updated_at"])
        OrganizationMembership.objects.create(
            organization=self.organization,
            profile=self.recruiter.profile,
        )
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="API Software Internship",
            description="Build useful software.",
            status=Opportunity.Status.OPEN,
            slots=2,
        )
        self.application = Application.objects.create(
            student=self.student,
            opportunity=self.opportunity,
            cover_letter="I am interested in this role.",
        )
        self.client.force_login(self.recruiter)

    def test_recruiter_api_requires_recruiter_role_and_scopes_applications(self):
        other_organization = Organization.objects.create(
            name="Other Recruiter API Organization",
        )
        other_opportunity = Opportunity.objects.create(
            organization=other_organization,
            title="Private Internship",
            description="Private opportunity.",
            status=Opportunity.Status.OPEN,
        )
        Application.objects.create(
            student=self.student,
            opportunity=other_opportunity,
        )

        applications = self.client.get("/api/recruiter/applications/")

        self.assertEqual(applications.status_code, 200)
        self.assertEqual(
            [item["id"] for item in applications.json()["applications"]],
            [self.application.pk],
        )

        self.client.force_login(self.student_user)
        denied = self.client.get("/api/recruiter/dashboard/")
        self.assertEqual(denied.status_code, 403)

    def test_recruiter_decision_reuses_validation_and_creates_placement(self):
        invalid = self.client.post(
            f"/api/recruiter/applications/{self.application.pk}/decision/",
            data=json.dumps({
                "status": Application.Status.REJECTED,
                "rejection_reason": " ",
            }),
            content_type="application/json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("rejection_reason", invalid.json()["errors"])

        accepted = self.client.post(
            f"/api/recruiter/applications/{self.application.pk}/decision/",
            data=json.dumps({
                "status": Application.Status.ACCEPTED,
                "acceptance_letter": "We are pleased to offer you this internship.",
                "placement_start_date": "2026-07-01",
                "placement_end_date": "2026-12-01",
                "placement_status": Placement.Status.UPCOMING,
            }),
            content_type="application/json",
        )

        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(
            accepted.json()["application"]["status"],
            Application.Status.ACCEPTED,
        )
        self.assertEqual(
            accepted.json()["application"]["placement"]["start_date"],
            "2026-07-01",
        )
        self.assertTrue(
            ApplicationStatusHistory.objects.filter(
                application=self.application,
                new_status=Application.Status.ACCEPTED,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student.profile,
                title__icontains="application",
            ).exists()
        )

    def test_archiving_preserves_existing_applications_and_restores_listing(self):
        response = self.client.post(
            f"/api/recruiter/opportunities/{self.opportunity.pk}/archive/",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["opportunity"]["is_archived"])
        self.assertTrue(
            Application.objects.filter(
                pk=self.application.pk,
                opportunity=self.opportunity,
            ).exists()
        )
        restored = self.client.post(
            f"/api/recruiter/opportunities/{self.opportunity.pk}/restore/",
        )
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(restored.json()["opportunity"]["is_archived"])

    def test_created_listing_uses_linked_organization_and_waits_for_approval(self):
        response = self.client.post(
            "/api/recruiter/opportunities/new/",
            data=json.dumps({
                "title": "New API Internship",
                "description": "A new opportunity.",
                "slots": 3,
                "location": "Kigali",
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        opportunity = Opportunity.objects.get(title="New API Internship")
        self.assertEqual(opportunity.organization, self.organization)
        self.assertEqual(opportunity.created_by, self.recruiter)
        self.assertEqual(opportunity.status, Opportunity.Status.PENDING)

    def test_acceptance_cannot_exceed_opportunity_slots(self):
        self.opportunity.slots = 1
        self.opportunity.save(update_fields=["slots", "updated_at"])
        accepted_user = get_user_model().objects.create_user(
            username="already-accepted@example.test",
            email="already-accepted@example.test",
        )
        accepted_student = Student.objects.create(profile=accepted_user.profile)
        Application.objects.create(
            student=accepted_student,
            opportunity=self.opportunity,
            status=Application.Status.ACCEPTED,
        )

        response = self.client.post(
            f"/api/recruiter/applications/{self.application.pk}/decision/",
            data=json.dumps({
                "status": Application.Status.ACCEPTED,
                "acceptance_letter": "Offer details.",
                "placement_status": Placement.Status.UPCOMING,
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Application.objects.get(pk=self.application.pk).status, Application.Status.SUBMITTED)

    def test_recruiter_request_invitation_creates_normal_application(self):
        invited_user = get_user_model().objects.create_user(
            username="invitee@example.test",
            email="invitee@example.test",
        )
        invited_student = Student.objects.create(profile=invited_user.profile)
        internship_request = InternshipRequest.objects.create(
            student=invited_student,
            organization=self.organization,
            message="I am looking for a software internship.",
        )

        response = self.client.post(
            f"/api/recruiter/requests/{internship_request.pk}/respond/",
            data=json.dumps({
                "decision": InternshipRequest.Status.INVITED,
                "opportunity": self.opportunity.pk,
                "response": "",
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        application = Application.objects.get(student=invited_student)
        self.assertEqual(application.opportunity, self.opportunity)
        self.assertEqual(application.cover_letter, internship_request.message)
        self.assertTrue(
            ApplicationStatusHistory.objects.filter(
                application=application,
                note="Application created from a recruiter invitation.",
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=invited_student.profile,
                title="Internship invitation",
            ).exists()
        )

    def test_recruiter_question_answer_notifies_question_owner(self):
        question = InternshipQuestion.objects.create(
            opportunity=self.opportunity,
            student=self.student,
            question="What skills are useful?",
        )

        response = self.client.post(
            f"/api/recruiter/questions/{question.pk}/answer/",
            data=json.dumps({"answer": "Python and teamwork."}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        question.refresh_from_db()
        self.assertEqual(question.answer, "Python and teamwork.")
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student.profile,
                title="Your internship question was answered",
            ).exists()
        )

    def test_recruiter_cannot_edit_listing_from_unlinked_organization(self):
        other_organization = Organization.objects.create(name="Unlinked Organization")
        other_opportunity = Opportunity.objects.create(
            organization=other_organization,
            title="Unlinked Listing",
            description="Not owned by this recruiter.",
        )

        response = self.client.post(
            f"/api/recruiter/opportunities/{other_opportunity.pk}/",
            data=json.dumps({"title": "Changed"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        other_opportunity.refresh_from_db()
        self.assertEqual(other_opportunity.title, "Unlinked Listing")


class RecruiterActivationApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.organization = Organization.objects.create(
            name="Invited Recruiter Organization",
        )
        self.code = "invite-code-for-recruiter"
        self.invite = RecruiterInvite.objects.create(
            organization=self.organization,
            code_hash=hash_recruiter_invite_code(self.code),
            expires_at=timezone.now() + timedelta(days=1),
        )
        self.payload = {
            "code": self.code,
            "full_name": "Invitee Recruiter",
            "email": "invitee-recruiter@example.test",
            "password": "secure-test-password",
            "confirm_password": "secure-test-password",
        }

    def test_activation_creates_membership_and_consumes_code_once(self):
        response = self.client.post(
            "/api/auth/recruiter-activate/",
            data=json.dumps(self.payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], Profile.Role.RECRUITER)
        recruiter = get_user_model().objects.get(email=self.payload["email"])
        self.assertTrue(
            OrganizationMembership.objects.filter(
                organization=self.organization,
                profile=recruiter.profile,
            ).exists()
        )
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.used_by, recruiter)
        self.assertIsNotNone(self.invite.used_at)
        self.assertEqual(self.client.get("/api/auth/me/").json()["role"], "recruiter")

        already_signed_in = self.client.post(
            "/api/auth/recruiter-activate/",
            data=json.dumps(dict(self.payload, email="second-recruiter@example.test")),
            content_type="application/json",
        )
        self.assertEqual(already_signed_in.status_code, 409)

        self.client.logout()
        replay = dict(self.payload, email="second-recruiter@example.test")
        replay_response = self.client.post(
            "/api/auth/recruiter-activate/",
            data=json.dumps(replay),
            content_type="application/json",
        )
        self.assertEqual(replay_response.status_code, 400)
        self.assertIn("code", replay_response.json()["errors"])

    def test_expired_code_and_password_mismatch_do_not_create_accounts(self):
        self.invite.expires_at = timezone.now() - timedelta(seconds=1)
        self.invite.save(update_fields=["expires_at"])
        expired = self.client.post(
            "/api/auth/recruiter-activate/",
            data=json.dumps(self.payload),
            content_type="application/json",
        )
        self.assertEqual(expired.status_code, 400)
        self.assertIn("code", expired.json()["errors"])
        self.assertFalse(
            get_user_model().objects.filter(email=self.payload["email"]).exists()
        )

        self.invite.expires_at = timezone.now() + timedelta(days=1)
        self.invite.save(update_fields=["expires_at"])
        mismatched = dict(self.payload, confirm_password="different-password")
        response = self.client.post(
            "/api/auth/recruiter-activate/",
            data=json.dumps(mismatched),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("confirm_password", response.json()["errors"])
        self.assertFalse(
            get_user_model().objects.filter(email=self.payload["email"]).exists()
        )

    def test_activation_route_renders_legacy_template(self):
        response = self.client.get("/recruiter/activate/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Activate your recruiter account")
        self.assertContains(response, 'name="confirm_password"')

    def test_django_template_activation_uses_invite_and_logs_in(self):
        response = self.client.post(
            "/recruiter/activate/",
            self.payload,
        )

        self.assertRedirects(response, "/recruiter/")
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        self.assertEqual(response.wsgi_request.user.profile.role, Profile.Role.RECRUITER)


class RecruiterInvitationAdminTests(TestCase):
    def test_admin_generates_and_reveals_hashed_code_once(self):
        admin_user = get_user_model().objects.create_superuser(
            username="invite-admin@example.test",
            email="invite-admin@example.test",
            password="secure-test-password",
        )
        organization = Organization.objects.create(name="Admin Invite Organization")
        self.client.force_login(admin_user)
        expires_at = timezone.localtime(timezone.now() + timedelta(days=2))

        response = self.client.post(
            "/admin/tracker/recruiterinvite/add/",
            {
                "organization": organization.pk,
                "expires_at_0": expires_at.strftime("%Y-%m-%d"),
                "expires_at_1": expires_at.strftime("%H:%M:%S"),
                "_save": "Save",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "One-time recruiter activation code")
        content = response.content.decode()
        marker = "One-time recruiter activation code: "
        code = content.split(marker, 1)[1].split(". Share it securely", 1)[0]
        invite = RecruiterInvite.objects.get(organization=organization)
        self.assertEqual(invite.created_by, admin_user)
        self.assertEqual(invite.code_hash, hash_recruiter_invite_code(code))
        self.assertNotEqual(invite.code_hash, code)
