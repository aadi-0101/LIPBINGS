from django.urls import path

from . import views

urlpatterns = [
    path("checkout/address/", views.checkout_address, name="checkout_address"),
    path("checkout/review/", views.checkout_review, name="checkout_review"),
    path("checkout/payment/", views.checkout_payment, name="checkout_payment"),
    path("order/success/<str:order_number>/", views.order_success, name="order_success"),
    path("account/orders/", views.order_list, name="order_list"),
    path("account/orders/<str:order_number>/", views.order_detail, name="order_detail"),
]