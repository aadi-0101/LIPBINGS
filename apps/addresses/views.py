from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AddressForm
from .models import Address
from django.utils.http import url_has_allowed_host_and_scheme
def _safe_next(request):
    nxt = request.POST.get("next") or request.GET.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(
            nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return ""
@login_required
def address_list(request):
    addresses = Address.objects.filter(user=request.user)
    return render(request, "addresses/list.html", {"addresses": addresses})


@login_required
def address_create(request):
    form = AddressForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        address = form.save(commit=False)
        address.user = request.user                      # never trust the browser for this
        address.save()
        messages.success(request, "Address saved.")
        return redirect(_safe_next(request) or "address_list")
    return render(request, "addresses/form.html",
                  {"form": form, "title": "Add new address", "next": _safe_next(request)})

@login_required
def address_edit(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)   # only your own address
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Address updated.")
        return redirect("address_list")
    return render(request, "addresses/form.html", {"form": form, "title": "Edit address"})


@login_required
@require_POST
def address_delete(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    was_default = address.is_default
    address.delete()
    if was_default:                                      # promote another address
        nxt = Address.objects.filter(user=request.user).first()
        if nxt:
            nxt.is_default = True
            nxt.save()
    messages.success(request, "Address deleted.")
    return redirect("address_list")


@login_required
@require_POST
def address_make_default(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.is_default = True
    address.save()
    messages.success(request, "Default address updated.")
    return redirect("address_list")