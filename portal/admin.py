from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import ApplicationType, User, WorkflowStep

extra = (("IBIT", {"fields": ("role", "designation")}),)


@admin.register(User)
class PortalUserAdmin(UserAdmin):
    list_display = ("username", "first_name", "role", "designation")
    fieldsets = UserAdmin.fieldsets + extra
    add_fieldsets = UserAdmin.add_fieldsets + extra


class Steps(admin.TabularInline):
    model = WorkflowStep
    extra = 1


@admin.register(ApplicationType)
class TypeAdmin(admin.ModelAdmin):
    inlines = [Steps]
