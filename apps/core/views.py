from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from apps.orders.models import Order
from .forms import ContactForm
from .models import Subscriber
from django.shortcuts import render

from apps.catalogue.models import Category, Product


def home(request):
    # The owner lands on the panel. "View shop" (?shop=1) lets them browse the store.
    if request.user.is_superuser:
        if "shop" in request.GET:
            request.session["view_shop"] = True
        elif not request.session.get("view_shop"):
            return redirect("dashboard")
    categories = Category.objects.filter(is_active=True, parent__isnull=True)
    featured = (Product.objects
                .filter(is_active=True, is_featured=True)
                .prefetch_related("variants", "images"))
    # Show the items from the approved home design first, then any others.
    first = ["royal-bloom-dinner-set", "elegant-mug-set", "striped-ceramic-bowls", "modern-vase", "face-planter-pot"]
    featured = sorted(featured, key=lambda p: first.index(p.slug) if p.slug in first else len(first))[:5]
    return render(request, "home.html", {"categories": categories, "featured": featured})

def shop(request):
    products = Product.objects.filter(is_active=True).prefetch_related("variants", "images")
    return render(request, "pages/shop.html", {"products": products})


def contact(request):
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Message sent. We will reply by email.")
        else:
            messages.error(request, "Enter your name, a valid email and a message.")
        return redirect("contact")
    return render(request, "pages/contact.html")


@require_POST
def subscribe(request):
    email = request.POST.get("email", "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Enter a valid email address.")
    else:
        Subscriber.objects.get_or_create(email=email)
        messages.success(request, "Subscribed.")
    return redirect("home")


def track(request):
    context = {}
    if request.method == "POST":
        context["searched"] = True
        context["order"] = Order.objects.filter(
            order_number=request.POST.get("order_no", "").strip(),
            shipping_address__phone=request.POST.get("phone", "").strip(),
        ).first()
    return render(request, "pages/track.html", context)
