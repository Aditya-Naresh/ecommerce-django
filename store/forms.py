from django import forms

from .models import ReviewRating


class ReviewForm(forms.ModelForm):
    class Meta:
        model = ReviewRating
        fields = ["subject", "review", "rating"]

    def clean_rating(self):
        rating = self.cleaned_data["rating"]
        if not 0.5 <= rating <= 5 or (rating * 2) != int(rating * 2):
            raise forms.ValidationError("Rating must be between 0.5 and 5 in half steps.")
        return rating

    @classmethod
    def for_user(cls, data, product, user):
        """Bind to the user's existing review of ``product`` if there is one."""
        instance = ReviewRating.objects.filter(user=user, product=product).first()
        return cls(data, instance=instance or ReviewRating(user=user, product=product))
