from core.fields import ImageField as CloudinaryField
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from offers.models import CategoryOffer


class Category(models.Model):
    category_name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    cat_image = CloudinaryField("image", blank=True, null=True)
    offer = models.ForeignKey(CategoryOffer, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        ordering = ["category_name"]

    def __str__(self) -> str:
        return self.category_name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.category_name)
        super().save(*args, **kwargs)
        # The category offer affects every variation in the category.
        from store.models import Variation

        for variation in Variation.objects.filter(product__category=self).select_related(
            "product__category__offer", "product__offer"
        ):
            variation.save(update_fields=["discounted_price"])

    def get_url(self):
        return reverse("products_by_category", args=[self.slug])

    @property
    def image_url(self):
        return self.cat_image.url if self.cat_image else ""
