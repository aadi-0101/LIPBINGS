from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import render, redirect
from django.urls import reverse_lazy

from apps.orders.models import Order

from .forms import ProfileForm, SignupForm, EmailLoginForm
from .models import CustomerProfile


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")

    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        CustomerProfile.objects.create(user=user)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, "Your account has been created. Welcome!")
        return redirect("home")

    return render(request, "accounts/signup.html", {"form": form})


class LIPBINGSLoginView(LoginView):
    authentication_form = EmailLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        # Owner goes to the panel, customers go to their account.
        return reverse_lazy("dashboard" if self.request.user.is_superuser else "account")


@login_required
def account_home(request):
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    recent_orders = Order.objects.filter(user=request.user)[:3]
    return render(request, "accounts/account.html",
                  {"profile": profile, "recent_orders": recent_orders})


@login_required
def profile_edit(request):
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("account")
    return render(request, "accounts/profile.html", {"form": form})


class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("account")
    success_message = "Your password has been changed."