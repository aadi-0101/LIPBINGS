from django.urls import path

from . import views

urlpatterns = [
    path("", views.cart_detail, name="cart"),
    path("add/", views.cart_add, name="cart_add"),
    path("item/<int:pk>/update/", views.cart_update, name="cart_update"),
    path("item/<int:pk>/remove/", views.cart_remove, name="cart_remove"),
    path("item/<int:pk>/save/", views.cart_save, name="cart_save"),
]