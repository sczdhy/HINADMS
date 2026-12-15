from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/download/", views.download_document, name="document-download"),
    path("revisions/<int:pk>/download/", views.download_revision, name="document-revision-download"),
]
