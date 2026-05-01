from django.contrib import admin
from .models import GroupJoinRequest


@admin.register(GroupJoinRequest)
class GroupJoinRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "group", "user", "status", "reviewed_by", "created_at", "reviewed_at")
    list_filter = ("status",)
    search_fields = ("group__name", "user__phone_number")
