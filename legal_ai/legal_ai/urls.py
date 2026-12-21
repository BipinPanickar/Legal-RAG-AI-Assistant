from django.contrib import admin
from django.urls import path, include
from assistant.config import setting

urlpatterns = [path("", include("assistant.urls"))]
if setting("LEGAL_ENABLE_ADMIN") == "1":
    urlpatterns.append(path("admin/", admin.site.urls))
