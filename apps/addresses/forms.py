from django import forms

from .models import Address, Pincode

INPUT = ("w-full rounded border border-stone-300 bg-white px-3 py-2 text-sm "
         "focus:outline-none focus:ring-2 focus:ring-brand")


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ["full_name", "phone", "line1", "line2", "landmark",
                  "pincode", "city", "state", "address_type", "is_default"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, f in self.fields.items():
            if name != "is_default":
                f.widget.attrs["class"] = INPUT
        # city and state are filled from our pincode list
        self.fields["city"].required = False
        self.fields["state"].required = False

    def clean(self):
        data = super().clean()
        code = data.get("pincode")
        if code:
            pin = Pincode.objects.filter(code=code, is_serviceable=True).first()
            if not pin:
                self.add_error("pincode", "Sorry, we do not deliver to this pincode yet.")
            else:
                data["city"] = pin.city
                data["state"] = pin.state
        return data