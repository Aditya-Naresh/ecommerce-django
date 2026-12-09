from django.urls import path

from . import views

urlpatterns = [
    path("", views.my_wishlist, name="my_wishlist"),
    path("toggle/<int:product_id>/", views.toggle_wishlist, name="add_to_wishlist"),
]
