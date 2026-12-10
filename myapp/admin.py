from django.contrib import admin

from .models import DailyCount, Favorite, Feedback, ServiceAlert

admin.site.register(ServiceAlert)
admin.site.register(Favorite)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "page", "lang", "message")
    list_filter = ("kind", "lang")
    search_fields = ("message",)
    readonly_fields = ("kind", "message", "page", "lang", "journey", "created_at")


@admin.register(DailyCount)
class DailyCountAdmin(admin.ModelAdmin):
    list_display = ("day", "name", "count")
    list_filter = ("name",)
