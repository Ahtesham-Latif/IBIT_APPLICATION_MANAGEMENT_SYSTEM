from collections import Counter
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from .forms import ApplicationForm, EditUserForm, NewUserForm, SlipForm, TypeForm
from .models import Application as A, ApplicationType, User, WorkflowStep

DEMO = [("student", "Student"), ("ps", "PS to Director"), ("record", "Record Officer"), ("scc", "SCC"),
        ("coordinator", "Program Coordinator"), ("faculty", "Faculty Coordinator"), ("admin", "Admin")]


class PortalLogin(LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        return super().get_context_data(demo=DEMO if settings.DEBUG else [], **kwargs)

    def get_success_url(self):
        return "/"


@login_required
def home(request):
    return redirect({"student": "student_home", "staff": "office_home", "admin": "manage_home"}[request.user.portal])


def only(*portals):
    def wrap(view):
        def inner(request, *args, **kwargs):
            if request.user.portal not in portals:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return login_required(inner)
    return wrap


def apps_for(user):
    apps = A.objects.select_related("type", "student").prefetch_related("type__steps").order_by("-created")
    return list(apps.filter(student=user) if user.portal == "student" else apps)


def waiting(user, apps):
    return [a for a in apps if a.can_review(user) or a.can_verify(user) or a.can_complete(user)]


def count(apps, *statuses):
    return sum(a.status in statuses for a in apps)


def page(request, title, apps, kpis=None, filters=False, limit=None, **extra):
    if filters:
        q = request.GET.get("q", "").strip().lower()
        status, kind = request.GET.get("status", ""), request.GET.get("type", "")
        apps = [a for a in apps if q in f"{a.tracking_id} {a.type} {a.student.username}".lower()
                and status in ("", a.status) and kind in ("", str(a.type_id))]
    return render(request, "apps.html", {
        "title": title, "apps": apps[:limit], "kpis": kpis, "filters": filters,
        "statuses": A.STATUSES, "types": ApplicationType.objects.all(), **extra})


@only("student")
def student_home(request):
    apps = apps_for(request.user)
    kpis = [("Total", len(apps), "files"),
            ("Pending / in review", count(apps, *A.OPEN), "hourglass-split"),
            ("Action required", count(apps, A.RETURNED, A.PAYMENT), "exclamation-circle"),
            ("Approved / completed", count(apps, A.APPROVED, A.COMPLETED), "check-circle")]
    return page(request, "Dashboard", apps, kpis, limit=5, heading="Recent applications")


@only("student")
def my_apps(request):
    return page(request, "My applications", apps_for(request.user), filters=True)


@only("staff")
def office_home(request):
    apps = apps_for(request.user)
    mine = waiting(request.user, apps)
    acted = set(request.user.actionlog_set.values_list("application_id", flat=True))
    seen = [a for a in apps if a.pk in acted]
    kpis = [("Pending my action", len(mine), "inbox"), ("Handled by me", len(seen), "eye"),
            ("Returned", count(seen, A.RETURNED), "arrow-counterclockwise"),
            ("Completed", count(seen, A.COMPLETED), "check-circle")]
    return page(request, f"{request.user.get_designation_display()} dashboard", mine[::-1], kpis,
                limit=5, heading="Oldest waiting for you")


@only("staff")
def pending(request):
    return page(request, "Pending approvals", waiting(request.user, apps_for(request.user))[::-1], filters=True)


@only("staff", "admin")
def monitor(request):
    return page(request, "All applications", apps_for(request.user), filters=True)


@only("admin")
def manage_home(request):
    apps = apps_for(request.user)
    kpis = [("Applications", len(apps), "files"),
            ("In progress", count(apps, *A.OPEN, A.RETURNED, A.PAYMENT), "hourglass-split"),
            ("Completed", count(apps, A.COMPLETED), "check-circle"),
            ("Users", User.objects.count(), "people")]
    return page(request, "Admin overview", apps, kpis, limit=8, heading="Latest applications",
                by_type=Counter(a.type.name for a in apps).most_common(),
                by_status=Counter(a.status for a in apps).most_common())


@only("student")
def new(request):
    form = ApplicationForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        app = form.save(commit=False)
        app.student = request.user
        app.save()
        app.log(request.user, "Submitted")
        messages.success(request, f"Application submitted. Tracking ID: {app.tracking_id}")
        return redirect("detail", app.pk)
    return render(request, "new.html", {"form": form, "title": "New application",
        "types": ApplicationType.objects.filter(steps__isnull=False).distinct()})


def find(request, pk):
    app = get_object_or_404(A, pk=pk)
    if request.user.portal == "student" and app.student != request.user:
        raise PermissionDenied
    return app


def tracker(app):
    """Submitted, each approval (and fee), Approved, Completed."""
    names = [s.get_designation_display() for s in app.type.steps.all()]
    at = app.step_index + 1
    if app.type.fee:
        names.insert(1, "Fee payment")
        if app.paid and app.step_index >= 1:
            at += 1
    names = ["Submitted", *names, "Approved", "Completed"]
    if app.status == A.APPROVED:
        at = len(names) - 1
    if app.status == A.COMPLETED:
        at = len(names)
    bad = {A.RETURNED: "warn", A.DISAPPROVED: "bad", A.CANCELLED: "bad"}
    return [(n, "done" if i < at else bad.get(app.status, "now") if i == at else "") for i, n in enumerate(names)]


@login_required
def detail(request, pk):
    app, user = find(request, pk), request.user
    edit = slip = None
    owner = user == app.student
    if owner and app.status == A.RETURNED:
        edit = ApplicationForm(instance=find(request, pk))
    if owner and app.status == A.PAYMENT and not app.slip:
        slip = SlipForm()
    if request.method == "POST":
        action = request.POST.get("action")
        remarks = request.POST.get("remarks", "").strip()
        if action == "resubmit" and edit:
            edit = ApplicationForm(request.POST, request.FILES, instance=find(request, pk))
            if edit.is_valid():
                item = edit.save(commit=False)
                item.status, item.step_index = A.SUBMITTED, 0
                item.save()
                item.log(user, "Resubmitted")
                messages.success(request, "Application resubmitted.")
                return redirect("detail", pk)
        elif action == "slip" and slip:
            slip = SlipForm(request.POST, request.FILES)
            if slip.is_valid():
                app.slip = slip.cleaned_data["slip"]
                app.save()
                app.log(user, "Deposit slip uploaded")
                messages.success(request, "Slip uploaded. Faculty Coordinator will verify it.")
                return redirect("detail", pk)
        elif action in ("return", "disapprove", "reject_slip") and not remarks:
            messages.error(request, "Write remarks first.")
            return redirect("detail", pk)
        elif action == "approve" and app.needs_health_check and not request.POST.get("health"):
            messages.error(request, "Tick Health Centre Verified before approving medical leave.")
            return redirect("detail", pk)
        else:
            app.perform(user, action, remarks, bool(request.POST.get("health")))
            messages.success(request, f"Saved. Status is now {app.status}.")
            return redirect("detail", pk)
    involved = owner or user.portal == "admin" or (user.portal == "staff" and (
        user.designation in [s.designation for s in app.type.steps.all()]))
    files = [(kind, label) for kind, label, f in
             [("attachment", "Attachment", app.attachment), ("slip", "Deposit slip", app.slip)] if f and involved]
    return render(request, "detail.html", {
        "app": app, "title": app.tracking_id, "steps": tracker(app), "edit": edit, "slip": slip, "files": files,
        "review": app.can_review(user), "verify": app.can_verify(user),
        "complete": app.can_complete(user), "cancel": app.can_cancel(user)})


@login_required
def file(request, pk, kind):
    app, user = find(request, pk), request.user
    if user.portal == "staff" and user.designation not in [s.designation for s in app.type.steps.all()]:
        raise PermissionDenied
    f = {"attachment": app.attachment, "slip": app.slip}.get(kind)
    if not f:
        raise Http404
    return FileResponse(f.open("rb"), as_attachment="download" in request.GET)


@only("admin")
def types(request):
    return render(request, "manage.html", {"title": "Application types",
        "types": ApplicationType.objects.prefetch_related("steps")})


@only("admin")
def workflow_tests(request):
    types = list(ApplicationType.objects.prefetch_related("steps").order_by("name"))
    steps = [step for kind in types for step in kind.steps.all()]
    if request.method == "POST":
        checked = set(request.POST.getlist("tested_steps"))
        step_ids = {str(step.pk) for step in steps}
        if checked - step_ids:
            messages.error(request, "Invalid workflow step.")
            return redirect("workflow_tests")
        for step in steps:
            step.tested = str(step.pk) in checked
        WorkflowStep.objects.bulk_update(steps, ["tested"])
        messages.success(request, "Workflow test statuses updated.")
        return redirect("workflow_tests")
    max_steps = max((len(kind.steps.all()) for kind in types), default=0)
    rows = [{
        "type": kind,
        "steps": [*kind.steps.all(), *([None] * (max_steps - len(kind.steps.all())))],
    } for kind in types]
    return render(request, "workflow_tests.html", {
        "title": "Workflow test matrix", "rows": rows, "flow_columns": range(1, max_steps + 1),
        "column_count": max_steps + 1})


@only("admin")
def users(request):
    q, role = request.GET.get("q", ""), request.GET.get("role", "")
    people = User.objects.filter(username__icontains=q).order_by("role", "username")
    if role:
        people = people.filter(role=role)
    return render(request, "manage.html", {"title": "Users", "people": people, "q": q, "role": role})


def edit_page(request, form, title, back):
    if form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect(back)
    return render(request, "edit.html", {"form": form, "title": title, "back": back})


@only("admin")
def type_form(request, pk=None):
    kind = get_object_or_404(ApplicationType, pk=pk) if pk else None
    return edit_page(request, TypeForm(request.POST or None, instance=kind), kind.name if kind else "New type", "types")


@only("admin")
def user_form(request, pk=None):
    if not pk:
        return edit_page(request, NewUserForm(request.POST or None), "New user", "users")
    person = get_object_or_404(User, pk=pk)
    if person.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    form = EditUserForm(request.POST or None, instance=person, editing_self=person == request.user)
    return edit_page(request, form, f"Edit {person.username}", "users")
