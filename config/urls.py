from django.urls import include, path

urlpatterns = [
    path("", include("accounts.urls")),
    path("", include("academy.urls")),
]

handler400 = "config.errors.bad_request"
handler403 = "config.errors.forbidden"
handler404 = "config.errors.not_found"
handler500 = "config.errors.internal"
