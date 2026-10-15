from django import forms
from django.conf import settings
from .models import Project, ProjectImage, Tag, CATEGORY_CHOICES
from .image_utils import validate_image_file, get_image_dimensions


class ProjectForm(forms.ModelForm):
    tags_input = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. python, django, react (comma separated)',
            'id': 'tags-input',
        }),
        help_text='Enter comma-separated technology tags.',
        label='Technology Tags',
    )

    class Meta:
        model = Project
        fields = ('title', 'description', 'category', 'thumbnail', 'github_url', 'demo_url')
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Give your project a compelling title',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'Describe what your project does, what problem it solves, and what technologies you used...',
            }),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'thumbnail': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*',
                'id': 'thumbnail-upload',
            }),
            'github_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://github.com/username/repo',
            }),
            'demo_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://your-demo-url.com',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Pre-populate tags if editing
        if self.instance and self.instance.pk:
            existing_tags = self.instance.tags.values_list('name', flat=True)
            self.fields['tags_input'].initial = ', '.join(existing_tags)

    def clean_thumbnail(self):
        thumbnail = self.cleaned_data.get('thumbnail')
        from django.core.files.uploadedfile import UploadedFile
        if thumbnail and isinstance(thumbnail, UploadedFile):
            validate_image_file(thumbnail)
        return thumbnail

    def clean_tags_input(self):
        raw = self.cleaned_data.get('tags_input', '')
        tags = []
        for tag_name in raw.split(','):
            tag_name = tag_name.strip().lower()[:50]
            if tag_name:
                tags.append(tag_name)
        return list(dict.fromkeys(tags))  # deduplicate while preserving order

    def save(self, commit=True):
        project = super().save(commit=commit)
        if commit:
            self._save_tags(project)
        return project

    def _save_tags(self, project):
        from django.utils.text import slugify
        tag_names = self.cleaned_data.get('tags_input', [])
        tags = []
        for name in tag_names:
            tag, _ = Tag.objects.get_or_create(
                slug=slugify(name),
                defaults={'name': name},
            )
            tags.append(tag)
        project.tags.set(tags)


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={
            'class': 'form-control',
            'accept': 'image/*',
            'multiple': True,
            'id': 'project-images-upload',
        }))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            result = [single_file_clean(d, initial) for d in data]
        else:
            result = [single_file_clean(data, initial)]
        return result


class ProjectImageForm(forms.Form):
    images = MultipleFileField(
        required=False,
        label='Project Screenshots',
        help_text=f'Upload up to {getattr(settings, "MAX_IMAGES_PER_PROJECT", 5)} images (JPEG, PNG, WebP). Max 5 MB each.',
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        self.max_images = getattr(settings, 'MAX_IMAGES_PER_PROJECT', 5)

    def clean_images(self):
        images = self.cleaned_data.get('images', [])
        if not images or images == [False]:
            return []

        # Filter out empty/False values
        images = [img for img in images if img and img is not False]

        # Check count against existing images
        existing_count = 0
        if self.project and self.project.pk:
            existing_count = self.project.images.count()

        if existing_count + len(images) > self.max_images:
            remaining = self.max_images - existing_count
            raise forms.ValidationError(
                f'You can only add {remaining} more image(s). '
                f'This project already has {existing_count} image(s), '
                f'and the maximum is {self.max_images}.'
            )

        validated = []
        for img in images:
            validate_image_file(img)
            validated.append(img)

        return validated


class SearchForm(forms.Form):
    q = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Search projects...',
            'id': 'search-input',
        }),
        label='',
    )
    category = forms.ChoiceField(
        required=False,
        choices=[('', 'All Categories')] + list(CATEGORY_CHOICES),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Category',
    )
    sort = forms.ChoiceField(
        required=False,
        choices=[
            ('newest', 'Newest'),
            ('most_liked', 'Most Liked'),
            ('trending', 'Trending'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Sort By',
    )
