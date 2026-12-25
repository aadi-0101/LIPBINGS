import re
from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

from .models import CustomerProfile, User

INPUT = ("w-full rounded border border-stone-300 bg-white px-3 py-2 text-sm "
         "focus:outline-none focus:ring-2 focus:ring-brand")


class StyledFormMixin:
    """Har field par Tailwind classes laga deta hai."""
    def _style(self):
        for f in self.fields.values():
            f.widget.attrs["class"] = INPUT


class SignupForm(StyledFormMixin, UserCreationForm):
    phone = forms.CharField(max_length=10, label="Mobile number")

    class Meta:
        model = User
        fields = ("email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not re.fullmatch(r"[6-9]\d{9}", phone):
            raise forms.ValidationError("Enter a valid 10-digit mobile number")
        if User.objects.filter(phone=phone).exists():
            raise forms.ValidationError("This mobile number is already registered")
        return phone

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered")
        return email


class EmailLoginForm(StyledFormMixin, AuthenticationForm):
    username = forms.EmailField(label="Email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = CustomerProfile
        fields = ["full_name"]
        labels = {"full_name": "Full name"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()