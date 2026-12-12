from decimal import Decimal

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name, size=20):
    return format_html(
        '<svg class="icon" width="{}" height="{}" aria-hidden="true" focusable="false">'
        '<use href="{}#{}"></use></svg>',
        size,
        size,
        static("img/icons.svg"),
        name,
    )


@register.filter
def initials(value):
    return "".join(word[0] for word in str(value).split()[:2]).upper()


@register.filter
def score(value):
    if value in (None, ""):
        return "—"
    return format(Decimal(value), ".2f").rstrip("0").rstrip(".").replace(".", ",")


@register.filter
def get_item(mapping, key):
    return mapping.get(key)


@register.simple_tag(takes_context=True)
def query(context, **kwargs):
    args = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            args.pop(key, None)
        else:
            args[key] = value
    return "?" + args.urlencode()
