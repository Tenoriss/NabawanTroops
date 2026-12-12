from django.conf import settings
from django.urls import path

from . import views

urlpatterns = [
    path("masuk/", views.sign_in, name="login"),
    path("keluar/", views.sign_out, name="logout"),
    path("profil/", views.profile, name="profile"),
    path("periode/", views.switch_period, name="switch-period"),
]
if settings.DEMO:
    urlpatterns.append(path("masuk/demo/", views.demo_sign_in, name="login-demo"))
if settings.PREVIEW:
    from .preview import start_panel

    urlpatterns.append(path("masuk/panel/", start_panel, name="start-panel"))
