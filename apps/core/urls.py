from django.urls import path
from django.views.generic import TemplateView

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("shop/", views.shop, name="shop"),
    path("contact/", views.contact, name="contact"),
    path("subscribe/", views.subscribe, name="subscribe"),
    path("track/", views.track, name="track"),
]
urlpatterns += [
    path(f"{name}/", TemplateView.as_view(template_name=f"pages/{name}.html"), name=name)
    for name in ['about', 'blog', 'wishlist', 'faq', 'shipping', 'returns', 'privacy', 'terms']
]
