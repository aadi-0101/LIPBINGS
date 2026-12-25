from django.urls import path

from . import views

urlpatterns = [
    # "verify/" must come BEFORE "<order_number>/", or it would be read as an order number
    path("verify/", views.payment_verify, name="payment_verify"),
    path("<str:order_number>/", views.payment_start, name="payment_start"),
]