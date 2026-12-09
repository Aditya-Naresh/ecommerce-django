from django.urls import path

from . import views

urlpatterns = [
    path("", views.useradmin, name="useradmin"),
    path("unauthorized/", views.decorator, name="decorator"),
    path("settings/", views.shop_settings, name="shop_settings"),
    path("activity/", views.activity_log, name="activity_log"),
    path("download_sales_report/", views.download_sales_report, name="download_sales_report"),
    # Users
    path("customers/", views.customers, name="customers"),
    path("block_user/<int:user_id>/", views.block_user, name="block_user"),
    path("unblock_user/<int:user_id>/", views.unblock_user, name="unblock_user"),
    path("admin_list/", views.admin_list, name="admin_list"),
    path("delete_admin/<int:user_id>/", views.delete_admin, name="delete_admin"),
    path("create_admin/", views.create_admin, name="create_admin"),
    # Categories
    path("categories/", views.categories, name="categories"),
    path("add_category/", views.add_category, name="add_category"),
    path("edit_category/<int:pk>/", views.edit_category, name="edit_category"),
    path("delete_category/<int:pk>/", views.delete_category, name="delete_category"),
    # Brands
    path("brands/", views.brands, name="brands"),
    path("add_brand/", views.add_brand, name="add_brand"),
    path("edit_brand/<int:pk>/", views.edit_brand, name="edit_brand"),
    path("delete_brand/<int:pk>/", views.delete_brand, name="delete_brand"),
    # Products
    path("products/", views.products, name="products"),
    path("add_product/", views.add_product, name="add_product"),
    path("edit_product/<int:pk>/", views.edit_product, name="edit_product"),
    path("delete_product/<int:pk>/", views.delete_product, name="delete_product"),
    path("delete_image/<int:image_id>/", views.delete_image, name="delete_image"),
    # Variations, colors, sizes
    path("variations/", views.variations, name="variations"),
    path("add_variation/", views.add_variation, name="add_variation"),
    path("edit_variation/<int:pk>/", views.edit_variation, name="edit_variation"),
    path("delete_variation/<int:pk>/", views.delete_variation, name="delete_variation"),
    path("colors_size/", views.colors_size, name="colors_size"),
    path("add_size/", views.add_size, name="add_size"),
    path("delete_size/<int:pk>/", views.delete_size, name="delete_size"),
    path("add_color/", views.add_color, name="add_color"),
    path("delete_color/<int:pk>/", views.delete_color, name="delete_color"),
    # Orders
    path("orders/", views.orders, name="orders"),
    path("new_orders/", views.new_orders, name="new_orders"),
    path("cancelled_orders/", views.cancelled_orders, name="cancelled_orders"),
    path("order_detail/<int:order_id>/", views.order_detail, name="order_detail_table"),
    path("ship/<int:order_id>/", views.ship, name="ship"),
    path("deliver/<int:order_id>/", views.deliver, name="deliver"),
    path("restock/<int:order_id>/", views.restock, name="restock"),
    path("refund_payment/<int:order_id>/", views.refund_payment, name="refund"),
    # Offers & coupons
    path("product_offer/", views.product_offer, name="product_offer"),
    path("add_product_offer/", views.add_product_offer, name="add_product_offer"),
    path("edit_product_offer/<int:pk>/", views.edit_product_offer, name="edit_product_offer"),
    path("delete_product_offer/<int:pk>/", views.delete_product_offer, name="delete_product_offer"),
    path("category_offer/", views.category_offer, name="category_offer"),
    path("add_category_offer/", views.add_category_offer, name="add_category_offer"),
    path("edit_category_offer/<int:pk>/", views.edit_category_offer, name="edit_category_offer"),
    path("delete_category_offer/<int:pk>/", views.delete_category_offer, name="delete_category_offer"),
    path("coupons/", views.coupons, name="coupons"),
    path("add_coupon/", views.add_coupon, name="add_coupon"),
    path("edit_coupon/<int:pk>/", views.edit_coupon, name="edit_coupon"),
    path("delete_coupon/<int:pk>/", views.delete_coupon, name="delete_coupon"),
]
