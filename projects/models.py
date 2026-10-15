import uuid
import os
import logging
from django.db import models
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

logger = logging.getLogger(__name__)


CATEGORY_CHOICES = [
    ('web', 'Web Development'),
    ('mobile', 'Mobile App'),
    ('ml', 'Machine Learning / AI'),
    ('data', 'Data Science'),
    ('game', 'Game Development'),
    ('devtools', 'Developer Tools'),
    ('api', 'API / Backend'),
    ('ui', 'UI / Design'),
    ('security', 'Cybersecurity'),
    ('blockchain', 'Blockchain / Web3'),
    ('iot', 'IoT / Hardware'),
    ('open_source', 'Open Source'),
    ('other', 'Other'),
]


def project_thumbnail_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    unique_name = f'{uuid.uuid4().hex}{ext}'
    return f'projects/{instance.author.username}/thumbnails/{unique_name}'


def project_image_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    unique_name = f'{uuid.uuid4().hex}{ext}'
    return f'projects/{instance.project.author.username}/{instance.project.slug}/{unique_name}'


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=50, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Project(models.Model):
    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='projects',
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=250, unique=True, blank=True)
    description = models.TextField()
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='other')
    tags = models.ManyToManyField(Tag, blank=True, related_name='projects')
    thumbnail = models.ImageField(
        upload_to=project_thumbnail_upload_path,
        blank=True,
        null=True,
    )
    github_url = models.URLField(blank=True)
    demo_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['-created_at']),
            models.Index(fields=['category']),
            models.Index(fields=['author']),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()
        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        from django.utils.text import slugify
        base_slug = slugify(self.title)[:200]
        slug = base_slug
        counter = 1
        while Project.objects.filter(slug=slug).exists():
            slug = f'{base_slug}-{counter}'
            counter += 1
        return slug

    def get_absolute_url(self):
        return reverse('projects:detail', kwargs={'slug': self.slug})

    @property
    def total_likes(self):
        return self.likes.count()

    @property
    def today_likes(self):
        today = timezone.now().date()
        return self.likes.filter(
            created_at__date=today
        ).count()

    @property
    def week_likes(self):
        now = timezone.now()
        # Start of current week (Monday)
        week_start = now - timezone.timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        return self.likes.filter(created_at__gte=week_start).count()

    def is_liked_by(self, user):
        if not user.is_authenticated:
            return False
        return self.likes.filter(user=user).exists()

    @property
    def category_icon(self):
        icons = {
            'web': 'bi-globe2',
            'mobile': 'bi-phone',
            'ml': 'bi-cpu',
            'data': 'bi-graph-up-arrow',
            'game': 'bi-controller',
            'devtools': 'bi-terminal',
            'api': 'bi-hdd-network',
            'ui': 'bi-palette',
            'security': 'bi-shield-lock',
            'blockchain': 'bi-currency-bitcoin',
            'iot': 'bi-broadcast-pin',
            'open_source': 'bi-git',
            'other': 'bi-code-square',
        }
        return icons.get(self.category, 'bi-code-square')

    @property
    def gradient_theme(self):
        themes = [
            'theme-indigo',
            'theme-cyan',
            'theme-emerald',
            'theme-purple',
            'theme-amber',
            'theme-rose',
        ]
        val = sum(ord(c) for c in (self.title or '')) + len(self.category or '')
        return themes[val % len(themes)]

    def delete(self, *args, **kwargs):
        # Clean up thumbnail if any existed
        if self.thumbnail:
            try:
                storage = self.thumbnail.storage
                if storage.exists(self.thumbnail.name):
                    storage.delete(self.thumbnail.name)
            except Exception as e:
                logger.warning(f'Failed to delete thumbnail for project {self.pk}: {e}')
        super().delete(*args, **kwargs)


class ProjectImage(models.Model):
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to=project_image_upload_path)
    file_size = models.PositiveIntegerField(default=0)  # bytes
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    order = models.PositiveSmallIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'uploaded_at']

    def __str__(self):
        return f'Image {self.pk} for {self.project.title}'

    def delete(self, *args, **kwargs):
        try:
            storage = self.image.storage
            if storage.exists(self.image.name):
                storage.delete(self.image.name)
        except Exception as e:
            logger.warning(f'Failed to delete project image {self.pk}: {e}')
        super().delete(*args, **kwargs)


class Like(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='likes',
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='likes',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'project')
        indexes = [
            models.Index(fields=['project', 'created_at']),
            models.Index(fields=['user', 'project']),
        ]

    def __str__(self):
        return f'{self.user.username} likes {self.project.title}'


class Notification(models.Model):
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sent_notifications',
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='notifications',
        null=True,
        blank=True,
    )
    notification_type = models.CharField(max_length=30, default='boost')
    title = models.CharField(max_length=150, default='Project Boosted')
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'Notification for {self.recipient.username}: {self.message}'

