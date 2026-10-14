"""
Seed command to populate the database with realistic test data.
Creates users, projects, categories, tags, and likes.
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
import random

from projects.models import Project, Tag, Like
from accounts.models import UserProfile


class Command(BaseCommand):
    help = 'Seeds database with realistic demo users, projects, and likes'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE('Seeding demo data...'))

        # 1. Superuser
        admin, created = User.objects.get_or_create(
            username='admin',
            defaults={'email': 'admin@example.com', 'is_staff': True, 'is_superuser': True}
        )
        if created:
            admin.set_password('admin123')
            admin.save()
            self.stdout.write(self.style.SUCCESS('Created superuser: admin / admin123'))
        else:
            self.stdout.write('Superuser admin already exists.')

        # 2. Demo creators
        creators_data = [
            {'username': 'elena_code', 'email': 'elena@example.com', 'bio': 'Full-stack engineer & open-source enthusiast.', 'github': 'elenacode'},
            {'username': 'marcus_ai', 'email': 'marcus@example.com', 'bio': 'ML researcher building multimodal agents & pipelines.', 'github': 'marcus-ai'},
            {'username': 'sophia_dev', 'email': 'sophia@example.com', 'bio': 'UI/UX engineer & creative technologist.', 'github': 'sophiadev'},
        ]

        users = [admin]
        for cdata in creators_data:
            user, u_created = User.objects.get_or_create(
                username=cdata['username'],
                defaults={'email': cdata['email']}
            )
            if u_created:
                user.set_password('password123')
                user.save()
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.bio = cdata['bio']
            profile.github_username = cdata['github']
            profile.save()
            users.append(user)

        # 3. Tags
        tag_names = ['python', 'django', 'react', 'nextjs', 'ai', 'llm', 'tailwind', 'typescript', 'postgres', 'docker']
        tags = {}
        for name in tag_names:
            t, _ = Tag.objects.get_or_create(name=name, defaults={'slug': name})
            tags[name] = t

        # 4. Demo projects
        sample_projects = [
            {
                'author': users[1],
                'title': 'OmniCanvas: Realtime Collaborative Whiteboard',
                'description': 'A high-performance infinite canvas built for remote teams. Features infinite zoom, vector sketching, Markdown cards, and real-time multiplayer synchronization via WebSockets.',
                'category': 'web',
                'tags': [tags['typescript'], tags['react'], tags['docker']],
                'github_url': 'https://github.com/example/omnicanvas',
                'demo_url': 'https://omnicanvas.example.com',
            },
            {
                'author': users[2],
                'title': 'WhisperMind: Local Speech-to-Summary Assistant',
                'description': 'Offline-first voice assistant that transcribes system audio and generates structured meeting minutes using local quantized open-weights LLMs.',
                'category': 'ml',
                'tags': [tags['python'], tags['ai'], tags['llm']],
                'github_url': 'https://github.com/example/whispermind',
                'demo_url': 'https://whispermind.example.com',
            },
            {
                'author': users[3],
                'title': 'Aura UI: Modern Glassmorphic Component Library',
                'description': 'An accessible, themeable design system featuring micro-interactions, dark mode out of the box, and zero-runtime CSS with modern styling primitives.',
                'category': 'ui',
                'tags': [tags['react'], tags['tailwind'], tags['typescript']],
                'github_url': 'https://github.com/example/aura-ui',
                'demo_url': 'https://aura-ui.example.com',
            },
            {
                'author': users[0],
                'title': 'DevMetrics: Distributed Telemetry Dashboard',
                'description': 'A lightweight APM and logging dashboard that monitors request latencies, memory pressure, and background workers in real-time.',
                'category': 'devtools',
                'tags': [tags['python'], tags['django'], tags['postgres']],
                'github_url': 'https://github.com/example/devmetrics',
                'demo_url': 'https://devmetrics.example.com',
            },
            {
                'author': users[1],
                'title': 'PolyGlot Code Translator',
                'description': 'Translates AST and idiomatic patterns between Python, Go, and Rust with syntax verification and test case generation.',
                'category': 'devtools',
                'tags': [tags['python'], tags['ai']],
                'github_url': 'https://github.com/example/polyglot-trans',
                'demo_url': '',
            },
        ]

        created_projects = []
        for pdata in sample_projects:
            project, p_created = Project.objects.get_or_create(
                title=pdata['title'],
                defaults={
                    'author': pdata['author'],
                    'description': pdata['description'],
                    'category': pdata['category'],
                    'github_url': pdata['github_url'],
                    'demo_url': pdata['demo_url'],
                }
            )
            if p_created:
                project.tags.set(pdata['tags'])
            created_projects.append(project)

        # 5. Likes with varying timestamps for leaderboard testing
        now = timezone.now()
        for idx, project in enumerate(created_projects):
            # Like counts staggered: project 0 has most likes, etc.
            likers = users[:(len(users) - (idx % 2))]
            for l_idx, liker in enumerate(likers):
                like, l_created = Like.objects.get_or_create(user=liker, project=project)
                # Distribute timestamps: today vs this week
                if l_idx == 0:
                    like.created_at = now - timedelta(hours=2)
                elif l_idx == 1:
                    like.created_at = now - timedelta(days=2)
                else:
                    like.created_at = now - timedelta(days=5)
                like.save()

        self.stdout.write(self.style.SUCCESS(
            f'Seeded successfully! {len(users)} users, {len(created_projects)} projects created.'
        ))
