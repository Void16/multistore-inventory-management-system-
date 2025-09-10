from django.contrib import admin
from .models import Tenant, User, Category, Color, InventoryItem, Buyer, Sale, SaleItem
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Tenant/Role", {"fields": ("tenant","role")}),
    )
    list_display = ("username","email","tenant","role","is_staff","is_superuser")

admin.site.register(Tenant)
admin.site.register(Category)
admin.site.register(Color)
admin.site.register(InventoryItem)
admin.site.register(Buyer)
admin.site.register(Sale)
admin.site.register(SaleItem)
