from django import forms
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.db.models import Q

from academy.models import Student, Teacher

from .models import User


class SignInForm(forms.Form):
    username = forms.CharField(
        label="Username atau email",
        max_length=254,
        widget=forms.TextInput(
            attrs={
                "placeholder": "Masukkan username atau email",
                "autocomplete": "username",
                "autocapitalize": "none",
            }
        ),
    )
    password = forms.CharField(
        label="Kata sandi",
        strip=False,
        max_length=256,
        widget=forms.PasswordInput(
            attrs={"placeholder": "Masukkan kata sandi", "autocomplete": "current-password"}
        ),
    )
    remember = forms.BooleanField(label="Ingat saya", required=False)

    def __init__(self, request, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        if data.get("username") and data.get("password"):
            self.user = authenticate(
                self.request, username=data["username"], password=data["password"]
            )
            if self.user is None:
                raise ValidationError(
                    "Username, email, atau kata sandi tidak sesuai. Periksa kembali data Anda."
                )
        return data


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
        labels = {"first_name": "Nama depan / nama lengkap", "last_name": "Nama belakang"}

    def clean_email(self):
        value = self.cleaned_data["email"].lower()
        if value and User.objects.exclude(pk=self.instance.pk).filter(email__iexact=value).exists():
            raise ValidationError("Email sudah digunakan oleh akun lain.")
        return value


class ChangePasswordForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in [
            ("old_password", "Kata sandi sekarang"),
            ("new_password1", "Kata sandi baru"),
            ("new_password2", "Ulangi kata sandi baru"),
        ]:
            self.fields[key].label = label
            self.fields[key].help_text = ""
            self.fields[key].widget.attrs.pop("autofocus", None)


class AccountForm(ProfileForm):
    new_password = forms.CharField(
        label="Kata sandi baru",
        strip=False,
        required=False,
        max_length=256,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_password = forms.CharField(
        label="Ulangi kata sandi",
        strip=False,
        required=False,
        max_length=256,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta(ProfileForm.Meta):
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "teacher",
            "student",
            "is_active",
        ]
        labels = {**ProfileForm.Meta.labels, "is_active": "Akun aktif"}
        help_texts = {
            "is_active": "",
            "student": "Pastikan hubungan siswa atau wali telah diverifikasi.",
        }

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields["teacher"].queryset = Teacher.objects.filter(
            Q(active=True) | Q(pk=self.instance.teacher_id)
        )
        self.fields["student"].queryset = Student.objects.all()
        self.fields[
            "new_password"
        ].help_text = "Minimal 10 karakter. Jangan gunakan informasi pribadi."
        if not self.instance.pk:
            self.fields["new_password"].required = self.fields["confirm_password"].required = True
        else:
            self.fields["new_password"].help_text += " Kosongkan bila tidak diubah."
        if self.instance == actor or self.instance.demo_access or self.instance.is_superuser:
            for name in ["role", "student", "teacher", "is_active"]:
                self.fields[name].disabled = True
        if self.instance == actor:
            del self.fields["new_password"], self.fields["confirm_password"]

    def clean_username(self):
        name = self.cleaned_data["username"]
        if User.objects.exclude(pk=self.instance.pk).filter(username__iexact=name).exists():
            raise ValidationError("Username sudah digunakan.")
        return name

    def clean(self):
        data = super().clean()
        role = data.get("role")
        for field in ("teacher", "student"):
            if field == role and not data.get(field):
                self.add_error(field, "Pilih identitas yang terkait dengan akun.")
            if role != field:
                data[field] = None
        password = data.get("new_password")
        if password != data.get("confirm_password"):
            self.add_error("confirm_password", "Kata sandi tidak sama.")
        if password:
            candidate = User(
                **{
                    key: data.get(key) or ""
                    for key in ("username", "first_name", "last_name", "email")
                }
            )
            try:
                password_validation.validate_password(password, candidate)
            except ValidationError as exc:
                self.add_error("new_password", exc)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("new_password"):
            user.set_password(self.cleaned_data["new_password"])
        if commit:
            user.save()
        return user
