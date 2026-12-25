from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="dashboard"),
    path("inventory/", views.inventory, name="inventory"),
    path("product/<int:pk>/", views.edit_product, name="edit_product"),
    path("product/<int:pk>/photos/", views.upload_photos, name="upload_photos"),
    path("product/<int:pk>/live/", views.toggle_live, name="toggle_live"),
    path("photo/<int:pk>/", views.change_photo, name="change_photo"),
    path("variant/<int:pk>/", views.edit_variant, name="edit_variant"),
    path("order/<int:pk>/", views.advance_order, name="advance_order"),
]
