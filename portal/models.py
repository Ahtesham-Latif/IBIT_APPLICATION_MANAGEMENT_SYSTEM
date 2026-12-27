from django.contrib.auth.models import AbstractUser
from django.core.exceptions import PermissionDenied
from django.core.validators import FileExtensionValidator
from django.db import models, transaction

FILES = [FileExtensionValidator(["pdf", "jpg", "jpeg", "png"])]


class User(AbstractUser):
    ROLES = [("student", "Student"), ("staff", "Staff"), ("admin", "Admin")]
    DESIGNATIONS = [("ps", "PS to Director"), ("ro", "Record Officer"), ("scc", "SCC"),
                    ("pc", "Program Coordinator"), ("fc", "Faculty Coordinator")]
    role = models.CharField(max_length=10, choices=ROLES, default="student")
    designation = models.CharField(max_length=5, choices=DESIGNATIONS, blank=True)

    @property
    def portal(self):
        return "admin" if self.is_superuser else self.role


class ApplicationType(models.Model):
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=20, blank=True, editable=False)
    attachment_label = models.CharField(max_length=120, blank=True)
    attachment_required = models.BooleanField(default=False)
    rules = models.TextField(blank=True)
    fee = models.PositiveIntegerField("Fee (PKR)", default=0)
    deadline = models.DateField("Last date to submit", null=True, blank=True)

    def __str__(self):
        return self.name


class WorkflowStep(models.Model):
    type = models.ForeignKey(ApplicationType, models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField()
    designation = models.CharField(max_length=5, choices=User.DESIGNATIONS)
    tested = models.BooleanField(default=False)

    class Meta:
        ordering = ["order"]
        unique_together = ["type", "order"]


class Application(models.Model):
    SUBMITTED, REVIEW, RETURNED = "Submitted", "Under Review", "Returned"
    PAYMENT, APPROVED, COMPLETED = "Pending Payment", "Approved", "Completed"
    DISAPPROVED, CANCELLED = "Disapproved", "Cancelled"
    OPEN = [SUBMITTED, REVIEW]
    STATUSES = [SUBMITTED, REVIEW, RETURNED, PAYMENT, APPROVED, COMPLETED, DISAPPROVED, CANCELLED]

    student = models.ForeignKey(User, models.PROTECT)
    type = models.ForeignKey(ApplicationType, models.PROTECT)
    leave_kind = models.CharField(max_length=15, blank=True, choices=[
        ("medical", "Medical"), ("indispensable", "Indispensable")])
    details = models.TextField()
    attachment = models.FileField(upload_to="files/", blank=True, validators=FILES)
    slip = models.FileField(upload_to="slips/", blank=True, validators=FILES)
    paid = models.BooleanField(default=False)
    health_verified = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default=SUBMITTED)
    step_index = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    @property
    def tracking_id(self):
        return f"IBIT-{self.created.year}-{self.pk:05d}"

    def current_step(self):
        steps = list(self.type.steps.all())
        return steps[self.step_index] if self.step_index < len(steps) else None

    @property
    def with_whom(self):
        if self.status == self.PAYMENT:
            return "Payment check" if self.slip else "Student (pay fee)"
        step = self.current_step()
        return step.get_designation_display() if step and self.status in self.OPEN else "-"

    def is_mine(self, user, step):
        return bool(step) and user.role == "staff" and user.designation == step.designation

    def can_review(self, user):
        return self.status in self.OPEN and self.is_mine(user, self.current_step())

    def can_verify(self, user):
        return self.status == self.PAYMENT and bool(self.slip) and self.is_mine(user, self.current_step() or self.type.steps.last())

    def can_complete(self, user):
        return self.status == self.APPROVED and self.is_mine(user, self.type.steps.last())

    def can_cancel(self, user):
        return user == self.student and self.status in self.OPEN + [self.RETURNED, self.PAYMENT]

    @property
    def needs_health_check(self):
        step = self.current_step()
        return self.type.code == "leave" and self.leave_kind == "medical" and bool(step) and step.designation == "ps"

    def log(self, user, action, remarks=""):
        ActionLog.objects.create(application=self, user=user, action=action, remarks=remarks)

    @transaction.atomic
    def perform(self, user, action, remarks="", health=False):
        """Every status change goes through here and is logged."""
        need = lambda ok: ok or self._deny()
        if action == "approve":
            need(self.can_review(user) and (health or not self.needs_health_check))
            self.health_verified = self.health_verified or self.needs_health_check
            label = "Approved step" + (" (Health Centre verified)" if self.needs_health_check else "")
            self.step_index += 1
            if self.type.fee and not self.paid:
                self.status = self.PAYMENT
            else:
                self.status = self.REVIEW if self.current_step() else self.APPROVED
        elif action in ("return", "disapprove"):
            need(self.can_review(user) and remarks)
            self.status = self.RETURNED if action == "return" else self.DISAPPROVED
            label = self.status
        elif action == "verify":
            need(self.can_verify(user))
            self.paid, label = True, "Payment verified"
            self.status = self.REVIEW if self.current_step() else self.APPROVED
        elif action == "reject_slip":
            need(self.can_verify(user) and remarks)
            self.slip, label = "", "Payment slip rejected"
        elif action == "complete":
            need(self.can_complete(user))
            self.status, label = self.COMPLETED, "Completed, document issued"
        elif action == "cancel":
            need(self.can_cancel(user))
            self.status, label = self.CANCELLED, "Cancelled"
        else:
            self._deny()
        self.save()
        self.log(user, label, remarks)

    def _deny(self):
        raise PermissionDenied


class ActionLog(models.Model):
    application = models.ForeignKey(Application, models.CASCADE, related_name="history")
    user = models.ForeignKey(User, models.PROTECT)
    action = models.CharField(max_length=60)
    remarks = models.TextField(blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
