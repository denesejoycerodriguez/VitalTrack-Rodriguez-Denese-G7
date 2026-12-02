from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.urls import path, include, re_path
from accounts.views import protected_media

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("dashboard.urls")),
    path("clinic/", include("clinic.urls")),
]

urlpatterns += [re_path(r"^media/(?P<path>.*)$", protected_media)]