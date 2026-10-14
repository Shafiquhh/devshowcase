from django.db import models
from django.contrib.auth.models import User
from django.urls import reverse
import os


def profile_picture_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f'profiles/{instance.user.username}/avatar{ext}'


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    bio = models.TextField(blank=True, max_length=500)
    website = models.URLField(blank=True)
    github_username = models.CharField(max_length=100, blank=True)
    twitter_username = models.CharField(max_length=100, blank=True)
    avatar = models.ImageField(
        upload_to=profile_picture_upload_path,
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f'{self.user.username} Profile'

    def get_absolute_url(self):
        return reverse('accounts:profile', kwargs={'username': self.user.username})

    @property
    def avatar_url(self):
        if self.avatar:
            return self.avatar.url
        return None

    @property
    def total_projects(self):
        return self.user.projects.count()

    @property
    def total_likes_received(self):
        from projects.models import Like
        return Like.objects.filter(project__author=self.user).count()
