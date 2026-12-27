from datetime import date
from django.core.files.uploadedfile import SimpleUploadedFile as Upload
from django.core.management import call_command
from django.test import TestCase, override_settings
from tempfile import mkdtemp
from .models import Application, ApplicationType


def pdf():
    return Upload("a.pdf", b"%PDF-1.4 test")


@override_settings(MEDIA_ROOT=mkdtemp())
class Flows(TestCase):
    def setUp(self):
        call_command("seed", verbosity=0)

    def login(self, name):
        self.assertTrue(self.client.login(username=name, password="Demo@12345"))

    def submit(self, code, **data):
        self.login("student")
        kind = ApplicationType.objects.get(code=code)
        response = self.client.post("/student/new/", {"type": kind.pk, "details": "x", **data})
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and response.context["form"].errors)
        return Application.objects.latest("pk")

    def act(self, user, app, action, status, **data):
        self.login(user)
        self.assertEqual(self.client.get(f"/application/{app.pk}/").status_code, 200)
        self.client.post(f"/application/{app.pk}/", {"action": action, **data})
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

    def test_every_screen_opens(self):
        self.submit("bonafide", attachment=pdf())
        pages = {"student": ["/student/", "/student/new/", "/student/applications/?status=Submitted"],
                 "ps": ["/office/", "/office/pending/", "/office/applications/", "/application/1/", "/application/1/file/attachment/"],
                 "admin": ["/manage/", "/manage/types/", "/manage/types/1/", "/manage/types/new/",
                           "/manage/users/", "/manage/users/new/", "/manage/users/1/", "/office/applications/"]}
        for user, urls in pages.items():
            self.login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, f"{user} {url}")
        self.client.logout()
        self.assertEqual(self.client.get("/login/").status_code, 200)
