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

from .models import Project, ProjectImage, Like, Tag, Notification, CATEGORY_CHOICES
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
        ).order_by('-tab_likes', '-total_count', '-created_at')
    elif tab == 'week':
        now = timezone.now()
        week_start = now - timezone.timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        projects = base_qs.annotate(
            tab_likes=Count('likes', filter=Q(likes__created_at__gte=week_start)),
            total_count=Count('likes'),
        ).order_by('-tab_likes', '-total_count', '-created_at')
    elif tab == 'all_time':
        projects = base_qs.annotate(
            tab_likes=Count('likes'),
            total_count=Count('likes'),
        ).order_by('-total_count', '-created_at')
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

    # #1 Champion Project on current leaderboard
    champion_project = projects.first() if projects.exists() else None

    # User's top project standing in the competition
    user_top_project = None
    user_top_project_rank = None
    boosts_to_podium = None

    if request.user.is_authenticated:
        user_top_project = projects.filter(author=request.user).first()
        if user_top_project:
            user_vote_val = getattr(user_top_project, 'tab_likes', 0)
            ahead_count = projects.filter(
                Q(tab_likes__gt=user_vote_val) |
                Q(tab_likes=user_vote_val, total_count__gt=user_top_project.total_count) |
                Q(tab_likes=user_vote_val, total_count=user_top_project.total_count, created_at__lt=user_top_project.created_at)
            ).count()
            user_top_project_rank = ahead_count + 1

            if user_top_project_rank > 1:
                target_idx = 0 if user_top_project_rank == 2 else min(user_top_project_rank - 2, 2)
                try:
                    target_project = projects[target_idx]
                    target_votes = getattr(target_project, 'tab_likes', 0)
                    boosts_to_podium = max(1, target_votes - user_vote_val + 1)
                except Exception:
                    boosts_to_podium = 1

    context = {
        'projects': projects_page,
        'tab': tab,
        'liked_ids': liked_ids,
        'categories': CATEGORY_CHOICES,
        'total_projects': Project.objects.count(),
        'total_users': User.objects.count(),
        'champion_project': champion_project,
        'user_top_project': user_top_project,
        'user_top_project_rank': user_top_project_rank,
        'boosts_to_podium': boosts_to_podium,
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
    """Upload / enter a new project with automatic visual icon styling (no file storage)."""
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.author = request.user
                project.save()
                form._save_tags(project)

            messages.success(request, f'Project "{project.title}" has been published!')
            logger.info(f'Project created: {project.slug} by {request.user.username}')
            return redirect('projects:detail', slug=project.slug)
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = ProjectForm()

    return render(request, 'projects/create.html', {
        'form': form,
        'title': 'Enter New Project',
    })


@login_required
def project_edit(request, slug):
    """Edit an existing project. Only the owner can edit."""
    project = get_object_or_404(Project, slug=slug)
    if request.user != project.author:
        messages.error(request, 'You are not authorized to edit this project.')
        return redirect('projects:detail', slug=slug)

    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.save()
                form._save_tags(project)

            messages.success(request, f'Project "{project.title}" has been updated!')
            return redirect('projects:detail', slug=project.slug)
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = ProjectForm(instance=project)

    return render(request, 'projects/create.html', {
        'form': form,
        'project': project,
        'title': f'Edit: {project.title}',
    })


@login_required
@require_POST
def project_delete(request, slug):
    """Delete a project safely. Only the owner can delete."""
    project = Project.objects.filter(slug=slug).first()
    if not project:
        # Prevent 404 if user double-clicked delete button or retry occurred
        messages.info(request, 'This project was already deleted.')
        return redirect('projects:home')

    if request.user != project.author:
        messages.error(request, 'You are not authorized to delete this project.')
        return redirect('projects:home')

    title = project.title
    project.delete()

    messages.success(request, f'Project "{title}" has been permanently deleted.')
    logger.info(f'Project deleted: {slug} by {request.user.username}')
    return redirect('projects:home')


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
                if request.user != project.author:
                    Notification.objects.create(
                        recipient=project.author,
                        sender=request.user,
                        project=project,
                        notification_type='boost',
                        title='Project Boosted! 🚀',
                        message=f'@{request.user.username} boosted your project "{project.title}"!',
                    )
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


@login_required
@require_POST
def mark_all_notifications_read(request):
    """Mark all unread notifications for current user as read."""
    request.user.notifications.filter(is_read=False).update(is_read=True)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    return redirect(request.META.get('HTTP_REFERER', 'projects:home'))


@login_required
def mark_notification_read(request, pk):
    """Mark a notification as read and redirect to the project."""
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    if notif.project:
        return redirect('projects:detail', slug=notif.project.slug)
    return redirect('projects:home')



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
