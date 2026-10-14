# DevShowcase — Community Project Platform

A production-ready Django web application where developers can upload projects, discover community work, and compete for visibility through likes.

---

## Features

- **Project Discovery** — Leaderboards for Today, This Week, All Time, and Newest
- **Like System** — Database-enforced uniqueness, AJAX-powered, with timestamps for leaderboard accuracy
- **Image Uploads** — Secure validation (magic bytes + Pillow), 5 MB limit, 5 images per project
- **User Profiles** — Avatars, bios, social links, project history that never disappears
- **Search & Filter** — By title, description, category, tag, and sort order
- **Auth** — Registration, login, profile editing, object-level permissions
- **Security** — CSRF, input validation, safe filenames, no secret keys in source

---

## Technology Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11+, Django 6.x |
| Database | PostgreSQL |
| Frontend | HTML5, CSS3, JavaScript (vanilla), Django Templates |
| Static Files | WhiteNoise |
| Image Processing | Pillow |
| Forms | django-crispy-forms + crispy-bootstrap5 |

---

## Prerequisites

- Python 3.11 or higher (tested on 3.14)
- PostgreSQL 14+
- pip

---

## Installation

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd devshowcase
```

### 2. Create and activate a virtual environment (recommended)

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install django psycopg2-binary Pillow python-decouple whitenoise django-crispy-forms crispy-bootstrap5
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and set your values:

```ini
SECRET_KEY=your-very-secret-key-here
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=showcase_db
DB_USER=postgres
DB_PASSWORD=your_db_password
DB_HOST=localhost
DB_PORT=5432

TIME_ZONE=UTC
MAX_IMAGE_SIZE_MB=5
MAX_IMAGES_PER_PROJECT=5
```

### 5. Set up the PostgreSQL database

```sql
-- Connect to PostgreSQL as superuser
CREATE DATABASE showcase_db;
CREATE USER showcase_user WITH PASSWORD 'yourpassword';
GRANT ALL PRIVILEGES ON DATABASE showcase_db TO showcase_user;
```

Update `DB_USER` and `DB_PASSWORD` in `.env` accordingly.

### 6. Run migrations

```bash
python manage.py migrate
```

### 7. Create a superuser (optional, for admin access)

```bash
python manage.py createsuperuser
```

### 8. Start the development server

```bash
python manage.py runserver
```

Visit http://localhost:8000

---

## Running Tests

```bash
# Run all tests
python manage.py test projects accounts

# Run specific test class
python manage.py test projects.tests.LikeSystemTest

# Run with verbosity
python manage.py test projects accounts --verbosity=2
```

Tests use SQLite in memory by default. PostgreSQL-specific constraint tests (e.g. duplicate like IntegrityError) require a live test DB.

---

## Project Structure

```
devshowcase/
├── showcase/           # Django project settings
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── accounts/           # User auth and profiles
│   ├── models.py       # UserProfile
│   ├── views.py
│   ├── forms.py
│   ├── urls.py
│   └── signals.py
├── projects/           # Core app
│   ├── models.py       # Project, ProjectImage, Like, Tag
│   ├── views.py
│   ├── forms.py
│   ├── image_utils.py  # Secure image validation
│   ├── urls.py
│   └── tests.py
├── templates/
├── static/
│   ├── css/main.css
│   └── js/main.js
├── media/              # Uploaded files (gitignored)
├── .env                # Local config (gitignored)
├── .env.example        # Template
└── README.md
```

---

## Environment Variables Reference

| Variable | Default | Description |
|----------|---------|-------------|
| SECRET_KEY | required | Django secret key |
| DEBUG | False | Enable debug mode |
| ALLOWED_HOSTS | localhost,127.0.0.1 | Comma-separated hosts |
| DB_NAME | showcase_db | PostgreSQL database |
| DB_USER | postgres | PostgreSQL user |
| DB_PASSWORD | required | PostgreSQL password |
| DB_HOST | localhost | PostgreSQL host |
| DB_PORT | 5432 | PostgreSQL port |
| TIME_ZONE | UTC | Django timezone |
| MAX_IMAGE_SIZE_MB | 5 | Upload size limit |
| MAX_IMAGES_PER_PROJECT | 5 | Images per project |

---

## Leaderboard Logic

Rankings are calculated dynamically from Like.created_at timestamps. No resets needed.

- **Today**: likes where created_at__date == today
- **This Week**: likes where created_at >= Monday 00:00 UTC
- **All Time**: all likes

Old likes remain in the database permanently.

---

## Image Upload Security

1. File size limit (configurable, default 5 MB)
2. Extension allowlist: .jpg, .jpeg, .png, .webp, .gif
3. Content-Type header check (advisory)
4. Magic bytes verification (actual file header bytes)
5. Pillow Image.open() + verify() — rejects corrupted/malicious files

---

## Deployment Options

This project is fully prepared for multi-platform cloud deployment with:
- `requirements.txt` — pinned production dependencies
- `Procfile` & `build.sh` — for PaaS (Render, Railway, Heroku)
- `Dockerfile` & `docker-compose.yml` — for containerized deployments (VPS, Fly.io, AWS)
- `render.yaml` — 1-click Render blueprint with PostgreSQL and persistent media disk
- WhiteNoise asset compression & manifest hashing

---

### Option 1: Render (Recommended — Free/Easy)

1. Push your repository to GitHub or GitLab.
2. Sign in to [Render](https://render.com/).
3. Click **New +** -> **Blueprint**.
4. Connect this repository. Render will automatically detect [`render.yaml`](file:///d:/new%20idea/render.yaml) and create:
   - A managed PostgreSQL database
   - The web service running Gunicorn
   - Automatic `build.sh` execution (`pip install`, `collectstatic`, `migrate`)
   - A persistent disk mounted at `/app/media` for uploaded user images

---

### Option 2: Railway

1. Push your repository to GitHub.
2. Sign in to [Railway](https://railway.app/).
3. Click **New Project** -> **Deploy from GitHub repo**.
4. Add a **PostgreSQL** database service in the Railway canvas.
5. In the Web service **Variables**, Railway automatically injects `DATABASE_URL`. Set:
   ```env
   DEBUG=False
   SECRET_KEY=your-secure-random-key
   ALLOWED_HOSTS=.railway.app,localhost
   CSRF_TRUSTED_ORIGINS=https://*.railway.app
   ```
6. Set the **Build Command** to `./build.sh` and **Start Command** to:
   ```bash
   gunicorn showcase.wsgi:application --bind 0.0.0.0:$PORT --workers 3
   ```

---

### Option 3: Docker & Docker Compose (Any VPS / Server)

Run both the Django web server and PostgreSQL with persistent data volumes:

```bash
# 1. Clone repository on your server
git clone <your-repo>
cd devshowcase

# 2. Build and launch containers
docker compose up -d --build

# 3. Create superuser
docker compose exec web python manage.py createsuperuser

# 4. (Optional) Seed realistic test data
docker compose exec web python manage.py seed_data
```

---

### Option 4: Linux VPS (Ubuntu/Debian with Nginx + Gunicorn)

1. **System packages**:
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-pip libpq-dev nginx
   ```
2. **Environment & App**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env # Edit with your real domain and postgres credentials
   ./build.sh
   ```
3. **Run with Systemd & Gunicorn**:
   Create `/etc/systemd/system/devshowcase.service` pointing to `gunicorn showcase.wsgi:application`.
4. **Configure Nginx**:
   Reverse proxy port 80/443 to `http://127.0.0.1:8000` with `proxy_set_header X-Forwarded-Proto $scheme;`.

---

## Admin

Access Django admin at /admin/ with superuser credentials.
