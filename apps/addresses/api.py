from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Pincode


@require_GET
def pincode_check(request, code):
    if not (code.isdigit() and len(code) == 6):
        return JsonResponse({"error": "Enter a valid 6-digit pincode."}, status=400)

    pin = Pincode.objects.filter(code=code).first()
    if not pin or not pin.is_serviceable:
        return JsonResponse({"serviceable": False})

    return JsonResponse({
        "serviceable": True,
        "city": pin.city,
        "state": pin.state,
        "cod": pin.cod_available,
        "days": pin.estimated_days,
    })