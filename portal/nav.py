from django.urls import reverse

MENU = {
    "student": [("student_home", "grid", "Dashboard"), ("new", "plus-circle", "New application"),
                ("my_apps", "folder2-open", "My applications")],
    "staff": [("office_home", "grid", "Dashboard"), ("pending", "inbox", "Pending approvals"),
              ("monitor", "table", "All applications")],
    "admin": [("manage_home", "grid", "Overview"), ("monitor", "table", "All applications"),
              ("types", "diagram-3", "Types and workflow"),
              ("workflow_tests", "check2-square", "Workflow test matrix"), ("users", "people", "Users")],
}


def menu(request):
    user = request.user
    if not user.is_authenticated:
        return {}
    items = [(reverse(name), icon, label) for name, icon, label in MENU[user.portal]]
    hits = [url for url, _, _ in items if request.path.startswith(url)]
    return {"menu": items, "active": max(hits, key=len, default="")}
