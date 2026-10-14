import json
import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from django.db import transaction, IntegrityError
from django.db.models import Count, Q
from django.utils import timezone
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.views.decorators.cache import cache_page

from .models import Project, ProjectImage, Like, Tag, CATEGORY_CHOICES
from .forms import ProjectForm, ProjectImageForm, SearchForm
from .image_utils import get_image_dimensions

logger = logging.getLogger(__name__)

PROJECTS_PER_PAGE = 12


def _get_today_likes_subquery():
    today = timezone.now().date()
    return Count('likes', filter=Q(likes__created_at__date=today))


def _get_week_likes_subquery():
    now = timezone.now()
    week_start = now - timezone.timedelta(days=now.weekday())
    week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
    return Count('likes', filter=Q(likes__created_at__gte=week_start))


def _get_all_time_likes_subquery():
    return Count('likes')


def home(request):
    """Homepage with leaderboard tabs: today, week, all_time, newest."""
    tab = request.GET.get('tab', 'today')
    valid_tabs = {'today', 'week', 'all_time', 'newest'}
    if tab not in valid_tabs:
        tab = 'today'

    base_qs = Project.objects.select_related('author', 'author__profile').prefetch_related('tags')

    if tab == 'today':
        today = timezone.now().date()
        projects = base_qs.annotate(
            tab_likes=Count('likes', filter=Q(likes__created_at__date=today)),
            total_count=Count('likes'),
        ).filter(tab_likes__gt=0).order_by('-tab_likes', '-total_count', '-created_at')
    elif tab == 'week':
        now = timezone.now()
        week_start = now - timezone.timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        projects = base_qs.annotate(
            tab_likes=Count('likes', filter=Q(likes__created_at__gte=week_start)),
            total_count=Count('likes'),
        ).filter(tab_likes__gt=0).order_by('-tab_likes', '-total_count', '-created_at')
    elif tab == 'all_time':
        projects = base_qs.annotate(
            tab_likes=Count('likes'),
            total_count=Count('likes'),
        ).filter(tab_likes__gt=0).order_by('-tab_likes', '-created_at')
    else:  # newest
        projects = base_qs.annotate(
            tab_likes=Count('likes'),
            total_count=Count('likes'),
        ).order_by('-created_at')

    paginator = Paginator(projects, PROJECTS_PER_PAGE)
    page = request.GET.get('page', 1)
    try:
        projects_page = paginator.page(page)
    except (PageNotAnInteger, EmptyPage):
        projects_page = paginator.page(1)

    # Liked projects for current user
    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(
            Like.objects.filter(user=request.user)
            .values_list('project_id', flat=True)
        )

    context = {
        'projects': projects_page,
        'tab': tab,
        'liked_ids': liked_ids,
        'categories': CATEGORY_CHOICES,
        'total_projects': Project.objects.count(),
        'total_users': User.objects.count(),
    }
    return render(request, 'projects/home.html', context)


def project_detail(request, slug):
    """Detailed project view with all images, likes, links."""
    project = get_object_or_404(
        Project.objects.select_related('author', 'author__profile')
        .prefetch_related('tags', 'images'),
        slug=slug,
    )
    is_liked = project.is_liked_by(request.user)
    like_count = project.likes.count()

    context = {
        'project': project,
        'is_liked': is_liked,
        'like_count': like_count,
        'is_owner': request.user == project.author,
        'images': project.images.all(),
    }
    return render(request, 'projects/detail.html', context)


@login_required
def project_create(request):
    """Create a new project with optional images."""
    if request.method == 'POST':
        form = ProjectForm(request.POST, request.FILES)
        image_form = ProjectImageForm(request.POST, request.FILES)

        if form.is_valid() and image_form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.author = request.user
                project.save()
                form._save_tags(project)

                # Handle thumbnail
                if project.thumbnail:
                    try:
                        w, h = get_image_dimensions(project.thumbnail.file)
                        # Just save dimensions as metadata (thumbnail already saved via model)
                    except Exception:
                        pass

                # Handle additional images
                images = image_form.cleaned_data.get('images', [])
                for idx, img_file in enumerate(images):
                    w, h = get_image_dimensions(img_file)
                    ProjectImage.objects.create(
                        project=project,
                        image=img_file,
                        file_size=img_file.size,
                        width=w,
                        height=h,
                        order=idx,
                    )

            messages.success(request, f'Project "{project.title}" has been published!')
            logger.info(f'Project created: {project.slug} by {request.user.username}')
            return redirect('projects:detail', slug=project.slug)
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = ProjectForm()
        image_form = ProjectImageForm()

    return render(request, 'projects/create.html', {
        'form': form,
        'image_form': image_form,
        'title': 'Upload Project',
    })


@login_required
def project_edit(request, slug):
    """Edit an existing project. Only the owner can edit."""
    project = get_object_or_404(Project, slug=slug)
    if request.user != project.author:
        messages.error(request, 'You are not authorized to edit this project.')
        return redirect('projects:detail', slug=slug)

    if request.method == 'POST':
        form = ProjectForm(request.POST, request.FILES, instance=project)
        image_form = ProjectImageForm(request.POST, request.FILES, project=project)

        if form.is_valid() and image_form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.save()
                form._save_tags(project)

                images = image_form.cleaned_data.get('images', [])
                for idx, img_file in enumerate(images):
                    w, h = get_image_dimensions(img_file)
                    existing_count = project.images.count()
                    ProjectImage.objects.create(
                        project=project,
                        image=img_file,
                        file_size=img_file.size,
                        width=w,
                        height=h,
                        order=existing_count + idx,
                    )

            messages.success(request, f'Project "{project.title}" has been updated!')
            return redirect('projects:detail', slug=project.slug)
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = ProjectForm(instance=project)
        image_form = ProjectImageForm(project=project)

    return render(request, 'projects/create.html', {
        'form': form,
        'image_form': image_form,
        'project': project,
        'title': f'Edit: {project.title}',
        'existing_images': project.images.all(),
    })


@login_required
@require_POST
def project_delete(request, slug):
    """Delete a project. Only the owner can delete."""
    project = get_object_or_404(Project, slug=slug)
    if request.user != project.author:
        messages.error(request, 'You are not authorized to delete this project.')
        return redirect('projects:detail', slug=slug)

    title = project.title
    # Delete images first (triggers file cleanup via model delete)
    for img in project.images.all():
        img.delete()
    project.delete()

    messages.success(request, f'Project "{title}" has been deleted.')
    logger.info(f'Project deleted: {slug} by {request.user.username}')
    return redirect('accounts:profile', username=request.user.username)


@login_required
@require_POST
def delete_project_image(request, image_id):
    """Delete a single image from a project."""
    image = get_object_or_404(ProjectImage, pk=image_id)
    if request.user != image.project.author:
        return JsonResponse({'error': 'Unauthorized'}, status=403)

    project_slug = image.project.slug
    image.delete()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    messages.success(request, 'Image deleted.')
    return redirect('projects:edit', slug=project_slug)


@login_required
@require_POST
@csrf_protect
def toggle_like(request, slug):
    """Toggle like/unlike for a project. Returns JSON."""
    project = get_object_or_404(Project, slug=slug)

    # Prevent self-liking
    if request.user == project.author:
        return JsonResponse({
            'error': 'You cannot like your own project.',
            'liked': False,
            'like_count': project.likes.count(),
        }, status=400)

    liked = False
    try:
        with transaction.atomic():
            like, created = Like.objects.get_or_create(
                user=request.user,
                project=project,
            )
            if created:
                liked = True
            else:
                like.delete()
                liked = False
    except IntegrityError:
        # Race condition: another request created the like
        liked = Like.objects.filter(user=request.user, project=project).exists()

    like_count = project.likes.count()

    return JsonResponse({
        'liked': liked,
        'like_count': like_count,
    })


def search(request):
    """Search and filter projects."""
    form = SearchForm(request.GET)
    projects = Project.objects.select_related('author', 'author__profile').prefetch_related('tags')

    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '')
    sort = request.GET.get('sort', 'newest')
    tag_filter = request.GET.get('tag', '')

    if q:
        projects = projects.filter(
            Q(title__icontains=q) | Q(description__icontains=q)
        )

    if category:
        projects = projects.filter(category=category)

    if tag_filter:
        projects = projects.filter(tags__slug=tag_filter)

    if sort == 'most_liked':
        projects = projects.annotate(like_count=Count('likes')).order_by('-like_count', '-created_at')
    elif sort == 'trending':
        now = timezone.now()
        week_start = now - timezone.timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        projects = projects.annotate(
            like_count=Count('likes', filter=Q(likes__created_at__gte=week_start))
        ).order_by('-like_count', '-created_at')
    else:  # newest
        projects = projects.annotate(like_count=Count('likes')).order_by('-created_at')

    paginator = Paginator(projects, PROJECTS_PER_PAGE)
    page = request.GET.get('page', 1)
    try:
        projects_page = paginator.page(page)
    except (PageNotAnInteger, EmptyPage):
        projects_page = paginator.page(1)

    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(Like.objects.filter(user=request.user).values_list('project_id', flat=True))

    context = {
        'form': form,
        'projects': projects_page,
        'liked_ids': liked_ids,
        'query': q,
        'category': category,
        'sort': sort,
        'tag_filter': tag_filter,
        'categories': CATEGORY_CHOICES,
        'result_count': projects_page.paginator.count,
    }
    return render(request, 'projects/search.html', context)
