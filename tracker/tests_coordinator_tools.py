import csv
import io

from django.contrib.auth import get_user_model
from django.test import TestCase

from tracker.coordinator_helpers import csv_safe
from tracker.models import (
    Application,
    Opportunity,
    Organization,
    Placement,
    Profile,
    Student,
)

EXPORT_URLS = [
    "/coordinator/export/applications.csv",
    "/coordinator/export/placements.csv",
    "/coordinator/export/students.csv",
]
API_URLS = [
    "/coordinator/api/chart-data/",
    "/coordinator/api/live-counts/",
]


class CoordinatorToolsTestCase(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.coordinator = user_model.objects.create_user(
            username="tools-coordinator",
            password="test-password-123",
        )
        self.coordinator.profile.role = Profile.Role.COORDINATOR
        self.coordinator.profile.save(update_fields=["role", "updated_at"])
        self.organization = Organization.objects.create(name="Acme Labs")
        self.opportunity = Opportunity.objects.create(
            organization=self.organization,
            title="Data Intern",
            description="Analyse data.",
            slots=50,
            status=Opportunity.Status.OPEN,
            created_by=self.coordinator,
        )

    def make_student(self, username, number, **user_fields):
        user = get_user_model().objects.create_user(
            username=username,
            **user_fields,
        )
        student = Student.objects.create(
            profile=user.profile,
            student_number=number,
            verification_status=Student.VerificationStatus.VERIFIED,
        )
        return user, student

    def apply(self, student, status=Application.Status.SUBMITTED):
        return Application.objects.create(
            student=student,
            opportunity=self.opportunity,
            status=status,
        )


class AccessControlTests(CoordinatorToolsTestCase):
    def test_students_cannot_use_exports_or_api(self):
        student_user, _ = self.make_student("plain-student", "S-PLAIN")
        self.client.force_login(student_user)

        for url in EXPORT_URLS + API_URLS:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_anonymous_visitors_are_sent_to_login(self):
        for url in EXPORT_URLS + API_URLS:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("login", response["Location"])

    def test_exports_and_api_reject_post(self):
        self.client.force_login(self.coordinator)
        for url in EXPORT_URLS + API_URLS:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 405)


class CsvExportTests(CoordinatorToolsTestCase):
    def read_csv(self, response):
        text = response.content.decode("utf-8-sig")
        return list(csv.reader(io.StringIO(text)))

    def test_csv_safe_neutralises_formula_prefixes(self):
        for dangerous in [
            "=1+1",
            "+1",
            "-1",
            "@SUM(A1)",
            " =1+1",
            "\t=1+1",
            "\n=1+1",
        ]:
            with self.subTest(value=dangerous):
                self.assertTrue(csv_safe(dangerous).startswith("'"))
        self.assertEqual(csv_safe("Normal text"), "Normal text")
        self.assertEqual(csv_safe(None), "")

    def test_applications_export_is_csv_and_blocks_formula_injection(self):
        _, student = self.make_student(
            "evil-student",
            "S-EVIL",
            first_name="=CMD()",
            last_name="Student",
        )
        self.apply(student)
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/export/applications.csv")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment", response["Content-Disposition"])
        rows = self.read_csv(response)
        self.assertEqual(rows[0][0], "ID")
        self.assertEqual(len(rows), 2)
        for cell in rows[1]:
            self.assertFalse(cell.startswith("="), cell)
        self.assertIn("'=CMD() Student", rows[1])

    def test_applications_export_respects_status_filter(self):
        _, first = self.make_student("export-one", "S-ONE")
        _, second = self.make_student("export-two", "S-TWO")
        self.apply(first, Application.Status.SUBMITTED)
        self.apply(second, Application.Status.REJECTED)
        self.client.force_login(self.coordinator)

        response = self.client.get(
            "/coordinator/export/applications.csv", {"status": "rejected"}
        )

        rows = self.read_csv(response)
        self.assertEqual(len(rows), 2)
        self.assertIn("S-TWO", rows[1])

    def test_placements_and_students_exports_contain_records(self):
        _, student = self.make_student("placed-student", "S-PLACED")
        application = self.apply(student, Application.Status.ACCEPTED)
        Placement.objects.create(application=application)
        self.client.force_login(self.coordinator)

        placements = self.read_csv(self.client.get("/coordinator/export/placements.csv"))
        students = self.read_csv(self.client.get("/coordinator/export/students.csv"))

        self.assertEqual(len(placements), 2)
        self.assertIn("S-PLACED", placements[1])
        self.assertEqual(len(students), 2)
        self.assertIn("S-PLACED", students[1])


class JsonEndpointTests(CoordinatorToolsTestCase):
    def test_student_portal_apis_return_role_scoped_data(self):
        student_user, student = self.make_student("api-student", "S-API")
        application = self.apply(student)
        Placement.objects.create(application=application)
        self.client.force_login(student_user)

        opportunities = self.client.get("/api/opportunities/")
        applications = self.client.get("/api/applications/")
        placements = self.client.get("/api/placements/")
        me = self.client.get("/api/me/")

        self.assertEqual(opportunities.status_code, 200)
        self.assertEqual(opportunities["Cache-Control"], "no-store")
        opportunity_rows = opportunities.json()["opportunities"]
        self.assertEqual(len(opportunity_rows), 1)
        self.assertTrue(opportunity_rows[0]["applied"])

        self.assertEqual(applications.status_code, 200)
        self.assertEqual(len(applications.json()["applications"]), 1)
        self.assertEqual(placements.status_code, 200)
        self.assertEqual(len(placements.json()["placements"]), 1)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "student")
        self.assertEqual(me.json()["student"]["verification_status"], "verified")

    def test_api_endpoints_require_authentication(self):
        for url in [
            "/api/me/",
            "/api/opportunities/",
            "/api/applications/",
            "/api/placements/",
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("login", response["Location"])

    def test_api_endpoints_reject_post(self):
        self.client.force_login(self.coordinator)
        for url in [
            "/api/me/",
            "/api/opportunities/",
            "/api/applications/",
            "/api/placements/",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 405)

    def test_chart_data_summarises_live_records(self):
        _, student = self.make_student("chart-student", "S-CHART")
        self.apply(student)
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/api/chart-data/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        data = response.json()
        statuses = {row["key"]: row["value"] for row in data["applications_by_status"]}
        self.assertEqual(statuses["submitted"], 1)
        self.assertEqual(statuses["accepted"], 0)
        self.assertEqual(len(data["applications_by_month"]), 1)
        self.assertEqual(data["top_organizations"][0]["label"], "Acme Labs")
        self.assertEqual(data["top_organizations"][0]["value"], 1)

    def test_live_counts_follow_the_work_queue(self):
        self.client.force_login(self.coordinator)
        self.assertEqual(
            self.client.get("/coordinator/api/live-counts/").json()[
                "pending_student_count"
            ],
            0,
        )

        user = get_user_model().objects.create_user(
            username="waiting-student", password="test-password-123"
        )
        Student.objects.create(profile=user.profile, student_number="S-WAIT")

        counts = self.client.get("/coordinator/api/live-counts/").json()
        self.assertEqual(counts["pending_student_count"], 1)
        self.assertEqual(
            set(counts),
            {
                "pending_student_count",
                "pending_application_count",
                "pending_report_count",
                "pending_opportunity_count",
            },
        )


class ListPageTests(CoordinatorToolsTestCase):
    def test_sidebar_counts_are_available_on_every_coordinator_page(self):
        user = get_user_model().objects.create_user(
            username="waiting-student", password="test-password-123"
        )
        Student.objects.create(profile=user.profile, student_number="S-WAIT")
        self.client.force_login(self.coordinator)

        for path in [
            "/coordinator/applications/",
            "/coordinator/placements/",
            "/coordinator/reports/",
            "/coordinator/students/registry/",
            "/coordinator/analytics/",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["pending_student_count"], 1)

    def test_applications_page_filters_and_paginates(self):
        for index in range(25):
            _, student = self.make_student(f"bulk-{index}", f"S-BULK-{index:02d}")
            self.apply(student)
        self.client.force_login(self.coordinator)

        first_page = self.client.get("/coordinator/applications/")
        second_page = self.client.get("/coordinator/applications/", {"page": 2})

        self.assertEqual(len(first_page.context["applications"]), 20)
        self.assertEqual(len(second_page.context["applications"]), 5)
        self.assertContains(first_page, "Page 1 of 2")

        filtered = self.client.get(
            "/coordinator/applications/", {"q": "S-BULK-07", "status": "submitted"}
        )
        self.assertEqual(len(filtered.context["applications"]), 1)

        nothing = self.client.get("/coordinator/applications/", {"status": "accepted"})
        self.assertContains(nothing, "No applications match these filters.")

    def test_pagination_links_keep_the_active_filters(self):
        for index in range(25):
            _, student = self.make_student(f"keep-{index}", f"S-KEEP-{index:02d}")
            self.apply(student)
        self.client.force_login(self.coordinator)

        response = self.client.get(
            "/coordinator/applications/", {"status": "submitted"}
        )

        self.assertContains(response, "status=submitted&amp;page=2")

    def test_status_history_is_shown_to_the_coordinator(self):
        _, student = self.make_student("history-student", "S-HISTORY")
        application = self.apply(student)
        self.client.force_login(self.coordinator)
        self.client.post(
            f"/coordinator/applications/{application.pk}/review/",
            {"status": "under_review", "rejection_reason": ""},
        )

        response = self.client.get("/coordinator/applications/")

        self.assertContains(response, "Status history (1)")

    def test_student_directory_search(self):
        self.make_student("find-me", "S-FINDME")
        self.make_student("not-me", "S-OTHER")
        self.client.force_login(self.coordinator)

        response = self.client.get("/coordinator/students/registry/", {"q": "FINDME"})

        self.assertContains(response, "S-FINDME")
        self.assertNotContains(response, "S-OTHER")
