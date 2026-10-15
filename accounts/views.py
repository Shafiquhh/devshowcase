import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.db import transaction
from .forms import RegisterForm, LoginForm, UserUpdateForm, ProfileUpdateForm
from .models import UserProfile

from django.http import JsonResponse
from .captcha import generate_captcha

logger = logging.getLogger(__name__)


def register(request):
    if request.user.is_authenticated:
        return redirect('projects:home')

    captcha = generate_captcha()

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                UserProfile.objects.get_or_create(user=user)
            login(request, user)
            messages.success(request, f'Welcome to DevShowcase, {user.username}! Your account has been created.')
            logger.info(f'New user registered: {user.username}')
            return redirect('projects:home')
        else:
            messages.error(request, 'Please correct the errors below.')
            # Provide fresh challenge on invalid submission
            form.fields['captcha_token'].initial = captcha['token']
    else:
        form = RegisterForm(initial={'captcha_token': captcha['token']})

    return render(request, 'accounts/register.html', {
        'form': form,
        'captcha_question': captcha['question'],
        'captcha_token': captcha['token'],
    })


def refresh_captcha_view(request):
    """AJAX endpoint to get a new security challenge without reloading."""
    captcha = generate_captcha()
    return JsonResponse(captcha)


def login_view(request):
    if request.user.is_authenticated:
        return redirect('projects:home')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            next_url = request.GET.get('next', 'projects:home')
            return redirect(next_url)
        else:
            messages.error(request, 'Invalid username or password.')
    else:
        form = LoginForm()

    return render(request, 'accounts/login.html', {'form': form})


@login_required
def logout_view(request):
    if request.method == 'POST':
        logout(request)
        messages.info(request, 'You have been logged out.')
        return redirect('projects:home')
    return redirect('projects:home')


from django.db.models import Count


def profile_view(request, username):
    profile_user = get_object_or_404(
        User.objects.select_related('profile'),
        username__iexact=username
    )
    profile, _ = UserProfile.objects.get_or_create(user=profile_user)
    projects = (
        profile_user.projects
        .prefetch_related('tags')
        .annotate(likes_count=Count('likes'))
        .order_by('-created_at')
    )
    context = {
        'profile_user': profile_user,
        'profile': profile,
        'projects': projects,
        'is_own_profile': request.user == profile_user,
    }
    return render(request, 'accounts/profile.html', context)


from django.views.decorators.cache import never_cache


@login_required
@never_cache
def edit_profile(request, username=None):
    # Always pull latest committed user data from database to prevent stale cache
    request.user.refresh_from_db()

    if username and username != request.user.username and not request.user.is_superuser:
        messages.warning(request, "You can only edit your own profile.")
        return redirect('accounts:edit_profile', username=request.user.username)

    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(request.POST, instance=profile)

        if user_form.is_valid() and profile_form.is_valid():
            try:
                with transaction.atomic():
                    saved_user = user_form.save()
                    profile_form.save()
                messages.success(request, 'Your profile has been updated!')
                return redirect('accounts:profile', username=saved_user.username)
            except Exception as e:
                logger.exception("Error saving profile: %s", e)
                messages.error(request, f'Could not save profile changes: {str(e)}')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=profile)

    context = {
        'user_form': user_form,
        'profile_form': profile_form,
    }
    return render(request, 'accounts/edit_profile.html', context)
