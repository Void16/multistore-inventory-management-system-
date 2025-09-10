from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from core.models import Tenant, Category, Color, InventoryItem, Buyer, Sale, SaleItem

User = get_user_model()

class AdminSignUpForm(forms.Form):
    store_name = forms.CharField(max_length=150)
    username = forms.CharField(max_length=150)
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)

class StaffLoginForm(forms.Form):
    username = forms.CharField()
    password = forms.CharField(widget=forms.PasswordInput)
    system_key = forms.UUIDField(help_text="Enter the system key provided by your main admin.")

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "category_type"]
    
    def __init__(self, *args, **kwargs):
        self.tenant = kwargs.pop('tenant', None)
        super().__init__(*args, **kwargs)
    
    def clean(self):
        cleaned_data = super().clean()
        name = cleaned_data.get('name')
        category_type = cleaned_data.get('category_type')
        
        if name and category_type and self.tenant:
            # Check if a category with the same tenant, name, and type already exists
            if Category.objects.filter(
                tenant=self.tenant,
                name=name,
                category_type=category_type
            ).exists():
                raise ValidationError(
                    f"A category with the name '{name}' and type '{category_type}' already exists for this tenant."
                )
        
        return cleaned_data

class ColorForm(forms.ModelForm):
    class Meta:
        model = Color
        fields = ["name"]

class InventoryItemForm(forms.ModelForm):
    class Meta:
        model = InventoryItem
        fields = ["category", "color", "quantity", "cost_price", "selling_price"]

class BuyerForm(forms.ModelForm):
    class Meta:
        model = Buyer
        fields = ["name", "phone", "address"]

class SaleCreateForm(forms.Form):
    category = forms.ModelChoiceField(queryset=Category.objects.none())
    color = forms.ModelChoiceField(queryset=Color.objects.none(), required=False)
    quantity = forms.IntegerField(min_value=1)
    buyer_name = forms.CharField()
    buyer_phone = forms.CharField(required=False)
    buyer_address = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        tenant = kwargs.pop("tenant")
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(tenant=tenant)
        self.fields["color"].queryset = Color.objects.filter(tenant=tenant)


class RestockForm(forms.ModelForm):
    added_quantity = forms.IntegerField(
        min_value=1,
        label="Quantity to Add",
        help_text="Enter how many items you are restocking."
    )

    class Meta:
        model = InventoryItem
        fields = []  # we don’t directly edit quantity, we calculate it

    def save(self, commit=True):
        item = super().save(commit=False)
        # increase the quantity
        item.quantity += self.cleaned_data["added_quantity"]
        if commit:
            item.save()
        return item