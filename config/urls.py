from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path
from portal import views as v

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", v.home, name="home"),
    path("login/", v.PortalLogin.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("student/", v.student_home, name="student_home"),
    path("student/new/", v.new, name="new"),
    path("student/applications/", v.my_apps, name="my_apps"),
    path("office/", v.office_home, name="office_home"),
    path("office/pending/", v.pending, name="pending"),
    path("office/applications/", v.monitor, name="monitor"),
    path("manage/", v.manage_home, name="manage_home"),
    path("manage/types/", v.types, name="types"),
    path("manage/workflow-tests/", v.workflow_tests, name="workflow_tests"),
    path("manage/types/new/", v.type_form, name="new_type"),
    path("manage/types/<int:pk>/", v.type_form, name="edit_type"),
    path("manage/users/", v.users, name="users"),
    path("manage/users/new/", v.user_form, name="new_user"),
    path("manage/users/<int:pk>/", v.user_form, name="edit_user"),
    path("application/<int:pk>/", v.detail, name="detail"),
    path("application/<int:pk>/file/<str:kind>/", v.file, name="file"),
]
