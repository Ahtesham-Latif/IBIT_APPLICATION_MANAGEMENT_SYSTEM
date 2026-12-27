from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from .models import FILES, Application, ApplicationType, User


def style(form):
    for f in form.fields.values():
        w = f.widget
        w.attrs["class"] = ("form-check-input" if isinstance(w, forms.CheckboxInput)
                            else "form-select" if isinstance(w, forms.Select) else "form-control")


def check_size(file):
    if file and file.size > 5 * 1024 * 1024:
        raise forms.ValidationError("File is larger than 5 MB.")
    return file


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["type", "leave_kind", "details", "attachment"]
        widgets = {"details": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)
        if self.instance.pk:
            self.fields["type"].disabled = True

    def clean_attachment(self):
        return check_size(self.cleaned_data.get("attachment"))

    def clean(self):
        data = super().clean()
        kind = data.get("type")
        if not kind:
            return data
        if kind.attachment_required and not data.get("attachment") and "attachment" not in self.errors:
            self.add_error("attachment", f"Please attach: {kind.attachment_label}")
        if kind.code == "leave" and not data.get("leave_kind"):
            self.add_error("leave_kind", "Choose the kind of leave.")
        if kind.code != "leave":
            data["leave_kind"] = ""
        if not self.instance.pk and kind.deadline and timezone.localdate() > kind.deadline:
            self.add_error("type", f"The last date for {kind.name} was {kind.deadline:%d %b %Y}.")
        return data


class SlipForm(forms.Form):
    slip = forms.FileField(validators=FILES)

    def clean_slip(self):
        return check_size(self.cleaned_data["slip"])


class NewUserForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "role", "designation"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)

    def clean(self):
        data = super().clean()
        if data.get("role") == "staff" and not data.get("designation"):
            self.add_error("designation", "Choose a designation for staff.")
        return data


class EditUserForm(forms.ModelForm):
    new_password = forms.CharField(required=False, min_length=8, widget=forms.PasswordInput,
                                   help_text="Leave empty to keep the current password.")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "role", "designation", "is_active"]

    def __init__(self, *args, editing_self=False, **kwargs):
        super().__init__(*args, **kwargs)
        if editing_self:
            for name in ("role", "designation", "is_active"):
                del self.fields[name]
        style(self)

    def clean(self):
        data = super().clean()
        if data.get("role") == "staff" and not data.get("designation"):
            self.add_error("designation", "Choose a designation for staff.")
        return data

    def save(self):
        user = super().save(commit=False)
        if self.cleaned_data["new_password"]:
            user.set_password(self.cleaned_data["new_password"])
        user.save()
        return user


class TypeForm(forms.ModelForm):
    class Meta:
        model = ApplicationType
        fields = ["name", "rules", "attachment_label", "attachment_required", "fee", "deadline"]
        widgets = {"rules": forms.Textarea(attrs={"rows": 2}),
                   "deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.old = [s.designation for s in self.instance.steps.all()] if self.instance.pk else []
        for i in range(4):
            self.fields[f"step{i+1}"] = forms.ChoiceField(
                label=f"Approval step {i+1}", required=i == 0,
                choices=[("", "Not used")] + User.DESIGNATIONS,
                initial=self.old[i] if i < len(self.old) else "")
        style(self)

    def clean(self):
        data = super().clean()
        data["route"] = [data[f"step{i}"] for i in range(1, 5) if data.get(f"step{i}")]
        changed = self.old and (self.old != data["route"] or "fee" in self.changed_data)
        busy = [Application.SUBMITTED, Application.REVIEW, Application.RETURNED,
                Application.PAYMENT, Application.APPROVED]
        if changed and self.instance.application_set.filter(status__in=busy).exists():
            raise forms.ValidationError("Route and fee cannot change while applications of this type are still open.")
        return data

    def save(self):
        kind = super().save()
        if self.old != self.cleaned_data["route"]:
            kind.steps.all().delete()
            for order, post in enumerate(self.cleaned_data["route"], 1):
                kind.steps.create(order=order, designation=post)
        return kind
