from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import (
    AcademicYear,
    AssessmentPolicy,
    Classroom,
    Enrollment,
    Schedule,
    Semester,
    Student,
    Subject,
    Teacher,
)


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class ClassChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.name


class TeacherChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} ({obj.code})" if obj.code else obj.name


class StudentForm(forms.ModelForm):
    classroom = ClassChoice(
        label="Kelas",
        queryset=Classroom.objects.none(),
        required=False,
        empty_label="Belum ditentukan",
    )

    class Meta:
        model = Student
        fields = ["nis", "name", "gender", "birth_date", "classroom", "address", "active"]
        widgets = {"birth_date": DateInput(), "address": forms.Textarea(attrs={"rows": 3})}
        labels = {"active": "Siswa aktif"}

    def __init__(self, *args, year, **kwargs):
        super().__init__(*args, **kwargs)
        self.year = year
        self.fields["classroom"].queryset = Classroom.objects.filter(year=year)
        self.fields["classroom"].help_text = (
            f"Penempatan untuk tahun ajaran {year}."
            if year
            else "Buat tahun ajaran dan kelas untuk menentukan penempatan."
        )
        if self.instance.pk and year:
            membership = self.instance.enrollments.filter(year=year).first()
            if membership:
                self.initial["classroom"] = membership.classroom_id

    def save_enrollment(self, student):
        if not self.year:
            return
        classroom = self.cleaned_data["classroom"]
        member = student.enrollments.select_for_update().filter(year=self.year).first()
        if not classroom:
            if member:
                member.delete()
            return
        if not member:
            member = Enrollment(student=student, year=self.year)
        member.classroom = Classroom.objects.select_for_update().get(pk=classroom.pk)
        member.full_clean()
        member.save()


class TeacherForm(forms.ModelForm):
    class Meta:
        model = Teacher
        fields = ["code", "name", "gender", "phone", "address", "active"]
        labels = {"active": "Guru aktif"}
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"active": "Guru nonaktif tidak dapat masuk atau ditugaskan pada jadwal baru."}

    def clean_code(self):
        return self.cleaned_data["code"] or None


class ClassroomForm(forms.ModelForm):
    homeroom = TeacherChoice(
        label="Wali kelas",
        required=False,
        queryset=Teacher.objects.none(),
        empty_label="Belum ditentukan",
    )

    class Meta:
        model = Classroom
        fields = ["name", "level", "year", "homeroom"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["homeroom"].queryset = Teacher.objects.filter(
            Q(active=True) | Q(pk=self.instance.homeroom_id)
        )


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["code", "name", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class YearForm(forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["name"]
        help_texts = {"name": "Gunakan penamaan tahun ajaran yang berlaku di sekolah."}


class SemesterForm(forms.ModelForm):
    make_active = forms.BooleanField(
        label="Jadikan semester aktif",
        required=False,
        help_text="Menggantikan semester aktif sebelumnya sebagai periode utama.",
    )

    class Meta:
        model = Semester
        fields = ["year", "name", "start", "end"]
        widgets = {"start": DateInput(), "end": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["make_active"] = self.instance.active

    def save(self, commit=True):
        term = super().save(commit=False)
        term.active = self.cleaned_data["make_active"]
        if commit:
            if term.active:
                Semester.objects.exclude(pk=term.pk).filter(active=True).update(active=False)
            term.save()
        return term


class PeriodForm(forms.Form):
    period_id = forms.IntegerField(widget=forms.HiddenInput)

    def __init__(self, *args, period, **kwargs):
        super().__init__(*args, **kwargs)
        self.period = period
        self.initial["period_id"] = period.pk

    def clean_period_id(self):
        if self.period.pk != self.cleaned_data["period_id"]:
            raise ValidationError("Semester berubah. Muat ulang halaman sebelum menyimpan.")
        return self.period.pk


class ScheduleForm(PeriodForm):
    classroom = ClassChoice(label="Kelas", queryset=Classroom.objects.none())
    subject = forms.ModelChoiceField(label="Mata pelajaran", queryset=Subject.objects.all())
    teacher = TeacherChoice(label="Guru pengampu", queryset=Teacher.objects.filter(active=True))
    day = forms.TypedChoiceField(
        label="Hari", choices=[("", "Pilih hari"), *Schedule.Day.choices], coerce=int
    )
    start = forms.TimeField(
        label="Jam mulai",
        input_formats=["%H:%M"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    end = forms.TimeField(
        label="Jam selesai",
        input_formats=["%H:%M"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["classroom"].queryset = Classroom.objects.filter(year=self.period.year)
        if instance:
            self.initial.update(
                classroom=instance.course.classroom_id,
                subject=instance.course.subject_id,
                teacher=instance.course.teacher_id,
                day=instance.day,
                start=instance.start,
                end=instance.end,
            )


class PolicyForm(forms.ModelForm):
    period_id = forms.IntegerField(widget=forms.HiddenInput)

    class Meta:
        model = AssessmentPolicy
        fields = ["task", "midterm", "exam", "a", "b", "c"]

    def __init__(self, *args, period, **kwargs):
        super().__init__(*args, **kwargs)
        self.period = period
        self.initial["period_id"] = period.pk
        self.instance.semester = period

    def clean_period_id(self):
        if self.period.pk != self.cleaned_data["period_id"]:
            raise ValidationError("Semester berubah. Muat ulang halaman sebelum menyimpan.")
        return self.period.pk


class ScoresForm(forms.Form):
    task = forms.DecimalField(
        label="Tugas", max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False
    )
    midterm = forms.DecimalField(
        label="UTS", max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False
    )
    exam = forms.DecimalField(
        label="UAS", max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False
    )

    def __init__(self, data, member, grade):
        initial = {key: getattr(grade, key, None) for key in self.base_fields}
        super().__init__(data, initial=initial, prefix=f"g{member.pk}")
        self.member = member
        self.grade = grade
        for field in self.fields.values():
            field.widget.attrs.update(
                inputmode="decimal",
                placeholder="—",
                **{"aria-label": f"{field.label} {member.student.name}"},
            )

    def clean(self):
        result = super().clean()
        if self.grade and not self.errors and all(score is None for score in result.values()):
            raise ValidationError("Pertahankan setidaknya satu nilai atau batalkan perubahan.")
        return result
