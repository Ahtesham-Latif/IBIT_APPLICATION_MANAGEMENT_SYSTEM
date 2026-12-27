from datetime import date
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile as Upload
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Application, ApplicationType, User, WorkflowStep


def pdf():
    return Upload("a.pdf", b"%PDF-1.4 test")


class Flows(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        call_command("seed", verbosity=0)

    def login(self, name):
        self.assertTrue(self.client.login(username=name, password="Demo@12345"))

    def submit(self, code, **data):
        self.login("student")
        kind = ApplicationType.objects.get(code=code)
        response = self.client.post("/student/new/", {"type": kind.pk, "details": "x", **data})
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and response.context["form"].errors)
        app = Application.objects.latest("pk")
        self.assertRedirects(response, reverse("detail", args=[app.pk]))
        return app

    def act(self, user, app, action, status, **data):
        self.login(user)
        self.assertEqual(self.client.get(f"/application/{app.pk}/").status_code, 200)
        response = self.client.post(f"/application/{app.pk}/", {"action": action, **data})
        self.assertRedirects(response, reverse("detail", args=[app.pk]))
        app.refresh_from_db()
        self.assertEqual(app.status, status)

    def test_transcript(self):
        app = self.submit("transcript")
        self.act("faculty", app, "approve", "Pending Payment")
        self.act("student", app, "slip", "Pending Payment", slip=pdf())
        self.act("faculty", app, "reject_slip", "Pending Payment", remarks="unclear")
        self.act("student", app, "slip", "Pending Payment", slip=pdf())
        self.act("faculty", app, "verify", "Under Review")
        self.act("faculty", app, "approve", "Approved")
        self.act("faculty", app, "complete", "Completed")

    def test_medical_leave_and_return(self):
        app = self.submit("leave", leave_kind="medical", attachment=pdf())
        self.act("ps", app, "approve", "Submitted")   # blocked without the check
        self.act("ps", app, "return", "Returned", remarks="add dates")
        self.act("student", app, "resubmit", "Submitted", details="dates", leave_kind="medical")
        self.act("ps", app, "approve", "Under Review", health="on")
        self.act("record", app, "approve", "Approved")

    def test_withdrawal_deadline_and_cancel(self):
        app = self.submit("withdraw")
        self.act("student", app, "cancel", "Cancelled")
        ApplicationType.objects.filter(code="withdraw").update(deadline=date(2000, 1, 1))
        response = self.client.post("/student/new/", {"type": app.type_id, "details": "x"})
        self.assertContains(response, "The last date")

    def test_every_seeded_workflow_completes(self):
        staff_by_designation = {
            "ps": "ps", "ro": "record", "scc": "scc", "pc": "coordinator", "fc": "faculty"}
        for kind in ApplicationType.objects.prefetch_related("steps").order_by("code"):
            with self.subTest(application_type=kind.code):
                data = {"leave_kind": "indispensable", "attachment": pdf()} if kind.code == "leave" else {}
                if kind.attachment_required and kind.code != "leave":
                    data["attachment"] = pdf()
                app = self.submit(kind.code, **data)
                steps = list(kind.steps.all())
                for index, step in enumerate(steps):
                    username = staff_by_designation[step.designation]
                    expected = "Under Review" if index < len(steps) - 1 else "Approved"
                    if kind.fee and not app.paid and index == 0:
                        self.act(username, app, "approve", Application.PAYMENT)
                        self.act("student", app, "slip", Application.PAYMENT, slip=pdf())
                        next_step = steps[index + 1] if index + 1 < len(steps) else steps[-1]
                        self.act(staff_by_designation[next_step.designation], app, "verify", expected)
                    else:
                        self.act(username, app, "approve", expected)
                self.act(staff_by_designation[steps[-1].designation], app, "complete", Application.COMPLETED)

    def test_workflow_test_matrix_is_admin_only_and_persists_marks(self):
        steps = list(WorkflowStep.objects.order_by("pk"))
        self.login("admin")
        response = self.client.get("/manage/workflow-tests/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Application")
        self.assertContains(response, "Flow 1")
        self.client.post("/manage/workflow-tests/", {"tested_steps": [steps[0].pk]})
        steps[0].refresh_from_db()
        self.assertTrue(steps[0].tested)
        for step in steps[1:]:
            step.refresh_from_db()
            self.assertFalse(step.tested)
        self.login("student")
        self.assertEqual(self.client.get("/manage/workflow-tests/").status_code, 403)

    def test_every_screen_opens(self):
        app = self.submit("bonafide", attachment=pdf())
        admin = User.objects.get(username="admin")
        pages = {
            "student": [reverse("student_home"), reverse("new"),
                        f"{reverse('my_apps')}?status=Submitted"],
            "ps": [reverse("office_home"), reverse("pending"), reverse("monitor"),
                   reverse("detail", args=[app.pk]), reverse("file", args=[app.pk, "attachment"])],
            "admin": [reverse("manage_home"), reverse("types"),
                      reverse("edit_type", args=[app.type_id]), reverse("new_type"),
                      reverse("workflow_tests"), reverse("users"), reverse("new_user"),
                      reverse("edit_user", args=[admin.pk]), reverse("monitor")],
        }
        for user, urls in pages.items():
            self.login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, f"{user} {url}")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
