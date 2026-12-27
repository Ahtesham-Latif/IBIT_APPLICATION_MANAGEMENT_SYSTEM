from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from portal.models import ApplicationType, User

PASSWORD = "Demo@12345"


class Command(BaseCommand):
    help = "Create demo users and the four application types"

    def handle(self, *args, **options):
        for name, role, post in [("student", "student", ""), ("ps", "staff", "ps"), ("record", "staff", "ro"),
                                 ("scc", "staff", "scc"), ("coordinator", "staff", "pc"),
                                 ("faculty", "staff", "fc"), ("admin", "admin", "")]:
            user, new = User.objects.get_or_create(username=name, defaults={
                "role": role, "designation": post, "is_staff": role == "admin", "is_superuser": role == "admin"})
            if new:
                user.set_password(PASSWORD)
                user.save()
        last = timezone.localdate() + timedelta(days=30)
        for code, name, label, required, fee, deadline, rules, route in [
            ("leave", "Leave", "Medical papers or other proof", True, 0, None,
             "Medical leave needs Health Centre verification.", ["ps", "ro"]),
            ("withdraw", "Course Withdrawal", "", False, 0, last,
             "Only before the last withdrawal date.", ["scc", "pc", "ro"]),
            ("bonafide", "Bonafide Certificate", "Previous semester result", True, 0, None,
             "Attach your latest result.", ["ps"]),
            ("transcript", "Duplicate Transcript", "", False, 1000, None,
             "Pay after the first approval, then upload the slip.", ["fc", "fc"])]:
            kind, new = ApplicationType.objects.get_or_create(name=name, defaults={
                "code": code, "attachment_label": label, "attachment_required": required,
                "fee": fee, "deadline": deadline, "rules": rules})
            if new:
                for order, post in enumerate(route, 1):
                    kind.steps.create(order=order, designation=post)
        self.stdout.write("Demo data ready.")
