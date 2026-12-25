from django.urls import path

from . import views

urlpatterns = [path("p/<slug:slug>/review/", views.add_review, name="add_review")]
