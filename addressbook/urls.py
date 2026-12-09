from django.urls import path

from . import views

urlpatterns = [
    path("default/<int:address_id>/", views.make_default, name="make_default_address"),
    path("add/", views.address_form, name="add_address"),
    path("edit/<int:address_id>/", views.address_form, name="edit_address"),
    path("delete/<int:address_id>/", views.delete_address, name="delete_address"),
]
