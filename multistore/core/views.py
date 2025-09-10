from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Sum, F, Count, Q
from django.contrib import messages
from django.urls import reverse
from django.db.models import Sum, F, FloatField
from django.db.models.functions import NullIf
from django.utils import timezone
from datetime import datetime, timedelta
from django.db.models import Sum, F, Q, Count, Avg, Max, Min, Case, When, Value
from .models import Tenant, User, Category, Color, InventoryItem, Buyer, Sale, SaleItem
from decimal import Decimal
from django.views.decorators.http import require_http_methods
from django.db.models.fields import FloatField, IntegerField, DecimalField
from .forms import (
    AdminSignUpForm, StaffLoginForm, CategoryForm, ColorForm,
    InventoryItemForm, BuyerForm, SaleCreateForm,RestockForm
)

def admin_signup(request):
    if request.method == "POST":
        form = AdminSignUpForm(request.POST)
        if form.is_valid():
            tenant = Tenant.objects.create(name=form.cleaned_data["store_name"])
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
                tenant=tenant,
                role=User.Roles.MAIN_ADMIN,
                is_staff=True,  # so they can access Django admin if needed
            )
            messages.success(request, f"System created. Your system key is: {tenant.system_key}")
            login(request, user)
            return redirect("dashboard")
    else:
        form = AdminSignUpForm()
    return render(request, "core/admin_signup.html", {"form": form})

def login_view(request):
    if request.method == "POST":
        form = StaffLoginForm(request.POST)
        if form.is_valid():
            from django.contrib.auth import authenticate
            user = authenticate(
                request,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
                system_key=form.cleaned_data["system_key"],
            )
            if user:
                login(request, user)
                return redirect("dashboard")
            messages.error(request, "Invalid credentials or system key.")
    else:
        form = StaffLoginForm()
    return render(request, "core/login.html", {"form": form})

@login_required
def logout_view(request):
    logout(request)
    return redirect("login")

""" @login_required
def dashboard(request):
    tenant = request.tenant

    # Sales per category
    sales_qs = SaleItem.objects.filter(sale__tenant=tenant)
    totals_per_cat = sales_qs.values("inventory_item__category__name").annotate(
        sold_qty=Sum("quantity"),
        revenue=Sum(F("price_at_sale") * F("quantity")),
    ).order_by("-sold_qty")

    most = totals_per_cat[0]["inventory_item__category__name"] if totals_per_cat else None
    least = totals_per_cat.last()["inventory_item__category__name"] if totals_per_cat else None

    # Inventory stats: keep total_cost + potential profit separate
    inv_stats = (
        InventoryItem.objects.filter(tenant=tenant)
        .values("category__name")
        .annotate(
            total_cost=Sum("cost_price", output_field=FloatField()),  # total batch cost
            total_quantity=Sum("quantity"),
            total_sales=Sum(F("selling_price") * F("quantity"), output_field=FloatField()),  # potential sales
        )
        .annotate(
            potential_profit=F("total_sales") - F("total_cost")
        )
    )

    # Out-of-stock items
    oos = InventoryItem.objects.filter(tenant=tenant, quantity__lte=0).select_related("category")

    # Total sales made so far
    total_sales_value = sales_qs.aggregate(s=Sum(F("price_at_sale") * F("quantity")))["s"] or 0

    return render(request, "core/dashboard.html", {
        "totals_per_cat": totals_per_cat,
        "most": most,
        "least": least,
        "inv_stats": inv_stats,
        "oos": oos,
        "total_sales_value": total_sales_value,
    }) """


@login_required
def dashboard(request):
    tenant = request.tenant
    
    # Get date range from request (default to last 30 days)
    days = int(request.GET.get('days', 30))
    end_date = timezone.now().date()
    start_date = end_date - timedelta(days=days)
    
    # Previous period for comparison
    prev_start_date = start_date - timedelta(days=days)
    prev_end_date = start_date
    
    # Current period sales
    current_sales_qs = SaleItem.objects.filter(
        sale__tenant=tenant,
        sale__created_at__date__range=[start_date, end_date]
    ).select_related('inventory_item')
    
    # Previous period sales
    previous_sales_qs = SaleItem.objects.filter(
        sale__tenant=tenant,
        sale__created_at__date__range=[prev_start_date, prev_end_date]
    )
    
    # === REVENUE METRICS ===
    current_revenue = current_sales_qs.aggregate(
        total=Sum(F("price_at_sale") * F("quantity"), output_field=DecimalField())
    )["total"] or Decimal('0')
    
    previous_revenue = previous_sales_qs.aggregate(
        total=Sum(F("price_at_sale") * F("quantity"), output_field=DecimalField())
    )["total"] or Decimal('0')
    
    revenue_growth = float((current_revenue - previous_revenue) / previous_revenue * 100) if previous_revenue > 0 else 0
    
    # === PROFIT METRICS (Manual Calculation) ===
    current_profit = Decimal('0')
    
    for sale_item in current_sales_qs:
        inventory = sale_item.inventory_item
        total_inventory_cost = inventory.cost_price
        total_inventory_quantity = inventory.quantity + sale_item.quantity  # Add back sold quantity for original total
        
        if total_inventory_quantity > 0:
            cost_per_unit = total_inventory_cost / total_inventory_quantity
            profit_per_unit = sale_item.price_at_sale - cost_per_unit
            item_profit = profit_per_unit * sale_item.quantity
            current_profit += item_profit
    
    profit_margin = float(current_profit / current_revenue * 100) if current_revenue > 0 else 0
    
    # === INVENTORY ANALYTICS ===
    inventory_stats = InventoryItem.objects.filter(tenant=tenant).aggregate(
        total_items=Sum('quantity'),
        total_cost=Sum('cost_price'),  # Since cost_price is total cost, don't multiply by quantity
        total_potential_value=Sum(F('selling_price') * F('quantity'), output_field=DecimalField()),
        unique_products=Count('id'),
        categories_count=Count('category', distinct=True)
    )
    
    # Calculate average margin manually for inventory
    total_inventory_items = InventoryItem.objects.filter(tenant=tenant)
    avg_margin_sum = Decimal('0')
    avg_margin_count = 0
    
    for item in total_inventory_items:
        if item.quantity > 0:  # Only calculate for items with stock
            cost_per_unit = item.cost_price / (item.quantity)
            if item.selling_price > 0:
                margin = (item.selling_price - cost_per_unit) / item.selling_price * 100
                avg_margin_sum += margin
                avg_margin_count += 1
    
    avg_margin = float(avg_margin_sum / avg_margin_count) if avg_margin_count > 0 else 0
    inventory_stats['avg_margin'] = avg_margin
    
    # === INVENTORY TURNOVER ===
    avg_inventory_value = inventory_stats['total_cost'] or Decimal('1')
    
    # Calculate COGS manually
    cogs = Decimal('0')
    for sale_item in current_sales_qs:
        inventory = sale_item.inventory_item
        total_inventory_quantity = inventory.quantity + sale_item.quantity  # Original total
        if total_inventory_quantity > 0:
            cost_per_unit = inventory.cost_price / total_inventory_quantity
            cogs += cost_per_unit * sale_item.quantity
    
    avg_inv_float = float(avg_inventory_value)
    cogs_float = float(cogs)
    
    inventory_turnover = (cogs_float / avg_inv_float * (365 / days)) if avg_inv_float > 0 else 0
    turnover_days = (avg_inv_float / cogs_float * days) if cogs_float > 0 else 0
    
    # === CATEGORY PERFORMANCE (Manual) ===
    category_data = {}
    
    for sale_item in current_sales_qs:
        category_name = sale_item.inventory_item.category.name
        
        if category_name not in category_data:
            category_data[category_name] = {
                'revenue': Decimal('0'),
                'quantity_sold': 0,
                'profit': Decimal('0'),
                'price_sum': Decimal('0'),
                'price_count': 0,
                'transactions': set()
            }
        
        # Calculate profit for this sale item
        inventory = sale_item.inventory_item
        total_inventory_quantity = inventory.quantity + sale_item.quantity
        if total_inventory_quantity > 0:
            cost_per_unit = inventory.cost_price / total_inventory_quantity
            profit_per_unit = sale_item.price_at_sale - cost_per_unit
            item_profit = profit_per_unit * sale_item.quantity
        else:
            item_profit = Decimal('0')
        
        # Aggregate data
        category_data[category_name]['revenue'] += sale_item.price_at_sale * sale_item.quantity
        category_data[category_name]['quantity_sold'] += sale_item.quantity
        category_data[category_name]['profit'] += item_profit
        category_data[category_name]['price_sum'] += sale_item.price_at_sale
        category_data[category_name]['price_count'] += 1
        category_data[category_name]['transactions'].add(sale_item.sale_id)
    
    # Convert to list format
    category_performance = []
    for category_name, data in category_data.items():
        avg_selling_price = data['price_sum'] / data['price_count'] if data['price_count'] > 0 else Decimal('0')
        margin = float(data['profit'] / data['revenue'] * 100) if data['revenue'] > 0 else 0
        
        category_performance.append({
            'inventory_item__category__name': category_name,
            'revenue': data['revenue'],
            'quantity_sold': data['quantity_sold'],
            'profit': data['profit'],
            'avg_selling_price': avg_selling_price,
            'margin': margin,
            'transactions': len(data['transactions'])
        })
    
    # Sort by revenue
    category_performance.sort(key=lambda x: x['revenue'], reverse=True)
    
    # === TOP PERFORMING PRODUCTS (Manual) ===
    product_data = {}
    
    for sale_item in current_sales_qs:
        product_key = (sale_item.inventory_item.name, sale_item.inventory_item.category.name)
        
        if product_key not in product_data:
            product_data[product_key] = {
                'revenue': Decimal('0'),
                'quantity_sold': 0,
                'profit': Decimal('0'),
                'price_sum': Decimal('0'),
                'price_count': 0
            }
        
        # Calculate profit
        inventory = sale_item.inventory_item
        total_inventory_quantity = inventory.quantity + sale_item.quantity
        if total_inventory_quantity > 0:
            cost_per_unit = inventory.cost_price / total_inventory_quantity
            profit_per_unit = sale_item.price_at_sale - cost_per_unit
            item_profit = profit_per_unit * sale_item.quantity
        else:
            item_profit = Decimal('0')
        
        product_data[product_key]['revenue'] += sale_item.price_at_sale * sale_item.quantity
        product_data[product_key]['quantity_sold'] += sale_item.quantity
        product_data[product_key]['profit'] += item_profit
        product_data[product_key]['price_sum'] += sale_item.price_at_sale
        product_data[product_key]['price_count'] += 1
    
    # Convert to list format
    top_products = []
    for (product_name, category_name), data in product_data.items():
        avg_price = data['price_sum'] / data['price_count'] if data['price_count'] > 0 else Decimal('0')
        
        top_products.append({
            'inventory_item__name': product_name,
            'inventory_item__category__name': category_name,
            'revenue': data['revenue'],
            'quantity_sold': data['quantity_sold'],
            'profit': data['profit'],
            'avg_price': avg_price
        })
    
    # Sort and limit to top 10
    top_products.sort(key=lambda x: x['revenue'], reverse=True)
    top_products = top_products[:10]
    
    # === INVENTORY HEALTH ===
    inventory_health = InventoryItem.objects.filter(tenant=tenant).values(
        'category__name'
    ).annotate(
        total_quantity=Sum('quantity'),
        total_value=Sum(F('selling_price') * F('quantity'), output_field=DecimalField()),
        avg_cost=Avg('cost_price', output_field=DecimalField()),
        avg_price=Avg('selling_price', output_field=DecimalField()),
        low_stock_count=Count(Case(When(quantity__lt=F('reorder_level'), then=1))),
        out_of_stock_count=Count(Case(When(quantity=0, then=1))),
        overstock_count=Count(Case(When(quantity__gt=F('max_stock_level'), then=1))),
        items_count=Count('id')
    ).order_by('-total_value')
    
    # === SALES TRENDS (Daily breakdown) ===
    daily_sales = []
    for i in range(days):
        day = end_date - timedelta(days=i)
        day_sales = SaleItem.objects.filter(
            sale__tenant=tenant,
            sale__created_at__date=day
        ).aggregate(
            revenue=Sum(F("price_at_sale") * F("quantity"), output_field=DecimalField()) or Decimal('0'),
            quantity=Sum("quantity") or 0,
            transactions=Count('sale__id', distinct=True) or 0
        )
        daily_sales.append({
            'date': day,
            'revenue': day_sales['revenue'] or Decimal('0'),
            'quantity': day_sales['quantity'] or 0,
            'transactions': day_sales['transactions'] or 0
        })
    daily_sales.reverse()  # Chronological order
    
    # === ALERTS & NOTIFICATIONS ===
    low_stock_items = InventoryItem.objects.filter(
        tenant=tenant,
        quantity__lt=F('reorder_level'),
        quantity__gt=0
    ).select_related('category')
    
    out_of_stock = InventoryItem.objects.filter(
        tenant=tenant,
        quantity=0
    ).select_related('category')
    
    slow_moving = InventoryItem.objects.filter(
        tenant=tenant
    ).exclude(
        id__in=SaleItem.objects.filter(
            sale__tenant=tenant,
            sale__created_at__gte=timezone.now() - timedelta(days=30)
        ).values_list('inventory_item_id', flat=True)
    ).filter(quantity__gt=0)
    
    # High performing categories (above average margin)
    avg_margin_all = sum(cat['margin'] for cat in category_performance) / len(category_performance) if category_performance else 0
    high_performance_categories = [cat for cat in category_performance if cat['margin'] > avg_margin_all]
    
    # === ABC ANALYSIS ===
    total_revenue_for_abc = sum(cat['revenue'] for cat in category_performance) or Decimal('1')
    abc_analysis = []
    cumulative_revenue = Decimal('0')
    
    for category in category_performance:
        category_revenue = category['revenue'] or Decimal('0')
        cumulative_revenue += category_revenue
        cumulative_percentage = float(cumulative_revenue / total_revenue_for_abc * 100)
        
        if cumulative_percentage <= 80:
            abc_class = 'A'
        elif cumulative_percentage <= 95:
            abc_class = 'B'
        else:
            abc_class = 'C'
            
        category['abc_class'] = abc_class
        category['cumulative_percentage'] = cumulative_percentage
        abc_analysis.append(category.copy())
    
    # === FINANCIAL RATIOS ===
    current_revenue_float = float(current_revenue)
    current_profit_float = float(current_profit)
    total_cost_float = float(inventory_stats['total_cost'] or Decimal('0'))
    
    gross_margin_ratio = (current_profit_float / current_revenue_float * 100) if current_revenue_float > 0 else 0
    inventory_to_sales_ratio = (total_cost_float / current_revenue_float) if current_revenue_float > 0 else 0
    
    context = {
        # Basic metrics
        'total_sales_value': current_revenue,
        'total_profit': current_profit,
        'profit_margin': profit_margin,
        'revenue_growth': revenue_growth,
        
        # Inventory metrics
        'total_inventory_value': inventory_stats['total_cost'],
        'total_items': inventory_stats['total_items'],
        'inventory_turnover': inventory_turnover,
        'turnover_days': turnover_days,
        'unique_products': inventory_stats['unique_products'],
        'categories_count': inventory_stats['categories_count'],
        
        # Performance data
        'category_performance': category_performance,
        'top_products': top_products,
        'inventory_health': inventory_health,
        'abc_analysis': abc_analysis,
        'daily_sales': daily_sales,
        
        # Alerts
        'low_stock_items': low_stock_items,
        'low_stock_count': low_stock_items.count(),
        'out_of_stock': out_of_stock,
        'oos_count': out_of_stock.count(),
        'slow_moving_items': slow_moving,
        'slow_moving_count': slow_moving.count(),
        'high_performance_categories': high_performance_categories,
        
        # Additional metrics
        'avg_transaction_value': float(current_revenue / current_sales_qs.aggregate(Count('sale', distinct=True))['sale__count']) if current_sales_qs.exists() and current_sales_qs.aggregate(Count('sale', distinct=True))['sale__count'] > 0 else 0,
        'gross_margin_ratio': gross_margin_ratio,
        'inventory_to_sales_ratio': inventory_to_sales_ratio,
        'days_selected': days,
        'date_range': f"{start_date} to {end_date}",
        
        # Legacy compatibility
        'most': category_performance[0]['inventory_item__category__name'] if category_performance else None,
        'least': category_performance[-1]['inventory_item__category__name'] if category_performance else None,
        'totals_per_cat': category_performance,
        'inv_stats': inventory_health,
        'oos': out_of_stock,
    }
    
    return render(request, "core/dashboard.html", context)
@login_required
def category_list_create(request):
    tenant = request.tenant
    form = CategoryForm(request.POST or None, tenant=tenant)  # Pass tenant to form
    
    if request.method == "POST":
        if form.is_valid():
            # Create the category with all form data including category_type
            category = form.save(commit=False)
            category.tenant = tenant
            category.save()
            messages.success(request, "Category added.")
            return redirect("categories")
    
    categories = Category.objects.filter(tenant=tenant)
    return render(request, "core/categories.html", {"form": form, "categories": categories})

@login_required
def category_delete(request, pk):
    tenant = request.tenant
    cat = get_object_or_404(Category, pk=pk, tenant=tenant)
    cat.delete()
    messages.success(request, "Category deleted.")
    return redirect("categories")

@login_required
def color_list_create(request):
    tenant = request.tenant
    form = ColorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        Color.objects.create(tenant=tenant, name=form.cleaned_data["name"])
        messages.success(request, "Color added.")
        return redirect("colors")
    colors = Color.objects.filter(tenant=tenant)
    return render(request, "core/colors.html", {"form": form, "colors": colors})

@login_required
def inventory_list_create(request):
    tenant = request.tenant
    form = InventoryItemForm(request.POST or None)
    form.fields["category"].queryset = Category.objects.filter(tenant=tenant)
    form.fields["color"].queryset = Color.objects.filter(tenant=tenant)
    if request.method == "POST" and form.is_valid():
        InventoryItem.objects.create(
            tenant=tenant,
            category=form.cleaned_data["category"],
            color=form.cleaned_data["color"],
            quantity=form.cleaned_data["quantity"],
            cost_price=form.cleaned_data["cost_price"],
            selling_price=form.cleaned_data["selling_price"],
        )
        messages.success(request, "Inventory item added/updated.")
        return redirect("inventory")
    items = InventoryItem.objects.filter(tenant=tenant).select_related("category","color")
    return render(request, "core/inventory.html", {"form": form, "items": items})


@login_required
def sell(request):
    tenant = request.tenant

    if request.method == "POST":
        form = SaleCreateForm(request.POST, tenant=tenant)
        if form.is_valid():
            category = form.cleaned_data["category"]
            color = form.cleaned_data["color"]
            qty = form.cleaned_data["quantity"]

            # Find the inventory item
            inv = get_object_or_404(InventoryItem, tenant=tenant, category=category, color=color)

            if inv.quantity < qty:
                messages.error(request, "Insufficient stock.")
                return redirect("sell")

            buyer, _ = Buyer.objects.get_or_create(
                tenant=tenant,
                name=form.cleaned_data["buyer_name"].strip(),
                defaults={
                    "phone": form.cleaned_data.get("buyer_phone", ""),
                    "address": form.cleaned_data.get("buyer_address", ""),
                },
            )
            sale = Sale.objects.create(tenant=tenant, buyer=buyer, sold_by=request.user)
            SaleItem.objects.create(
                sale=sale,
                inventory_item=inv,
                quantity=qty,
                price_at_sale=inv.selling_price,
            )
            messages.success(request, "Sale recorded.")
            return redirect("dashboard")
    else:
        # ✅ If category_id is passed in querystring, preselect it in the form
        category_id = request.GET.get("category_id")
        initial_data = {}
        if category_id:
            try:
                category = Category.objects.get(id=category_id, tenant=tenant)
                initial_data["category"] = category
            except Category.DoesNotExist:
                pass
        form = SaleCreateForm(tenant=tenant, initial=initial_data)

    # For searching categories
    q = request.GET.get("q", "").strip()
    categories = Category.objects.filter(tenant=tenant)
    if q:
        categories = categories.filter(name__icontains=q)

    return render(request, "core/sell.html", {"form": form, "categories": categories})
@login_required
def buyers(request):
    tenant = request.tenant
    q = request.GET.get("q", "").strip()

    buyers = Buyer.objects.filter(tenant=tenant)
    if q:
        buyers = buyers.filter(Q(name__icontains=q) | Q(phone__icontains=q))[:2]  # ✅ limit to 2 when searching

    history = (
        Sale.objects.filter(tenant=tenant)
        .select_related("buyer", "sold_by")
        .prefetch_related("items__inventory_item__category")  # ✅ so we can show category type
        .order_by("-created_at")
    )

    return render(
        request,
        "core/buyers.html",
        {
            "buyers": buyers,
            "history": history,
        },
    )

@login_required
def users_admin(request):
    """Main admin can manage staff & delete users/admin."""
    if not request.user.is_admin():
        messages.error(request, "Admins only.")
        return redirect("dashboard")
    tenant = request.tenant
    users = User.objects.filter(tenant=tenant).order_by("-date_joined")
    if request.method == "POST":
        # Simple creator: username+email; temp password 'ChangeMe123!'
        uname = request.POST.get("username")
        email = request.POST.get("email","")
        role = request.POST.get("role","STAFF")
        if uname:
            User.objects.create_user(username=uname, email=email, password="ChangeMe123!", tenant=tenant, role=role)
            messages.success(request, f"User {uname} created with temp password.")
            return redirect("users_admin")
    return render(request, "core/users_admin.html", {"users": users, "system_key": tenant.system_key})

@login_required
def user_delete(request, pk):
    if not request.user.is_admin():
        messages.error(request, "Admins only.")
        return redirect("dashboard")
    tenant = request.tenant
    u = get_object_or_404(User, pk=pk, tenant=tenant)
    if u == request.user:
        messages.error(request, "You cannot delete yourself.")
    else:
        u.delete()
        messages.success(request, "User deleted.")
    return redirect("users_admin")

@login_required
@require_http_methods(["GET", "POST"])
def delete_my_admin_and_tenant(request):
    """
    Allows a main admin to delete themselves AND their entire tenant (danger!).
    GET: Shows confirmation page with safety measures
    POST: Actually performs the deletion
    """
    
    # Check if user is admin
    if not request.user.is_admin():
        messages.error(request, "Admins only.")
        return redirect("dashboard")
    
    # Check if user is main admin
    if request.user.role != 'MAIN_ADMIN':
        messages.error(request, "Only main admins can delete the entire system.")
        return redirect("dashboard")
    
    if request.method == 'GET':
        # Show the confirmation page
        return render(request, 'core/delete_system_confirm.html')
    
    elif request.method == 'POST':
        # Perform the actual deletion
        tenant = request.tenant
        
        # Log the deletion attempt for audit purposes
        import logging
        logger = logging.getLogger(__name__)
        logger.critical(f"SYSTEM DELETION: Admin {request.user.username} (ID: {request.user.id}) "
                       f"is deleting tenant {tenant.name} (ID: {tenant.id}) at {timezone.now()}")
        
        try:
            # Store tenant name for the success message
            tenant_name = tenant.name
            
            # This will cascade delete everything (users, inventory, sales, etc.)
            tenant.delete()
            
            # Log successful deletion
            logger.critical(f"SYSTEM DELETION COMPLETED: Tenant {tenant_name} has been permanently deleted")
            
            # Add success message and redirect to login
            messages.success(request, 
                f"Your admin account and the entire {tenant_name} system have been permanently deleted. "
                "All data has been removed and cannot be recovered.")
            
            return redirect("login")
            
        except Exception as e:
            # Log the error
            logger.error(f"SYSTEM DELETION FAILED: Error deleting tenant {tenant.name}: {str(e)}")
            
            # Show error message
            messages.error(request, 
                f"An error occurred while deleting the system: {str(e)}. "
                "Please try again or contact support if the problem persists.")
            
            return render(request, 'core/delete_system_confirm.html')


@login_required
def restock_item(request, pk):   # 👈 add pk here
    item = get_object_or_404(InventoryItem, pk=pk)

    if request.method == "POST":
        form = RestockForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            return redirect("inventory")  # adjust to your inventory page name
    else:
        form = RestockForm(instance=item)

    return render(request, "core/restock_item.html", {"form": form, "item": item})

@login_required
def delete_inventory_item(request, pk):
    tenant = request.tenant
    item = get_object_or_404(InventoryItem, pk=pk, tenant=tenant)
    if request.method == "POST":
        item.delete()
        messages.success(request, "Inventory item deleted successfully.")
        return redirect("inventory")
    return render(request, "core/confirm_delete.html", {"item": item})

def delete_buyer(request, pk):
    tenant = request.tenant
    buyer = get_object_or_404(Buyer, pk=pk, tenant=tenant)
    buyer.delete()
    messages.success(request, f"Buyer {buyer.name} deleted successfully.")
    return redirect("buyers")

def delete_all_buyers(request):
    tenant = request.tenant
    Buyer.objects.filter(tenant=tenant).delete()
    messages.success(request, "All buyers deleted successfully.")
    return redirect("buyers")

def is_main_admin(user):
    return user.is_authenticated and user.role == 'MAIN_ADMIN'

@login_required
@user_passes_test(is_main_admin)
def custom_admin_dashboard(request):
    # Get counts for all models
    context = {
        'tenant_count': Tenant.objects.count(),
        'user_count': User.objects.count(),
        'category_count': Category.objects.count(),
        'color_count': Color.objects.count(),
        'inventory_count': InventoryItem.objects.count(),
        'buyer_count': Buyer.objects.count(),
        'sale_count': Sale.objects.count(),
        'sale_item_count': SaleItem.objects.count(),
        'recent_users': User.objects.order_by('-date_joined')[:5],
        'recent_sales': Sale.objects.order_by('-created_at')[:5],
    }
    return render(request, 'core/custom_admin.html', context)


@login_required
def daily_sales_report(request):
    tenant = request.tenant
    today = timezone.now().date()

    sales_today = SaleItem.objects.filter(
        sale__tenant=tenant,
        sale__created_at__date=today
    ).select_related("inventory_item", "sale")

    total_profit = Decimal("0")
    sales_data = []

    for sale_item in sales_today:
        inventory = sale_item.inventory_item
        total_inventory_quantity = inventory.quantity + sale_item.quantity  # original total
        if total_inventory_quantity > 0:
            cost_per_unit = inventory.cost_price / total_inventory_quantity
            profit_per_unit = sale_item.price_at_sale - cost_per_unit
            item_profit = profit_per_unit * sale_item.quantity
        else:
            item_profit = Decimal("0")

        total_profit += item_profit

        sales_data.append({
            "item_name": inventory.name,
            "category": inventory.category.name,
            "category_type": sale_item.inventory_item.category.get_category_type_display(),
            "price": sale_item.price_at_sale,
            "quantity": sale_item.quantity,
            "time": sale_item.sale.created_at,
            "profit": item_profit,
        })

    context = {
        "sales_data": sales_data,
        "total_profit": total_profit,
        "today": today,
    }
    return render(request, "core/daily_sales_report.html", context)

from django.contrib import messages

@login_required
def delete_all_categories(request):
    tenant = request.tenant
    
    if request.method == "POST":
        # Get the count before deletion for the message
        category_count = Category.objects.filter(tenant=tenant).count()
        
        # Delete all categories for this tenant
        Category.objects.filter(tenant=tenant).delete()
        
        messages.success(request, f"Successfully deleted all {category_count} categories.")
        return redirect("categories")
    
    # If it's a GET request, redirect to categories page
    return redirect("categories")
