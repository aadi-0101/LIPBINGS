from django.urls import path

from . import views

urlpatterns = [
    path("c/<slug:slug>/", views.CategoryListView.as_view(), name="category"),
    path("p/<slug:slug>/", views.ProductDetailView.as_view(), name="product"),
]