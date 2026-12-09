from django.contrib import admin

from .models import Brand, Color, Images, Product, ReviewRating, Size, Variation


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ("brand_name",)}
    list_display = ("brand_name", "slug")


class ProductImageInline(admin.TabularInline):
    model = Images
    readonly_fields = ("id", "image_tag")
    extra = 1


class ProductVariantsInline(admin.TabularInline):
    model = Variation
    readonly_fields = ("image_tag", "discounted_price")
    exclude = ("slug",)
    extra = 1
    show_change_link = True


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("product_name", "category", "brand", "modified_date", "is_available", "is_featured")
    list_filter = ["category", "brand", "is_available", "is_featured"]
    search_fields = ["product_name"]
    readonly_fields = ("image_tag",)
    inlines = [ProductImageInline, ProductVariantsInline]
    prepopulated_fields = {"slug": ("product_name",)}


@admin.register(Images)
class ImagesAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "product", "image_tag"]


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "color_tag"]


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ["name", "id"]


@admin.register(Variation)
class VariationAdmin(admin.ModelAdmin):
    list_display = ["product", "color", "size", "price", "discounted_price", "quantity", "is_active"]
    list_filter = ["is_active", "color", "size"]
    readonly_fields = ("discounted_price", "image_tag")


admin.site.register(ReviewRating)
