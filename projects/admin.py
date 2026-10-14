from django.contrib import admin
from .models import Project, ProjectImage, Like, Tag


class ProjectImageInline(admin.TabularInline):
    model = ProjectImage
    extra = 0
    readonly_fields = ('file_size', 'width', 'height', 'uploaded_at')


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'total_likes', 'created_at')
    list_filter = ('category', 'created_at')
    search_fields = ('title', 'description', 'author__username')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('author',)
    inlines = [ProjectImageInline]

    def total_likes(self, obj):
        return obj.likes.count()
    total_likes.short_description = 'Likes'


@admin.register(ProjectImage)
class ProjectImageAdmin(admin.ModelAdmin):
    list_display = ('project', 'file_size', 'width', 'height', 'uploaded_at')
    list_filter = ('uploaded_at',)
    raw_id_fields = ('project',)


@admin.register(Like)
class LikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'project', 'created_at')
    list_filter = ('created_at',)
    raw_id_fields = ('user', 'project')


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)
