from django.db import models, transaction
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.utils import timezone
import uuid
from django.db.models import F, Sum, Q, CheckConstraint

class Tenant(models.Model):
    """Each 'main admin' owns one isolated tenant (aka store/system)."""
    name = models.CharField(max_length=150)
    system_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.system_key})"

class User(AbstractUser):
    class Roles(models.TextChoices):
        MAIN_ADMIN = "MAIN_ADMIN", "Main Admin"
        STAFF = "STAFF", "Staff"

    tenant = models.ForeignKey(Tenant, null=True, blank=True, on_delete=models.CASCADE, related_name="users")
    role = models.CharField(max_length=20, choices=Roles.choices, default=Roles.STAFF)

    def is_admin(self):
        return self.role == self.Roles.MAIN_ADMIN

class Category(models.Model):
    CATEGORY_TYPE_CHOICES = [
        ("ADULT", "Adult"),
        ("KID", "Kid"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=120)
    category_type = models.CharField(
        max_length=10,
        choices=CATEGORY_TYPE_CHOICES,
        default="ADULT"
    )

    class Meta:
        unique_together = [("tenant", "name", "category_type")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_category_type_display()})"


class Color(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="colors")
    name = models.CharField(max_length=60)

    class Meta:
        unique_together = [("tenant", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name

class InventoryItem(models.Model):
    """
    Represents a sellable unit within a Category with optional Color variant.
    Holds quantity and prices.
    """
    #name = models.CharField(max_length=200)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="inventory")
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="items")
    color = models.ForeignKey(Color, null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    name = models.CharField(max_length=200, default="Unnamed Item")
    quantity = models.PositiveIntegerField(default=0)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)

    reorder_level = models.PositiveIntegerField(default=5)  # ✅ Add this: threshold for restocking
    max_stock_level = models.PositiveIntegerField(default=100)
    class Meta:
        constraints = [
            CheckConstraint(check=Q(selling_price__gte=0), name="selling_price_nonneg"),
            CheckConstraint(check=Q(cost_price__gte=0), name="cost_price_nonneg"),
        ]
        unique_together = [("tenant", "category", "color")]

    def __str__(self):
        label = self.category.name
        if self.color:
            label += f" - {self.color.name}"
        return label

    @property
    def is_out_of_stock(self):
        return self.quantity <= 0

    @property
    def unit_margin(self):
        return self.selling_price - self.cost_price

class Buyer(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="buyers")
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.name

class Sale(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="sales")
    buyer = models.ForeignKey(Buyer, on_delete=models.CASCADE, related_name="sales")
    sold_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sales")
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def total(self):
        return self.items.aggregate(s=Sum(F("price_at_sale") * F("quantity")))["s"] or 0

class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    inventory_item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name="sale_items")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    price_at_sale = models.DecimalField(max_digits=12, decimal_places=2)

    def clean(self):
        # (Optional) extra validation hooks
        pass

    def save(self, *args, **kwargs):
        # Atomic, safe inventory decrement with row lock
        with transaction.atomic():
            inv = InventoryItem.objects.select_for_update().get(pk=self.inventory_item_id)
            if inv.quantity < self.quantity:
                raise ValueError("Insufficient stock for this item.")
            inv.quantity = F("quantity") - self.quantity
            inv.save(update_fields=["quantity"])
            super().save(*args, **kwargs)
