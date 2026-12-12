from django.urls import path

from . import attendance, dashboard, grades, master, reports, views

urlpatterns = [
    path("", dashboard.dashboard, name="dashboard"),
    path("data/<slug:module>/", master.master_list, name="master"),
    path("data/<slug:module>/baru/", master.master_edit, name="master-new"),
    path("data/<slug:module>/<int:pk>/ubah/", master.master_edit, name="master-edit"),
    path("data/<slug:module>/<int:pk>/hapus/", master.master_delete, name="master-delete"),
    path("jadwal/", views.schedule_list, name="schedule"),
    path("jadwal/baru/", views.schedule_edit, name="schedule-new"),
    path("jadwal/<int:pk>/ubah/", views.schedule_edit, name="schedule-edit"),
    path("jadwal/<int:pk>/hapus/", views.schedule_delete, name="schedule-delete"),
    path("kelas-saya/", views.teacher_classes, name="teacher-classes"),
]

urlpatterns += [
    path("presensi/", attendance.history, name="attendance"),
    path("presensi/jadwal/", attendance.choose, name="choose-session"),
    path("presensi/<int:pk>/", attendance.take, name="take-attendance"),
    path("nilai/", grades.overview, name="grades"),
    path("nilai/riwayat/", grades.history, name="grade-history"),
    path("nilai/kebijakan/", grades.policy, name="policy"),
    path("nilai/<int:pk>/", grades.enter, name="grade-entry"),
]

urlpatterns += [
    path("rapor/", reports.index, name="reports"),
    path("rapor/<int:period_id>/<int:pk>/", reports.preview, name="report"),
    path("rapor/<int:period_id>/<int:pk>/pdf/", reports.download, name="report-pdf"),
]
