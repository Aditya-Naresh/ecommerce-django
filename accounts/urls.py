from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard_root"),
    path("register/", views.register, name="register"),
    path("register/<str:ref_code>/", views.register, name="register_with_ref"),
    path("login/", views.login, name="login"),
    path("logout/", views.logout, name="logout"),
    path("activate/<uidb64>/<token>/", views.activate, name="activate"),
    path("forgotPassword/", views.forgot_password, name="forgotPassword"),
    path("reset_password_validate/<uidb64>/<token>/", views.reset_password_validate, name="reset_password_validate"),
    path("resetPassword/", views.reset_password, name="resetPassword"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("my_orders/", views.my_orders, name="my_orders"),
    path("edit_profile/", views.edit_profile, name="edit_profile"),
    path("change_password/", views.change_password, name="change_password"),
    path("order_detail/<int:order_id>/", views.order_detail, name="order_detail"),
    path("addressbook/", views.addressbook, name="addressbook"),
    path("settings/", views.account_settings, name="account_settings"),
    path("settings/delete/", views.delete_account, name="delete_account"),
    path("activity/", views.my_activity, name="my_activity"),
]
