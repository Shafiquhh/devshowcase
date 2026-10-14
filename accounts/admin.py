from django.contrib import admin
from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'github_username', 'website', 'created_at')
    search_fields = ('user__username', 'user__email', 'github_username')
    list_filter = ('created_at',)
    raw_id_fields = ('user',)
