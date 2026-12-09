from django import template

register = template.Library()


@register.inclusion_tag("includes/star_rating.html")
def star_rating(value, show_count=None):
    """Render five stars (full / half / empty) for a 0-5 rating."""
    value = float(value or 0)
    stars = []
    for i in range(1, 6):
        if value >= i - 0.25:
            stars.append("full")
        elif value >= i - 0.75:
            stars.append("half")
        else:
            stars.append("empty")
    return {"stars": stars, "value": value, "count": show_count}
