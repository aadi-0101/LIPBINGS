"""
URL configuration for LIPBINGS project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from apps.accounts.views import ChangePasswordView, account_home, profile_edit
from apps.addresses.api import pincode_check
from apps.payments.webhooks import razorpay_webhook

urlpatterns = [
    path('admin/', admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("account/", account_home, name="account"),
    path("account/profile/", profile_edit, name="profile"),
    path("account/password/", ChangePasswordView.as_view(), name="password_change"),
    path("account/addresses/", include("apps.addresses.urls")),
    path("account/", account_home, name="account"),
    path("search/", include("apps.search.urls")),
    path("payment/", include("apps.payments.urls")),
    path("webhooks/razorpay/", razorpay_webhook, name="razorpay_webhook"),
    path("dashboard/", include("apps.dashboard.urls")),
    path("", include("apps.reviews.urls")),
    path("cart/", include("apps.cart.urls")),
    path("", include("apps.orders.urls")),
    path("api/pincode/<str:code>/", pincode_check, name="pincode_check"),
    path("", include("apps.catalogue.urls")),
    path('', include('apps.core.urls')),
]

urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
