from django.urls import path
from .views import home, ask_question
from . import knowledge_views as kb
from .case_views import cases

urlpatterns = [
    path("", kb.dashboard, name="home"),
    path("cases/", cases, name="cases"),
    path("notes/", home, name="notes"),
    path("library/", kb.library, name="library"),
    path("library/search/", kb.find, name="find"),
    path("library/upload/", kb.upload, name="upload_pdf"),
    path("library/<int:doc>/", kb.detail, name="edition"),
    path("library/<int:doc>/action/", kb.change, name="change_edition"),
    path("library/<int:doc>/page/<int:page>/", kb.preview, name="preview"),
    path("ask/", ask_question, name="ask"),
]
