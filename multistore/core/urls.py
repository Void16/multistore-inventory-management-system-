from django.urls import path
from . import views

urlpatterns = [
    path("signup/", views.admin_signup, name="admin_signup"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("", views.dashboard, name="dashboard"),

    path("categories/", views.category_list_create, name="categories"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("colors/", views.color_list_create, name="colors"),
    path("inventory/", views.inventory_list_create, name="inventory"),
    path("sell/", views.sell, name="sell"),
    path("buyers/", views.buyers, name="buyers"),

    path("users/", views.users_admin, name="users_admin"),
    path("users/<int:pk>/delete/", views.user_delete, name="user_delete"),
    path("danger/delete-tenant/", views.delete_my_admin_and_tenant, name="delete_tenant"),
    path("restock/<int:pk>/", views.restock_item, name="restock_item"),
    path("inventory/<int:pk>/delete/", views.delete_inventory_item, name="delete_inventory_item"),

    path("buyers/", views.buyers, name="buyers"),
    path("buyers/delete/<int:pk>/", views.delete_buyer, name="delete_buyer"),
    path("buyers/delete_all/", views.delete_all_buyers, name="delete_all_buyers"),
    path('custom-admin/', views.custom_admin_dashboard, name='custom_admin'),
    path("daily-sales-report/", views.daily_sales_report, name="daily_sales_report"),
    path('categories/delete-all/', views.delete_all_categories, name='delete_all_categories'),
]
