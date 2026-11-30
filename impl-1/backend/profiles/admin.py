from django.contrib import admin

from profiles.models import Interest


@admin.register(Interest)
class InterestAdmin(admin.ModelAdmin):
    list_display = ("id", "category", "name")
    list_filter = ("category",)
