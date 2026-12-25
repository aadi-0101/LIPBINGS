from django import forms

from apps.catalogue.models import Category, Product


class PriceMixin:
    def clean(self):
        data = super().clean()
        if data.get("price") and data.get("mrp") and data["price"] > data["mrp"]:
            raise forms.ValidationError("Selling price cannot be more than MRP.")
        return data


class VariantForm(PriceMixin, forms.Form):
    mrp = forms.DecimalField(min_value=1, decimal_places=2, max_digits=10)
    price = forms.DecimalField(min_value=1, decimal_places=2, max_digits=10)
    stock = forms.IntegerField(min_value=0)


class ProductForm(PriceMixin, forms.Form):
    name = forms.CharField(max_length=200)
    category = forms.ModelChoiceField(Category.objects.filter(is_active=True))
    mrp = forms.DecimalField(label="MRP", min_value=1, decimal_places=2, max_digits=10)
    price = forms.DecimalField(label="Selling price", min_value=1, decimal_places=2, max_digits=10)
    stock = forms.IntegerField(min_value=0)
    photo = forms.ImageField()
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))


class DetailsForm(forms.ModelForm):
    """Everything about a product except price, stock and photos."""

    class Meta:
        model = Product
        fields = ["name", "category", "material", "short_description", "description",
                  "care_instructions", "is_handmade", "is_microwave_safe",
                  "is_dishwasher_safe", "is_active", "is_featured"]
        labels = {"is_active": "Live on the shop", "is_featured": "Show on home page",
                  "is_handmade": "Handmade", "is_microwave_safe": "Microwave safe",
                  "is_dishwasher_safe": "Dishwasher safe"}
        widgets = {"description": forms.Textarea(attrs={"rows": 5}),
                   "care_instructions": forms.Textarea(attrs={"rows": 2})}