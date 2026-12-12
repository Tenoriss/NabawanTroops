"""Reusable filter and pagination helpers. Each list supplies its own allowed lookups."""

from dataclasses import dataclass

from django.core.paginator import Paginator
from django.db.models import Q


@dataclass
class Filter:
    key: str
    label: str
    choices: list
    selected: str


class Listing:
    def __init__(self, request, items, search=(), prompt="Cari data…"):
        self.params = request.GET
        self.items = items
        self.controls = []
        self.prompt = prompt if search else None
        self.term = self.params.get("q", "").strip()[:100] if search else ""
        if self.term:
            query = Q()
            for name in search:
                query |= Q(**{f"{name}__icontains": self.term})
            self.items = self.items.filter(query)

    def select(self, key, label, choices, field=None, default=""):
        options = [(str(value), title) for value, title in choices]
        selected = self.params.get(key, str(default))
        if selected not in dict(options):
            selected = str(default)
        if selected and field:
            self.items = self.items.filter(**{field: selected})
        self.controls.append(Filter(key, label, options, selected))
        return selected

    def page(self, size=10):
        if not self.items.ordered:
            self.items = self.items.order_by(*(self.items.model._meta.ordering or ["pk"]))
        paginator = Paginator(self.items, size)
        page = paginator.get_page(self.params.get("page", 1))
        page.ranges = paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
        return page


def selected_year(request, period):
    from .models import AcademicYear

    key = request.GET.get("tahun", "")
    if key.isdecimal() and len(key) < 19:
        value = AcademicYear.objects.filter(pk=key).first()
        if value:
            return value
    return period.year if period else AcademicYear.objects.first()
