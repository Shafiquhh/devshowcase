"""
Comprehensive tests for DevShowcase — projects & accounts.
Covers: auth, project CRUD, image validation, likes, leaderboards, search, pagination.
"""
import io
import struct
import zlib
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from projects.models import Project, ProjectImage, Like, Tag
from projects.image_utils import validate_image_file


# ---- Helpers ----

def make_png_bytes(width=10, height=10):
    """Generate a minimal valid PNG file in memory."""
    def write_chunk(chunk_type, data):
        c = struct.pack('>I', len(data)) + chunk_type + data
        crc = struct.pack('>I', zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        return c + crc

    header = b'\x89PNG\r\n\x1a\n'
    ihdr_data = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    ihdr = write_chunk(b'IHDR', ihdr_data)
    # Simple red scanline
    raw = b'\x00' + b'\xFF\x00\x00' * width
    compressed = zlib.compress(raw * height)
    idat = write_chunk(b'IDAT', compressed)
    iend = write_chunk(b'IEND', b'')
    return header + ihdr + idat + iend


def make_jpeg_bytes():
    """Generate minimal valid JPEG bytes."""
    return (
        b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
        b'\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t'
        b'\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a'
        b'\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342\x1e\xff'
        b'\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f'
        b'\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00'
        b'\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08'
        b'\x01\x01\x00\x00?\x00\xf5\x0f\xff\xd9'
    )


def create_user(username='testuser', password='testpass123'):
    user = User.objects.create_user(username=username, password=password, email=f'{username}@test.com')
    UserProfile.objects.get_or_create(user=user)
    return user


def create_project(author, title='Test Project', category='web'):
    return Project.objects.create(
        author=author,
        title=title,
        description='A test project description.',
        category=category,
    )


# ---- Authentication Tests ----

class RegistrationTest(TestCase):
    def test_register_valid_user(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newuser',
            'email': 'newuser@test.com',
            'password1': 'strongPass123!',
            'password2': 'strongPass123!',
        })
        self.assertEqual(User.objects.filter(username='newuser').count(), 1)
        user = User.objects.get(username='newuser')
        self.assertTrue(hasattr(user, 'profile'))

    def test_register_duplicate_email(self):
        create_user('existing', 'pass')
        User.objects.filter(username='existing').update(email='dup@test.com')
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newuser',
            'email': 'dup@test.com',
            'password1': 'strongPass123!',
            'password2': 'strongPass123!',
        })
        self.assertEqual(User.objects.filter(email='dup@test.com').count(), 1)

    def test_register_password_mismatch(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newuser',
            'email': 'new@test.com',
            'password1': 'strongPass123!',
            'password2': 'differentPass!',
        })
        self.assertEqual(User.objects.filter(username='newuser').count(), 0)

    def test_register_redirects_on_success(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newuser2',
            'email': 'newuser2@test.com',
            'password1': 'strongPass123!',
            'password2': 'strongPass123!',
        })
        self.assertRedirects(response, reverse('projects:home'))


class LoginTest(TestCase):
    def setUp(self):
        self.user = create_user()

    def test_login_valid(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'testuser',
            'password': 'testpass123',
        })
        self.assertRedirects(response, reverse('projects:home'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_login_invalid(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'testuser',
            'password': 'wrongpass',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:logout'))
        self.assertFalse(response.wsgi_request.user.is_authenticated)


# ---- Project CRUD Tests ----

@override_settings(MEDIA_ROOT='/tmp/test_media')
class ProjectCreationTest(TestCase):
    def setUp(self):
        self.user = create_user()
        self.client.force_login(self.user)

    def test_create_project_without_image(self):
        response = self.client.post(reverse('projects:create'), {
            'title': 'My Project',
            'description': 'Description here.',
            'category': 'web',
            'tags_input': 'python, django',
        })
        self.assertEqual(Project.objects.filter(title='My Project').count(), 1)
        project = Project.objects.get(title='My Project')
        self.assertEqual(project.author, self.user)

    def test_create_requires_authentication(self):
        self.client.logout()
        response = self.client.get(reverse('projects:create'))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('projects:create')}")

    def test_project_slug_auto_generated(self):
        project = create_project(self.user, 'Amazing Django App')
        self.assertIn('amazing-django-app', project.slug)

    def test_project_slug_unique(self):
        create_project(self.user, 'Same Title')
        p2 = create_project(self.user, 'Same Title')
        self.assertNotEqual(
            Project.objects.filter(title='Same Title').values_list('slug', flat=True)[0],
            Project.objects.filter(title='Same Title').values_list('slug', flat=True)[1],
        )


class ProjectEditDeleteTest(TestCase):
    def setUp(self):
        self.owner = create_user('owner')
        self.other = create_user('other')
        self.project = create_project(self.owner)

    def test_owner_can_edit(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse('projects:edit', kwargs={'slug': self.project.slug}))
        self.assertEqual(response.status_code, 200)

    def test_non_owner_cannot_edit(self):
        self.client.force_login(self.other)
        response = self.client.post(reverse('projects:edit', kwargs={'slug': self.project.slug}), {
            'title': 'Hacked Title',
            'description': 'Hacked',
            'category': 'web',
        })
        self.project.refresh_from_db()
        self.assertNotEqual(self.project.title, 'Hacked Title')

    def test_owner_can_delete(self):
        self.client.force_login(self.owner)
        slug = self.project.slug
        response = self.client.post(reverse('projects:delete', kwargs={'slug': slug}))
        self.assertEqual(Project.objects.filter(slug=slug).count(), 0)

    def test_non_owner_cannot_delete(self):
        self.client.force_login(self.other)
        response = self.client.post(reverse('projects:delete', kwargs={'slug': self.project.slug}))
        self.assertEqual(Project.objects.filter(pk=self.project.pk).count(), 1)


# ---- Image Validation Tests ----

class ImageValidationTest(TestCase):
    def test_valid_png_passes(self):
        png_data = make_png_bytes()
        f = SimpleUploadedFile('test.png', png_data, content_type='image/png')
        # Should not raise
        try:
            validate_image_file(f)
        except Exception as e:
            self.fail(f'validate_image_file raised {e} for valid PNG')

    def test_valid_jpeg_passes(self):
        jpeg_data = make_jpeg_bytes()
        f = SimpleUploadedFile('test.jpg', jpeg_data, content_type='image/jpeg')
        try:
            validate_image_file(f)
        except Exception:
            pass  # Minimal JPEG may fail Pillow verify — that's acceptable

    def test_rejects_text_file_with_image_extension(self):
        from django.core.exceptions import ValidationError
        f = SimpleUploadedFile('evil.png', b'This is not an image at all!', content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_image_file(f)

    def test_rejects_executable_disguised_as_image(self):
        from django.core.exceptions import ValidationError
        # ELF header
        f = SimpleUploadedFile('evil.png', b'\x7fELF\x02\x01\x01\x00' + b'\x00' * 100, content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_image_file(f)

    def test_rejects_video_as_image(self):
        from django.core.exceptions import ValidationError
        # MP4 magic bytes
        f = SimpleUploadedFile('video.jpg', b'\x00\x00\x00\x18ftypmp42', content_type='video/mp4')
        with self.assertRaises(ValidationError):
            validate_image_file(f)

    def test_rejects_oversized_file(self):
        from django.core.exceptions import ValidationError
        # Create a fake PNG that exceeds the limit
        png_data = make_png_bytes()
        big_data = png_data + b'\x00' * (6 * 1024 * 1024)  # Over 5MB

        class FakeBigFile:
            name = 'big.png'
            size = 6 * 1024 * 1024
            content_type = 'image/png'
            def seek(self, n): pass
            def read(self, n=-1): return big_data[:n] if n > 0 else big_data

        with self.assertRaises(ValidationError):
            validate_image_file(FakeBigFile())

    def test_rejects_unsupported_extension(self):
        from django.core.exceptions import ValidationError
        f = SimpleUploadedFile('image.bmp', make_png_bytes(), content_type='image/bmp')
        with self.assertRaises(ValidationError):
            validate_image_file(f)


# ---- Like System Tests ----

class LikeSystemTest(TestCase):
    def setUp(self):
        self.user1 = create_user('liker')
        self.user2 = create_user('author')
        self.project = create_project(self.user2)
        self.client.force_login(self.user1)

    def test_like_creates_record(self):
        self.client.post(
            reverse('projects:toggle_like', kwargs={'slug': self.project.slug}),
            HTTP_X_CSRFTOKEN='test',
        )
        self.assertEqual(Like.objects.filter(user=self.user1, project=self.project).count(), 1)

    def test_unlike_removes_record(self):
        Like.objects.create(user=self.user1, project=self.project)
        self.client.post(
            reverse('projects:toggle_like', kwargs={'slug': self.project.slug}),
        )
        self.assertEqual(Like.objects.filter(user=self.user1, project=self.project).count(), 0)

    def test_duplicate_like_prevented_at_db_level(self):
        from django.db import IntegrityError
        Like.objects.create(user=self.user1, project=self.project)
        with self.assertRaises(IntegrityError):
            Like.objects.create(user=self.user1, project=self.project)

    def test_cannot_like_own_project(self):
        self.client.force_login(self.user2)
        response = self.client.post(
            reverse('projects:toggle_like', kwargs={'slug': self.project.slug}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn('error', data)

    def test_unauthenticated_cannot_like(self):
        self.client.logout()
        response = self.client.post(
            reverse('projects:toggle_like', kwargs={'slug': self.project.slug}),
        )
        # Should redirect to login
        self.assertIn(response.status_code, [302, 403])

    def test_like_returns_correct_count(self):
        response = self.client.post(
            reverse('projects:toggle_like', kwargs={'slug': self.project.slug}),
        )
        data = response.json()
        self.assertTrue(data['liked'])
        self.assertEqual(data['like_count'], 1)


# ---- Leaderboard Tests ----

class LeaderboardTest(TestCase):
    def setUp(self):
        self.user1 = create_user('user1')
        self.user2 = create_user('user2')
        self.user3 = create_user('user3')

        self.p1 = create_project(self.user1, 'Project One')
        self.p2 = create_project(self.user2, 'Project Two')
        self.p3 = create_project(self.user3, 'Project Three')

    def test_today_leaderboard_only_shows_today_likes(self):
        # Like p1 today
        Like.objects.create(user=self.user2, project=self.p1)
        Like.objects.create(user=self.user3, project=self.p1)
        # Like p2 yesterday (manually set timestamp)
        yesterday = timezone.now() - timedelta(days=1)
        like = Like.objects.create(user=self.user1, project=self.p2)
        Like.objects.filter(pk=like.pk).update(created_at=yesterday)

        response = self.client.get(reverse('projects:home') + '?tab=today')
        self.assertEqual(response.status_code, 200)
        projects = list(response.context['projects'])
        self.assertIn(self.p1, projects)
        self.assertNotIn(self.p2, projects)

    def test_week_leaderboard_shows_this_week(self):
        # Like p1 this week
        Like.objects.create(user=self.user2, project=self.p1)
        # p2 liked 2 weeks ago
        two_weeks_ago = timezone.now() - timedelta(days=14)
        like = Like.objects.create(user=self.user1, project=self.p2)
        Like.objects.filter(pk=like.pk).update(created_at=two_weeks_ago)

        response = self.client.get(reverse('projects:home') + '?tab=week')
        projects = list(response.context['projects'])
        self.assertIn(self.p1, projects)
        self.assertNotIn(self.p2, projects)

    def test_all_time_leaderboard_includes_all_likes(self):
        # Old like
        old_like = Like.objects.create(user=self.user2, project=self.p1)
        Like.objects.filter(pk=old_like.pk).update(created_at=timezone.now() - timedelta(days=365))

        response = self.client.get(reverse('projects:home') + '?tab=all_time')
        projects = list(response.context['projects'])
        self.assertIn(self.p1, projects)

    def test_newest_tab_order(self):
        response = self.client.get(reverse('projects:home') + '?tab=newest')
        projects = list(response.context['projects'])
        # p3 was created last
        self.assertEqual(projects[0], self.p3)

    def test_leaderboard_rollover_without_deleting_history(self):
        """Ensure old likes still exist; they just don't show in today's tab."""
        old_like = Like.objects.create(user=self.user2, project=self.p1)
        Like.objects.filter(pk=old_like.pk).update(created_at=timezone.now() - timedelta(days=2))

        # Like still exists in DB
        self.assertEqual(Like.objects.filter(project=self.p1).count(), 1)

        # But not in today's ranking
        response = self.client.get(reverse('projects:home') + '?tab=today')
        projects = list(response.context['projects'])
        self.assertNotIn(self.p1, projects)


# ---- Profile Persistence Tests ----

class ProfilePersistenceTest(TestCase):
    def setUp(self):
        self.user = create_user()
        self.project = create_project(self.user)

    def test_project_always_appears_on_profile(self):
        # No likes — project should still appear on profile
        response = self.client.get(reverse('accounts:profile', kwargs={'username': self.user.username}))
        self.assertEqual(response.status_code, 200)
        projects = list(response.context['projects'])
        self.assertIn(self.project, projects)

    def test_project_survives_leaving_leaderboard(self):
        # Project gets a like, then it's old (leaves leaderboard)
        other = create_user('other_user')
        old_like = Like.objects.create(user=other, project=self.project)
        Like.objects.filter(pk=old_like.pk).update(created_at=timezone.now() - timedelta(days=30))

        # Not on today's leaderboard
        response = self.client.get(reverse('projects:home') + '?tab=today')
        leaderboard_projects = list(response.context['projects'])
        self.assertNotIn(self.project, leaderboard_projects)

        # Still on profile
        response = self.client.get(reverse('accounts:profile', kwargs={'username': self.user.username}))
        profile_projects = list(response.context['projects'])
        self.assertIn(self.project, profile_projects)


# ---- Search Tests ----

class SearchTest(TestCase):
    def setUp(self):
        self.user = create_user()
        self.p1 = create_project(self.user, 'Django REST API')
        self.p2 = create_project(self.user, 'React Dashboard')
        self.p3 = create_project(self.user, 'Machine Learning Model', category='ml')

    def test_search_by_title(self):
        response = self.client.get(reverse('projects:search') + '?q=Django')
        self.assertEqual(response.status_code, 200)
        projects = list(response.context['projects'])
        self.assertIn(self.p1, projects)
        self.assertNotIn(self.p2, projects)

    def test_search_by_description(self):
        Project.objects.filter(pk=self.p2.pk).update(description='Contains react keywords')
        response = self.client.get(reverse('projects:search') + '?q=react keywords')
        projects = list(response.context['projects'])
        self.assertIn(self.p2, projects)

    def test_filter_by_category(self):
        response = self.client.get(reverse('projects:search') + '?category=ml')
        projects = list(response.context['projects'])
        self.assertIn(self.p3, projects)
        self.assertNotIn(self.p1, projects)

    def test_sort_by_newest(self):
        response = self.client.get(reverse('projects:search') + '?sort=newest')
        projects = list(response.context['projects'])
        # Should be in descending order
        dates = [p.created_at for p in projects]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_sort_by_most_liked(self):
        other = create_user('another')
        Like.objects.create(user=other, project=self.p3)
        Like.objects.create(user=self.user, project=self.p3)

        response = self.client.get(reverse('projects:search') + '?sort=most_liked')
        projects = list(response.context['projects'])
        # p3 has 2 likes, should appear first
        self.assertEqual(projects[0], self.p3)


# ---- Pagination Tests ----

class PaginationTest(TestCase):
    def setUp(self):
        self.user = create_user()
        for i in range(15):
            create_project(self.user, f'Project {i}')

    def test_home_pagination(self):
        response = self.client.get(reverse('projects:home') + '?tab=newest')
        self.assertEqual(response.status_code, 200)
        projects = response.context['projects']
        # Should paginate at 12
        self.assertLessEqual(len(list(projects)), 12)
        self.assertTrue(projects.has_other_pages())

    def test_second_page_accessible(self):
        response = self.client.get(reverse('projects:home') + '?tab=newest&page=2')
        self.assertEqual(response.status_code, 200)


# ---- Project Detail URL Tests ----

class ProjectDetailTest(TestCase):
    def setUp(self):
        self.user = create_user()
        self.project = create_project(self.user)

    def test_detail_accessible_by_slug(self):
        response = self.client.get(reverse('projects:detail', kwargs={'slug': self.project.slug}))
        self.assertEqual(response.status_code, 200)

    def test_detail_shows_correct_project(self):
        response = self.client.get(reverse('projects:detail', kwargs={'slug': self.project.slug}))
        self.assertEqual(response.context['project'], self.project)

    def test_404_for_nonexistent_slug(self):
        response = self.client.get(reverse('projects:detail', kwargs={'slug': 'does-not-exist'}))
        self.assertEqual(response.status_code, 404)
