/**
 * DevShowcase — Main JavaScript
 * Handles: like/unlike AJAX, image previews, gallery, auto-dismiss alerts, etc.
 */

'use strict';

// ---- CSRF helpers ----
function getCookie(name) {
  let cookieValue = null;
  if (document.cookie && document.cookie !== '') {
    const cookies = document.cookie.split(';');
    for (let cookie of cookies) {
      cookie = cookie.trim();
      if (cookie.startsWith(name + '=')) {
        cookieValue = decodeURIComponent(cookie.slice(name.length + 1));
        break;
      }
    }
  }
  return cookieValue;
}

const csrfToken = getCookie('csrftoken');

// ---- Like / Unlike ----
function initLikeButtons() {
  document.querySelectorAll('[data-like-url]').forEach(btn => {
    btn.addEventListener('click', async function (e) {
      e.preventDefault();

      if (btn.dataset.requiresAuth === 'true') {
        window.location.href = btn.dataset.loginUrl || '/accounts/login/';
        return;
      }

      // Prevent duplicate clicks while in-flight
      if (btn.dataset.loading === 'true') {
        return;
      }
      btn.dataset.loading = 'true';

      const url = btn.dataset.likeUrl;
      const countEl = btn.querySelector('.like-count, .like-count-display');
      const icon = btn.querySelector('.like-icon');
      const wasLiked = btn.classList.contains('liked');
      const prevCount = countEl ? parseInt(countEl.textContent.trim(), 10) || 0 : 0;

      // Optimistic visual update by exactly 1
      btn.classList.toggle('liked', !wasLiked);
      const voteLabel = btn.querySelector('.vote-label');
      if (voteLabel) {
        voteLabel.textContent = !wasLiked ? 'Boosted' : 'Boost';
      }
      if (countEl) {
        countEl.textContent = wasLiked ? Math.max(0, prevCount - 1) : prevCount + 1;
      }

      // Trigger tactile pop and sparkle animation on upvote
      if (!wasLiked) {
        btn.classList.remove('vote-pop');
        void btn.offsetWidth; // force reflow
        btn.classList.add('vote-pop');

        if (icon) {
          icon.classList.remove('arrow-jump');
          void icon.offsetWidth;
          icon.classList.add('arrow-jump');
        }

        if (countEl) {
          countEl.classList.remove('count-bounce');
          void countEl.offsetWidth;
          countEl.classList.add('count-bounce');
        }

        createUpvoteSparkles(btn);
      }

      try {
        const response = await fetch(url, {
          method: 'POST',
          headers: {
            'X-CSRFToken': csrfToken,
            'X-Requested-With': 'XMLHttpRequest',
            'Content-Type': 'application/json',
          },
        });

        if (!response.ok) {
          const data = await response.json().catch(() => ({}));
          // Revert on error
          btn.classList.toggle('liked', wasLiked);
          if (countEl) countEl.textContent = prevCount;
          showToast(data.error || 'Could not process like.', 'error');
        } else {
          const data = await response.json();
          // Set exact count returned by database
          if (countEl && typeof data.like_count === 'number') {
            countEl.textContent = data.like_count;
          }
          btn.classList.toggle('liked', Boolean(data.liked));
          if (voteLabel) {
            voteLabel.textContent = Boolean(data.liked) ? 'Boosted' : 'Boost';
          }
        }
      } catch (err) {
        // Network error — revert
        btn.classList.toggle('liked', wasLiked);
        if (voteLabel) {
          voteLabel.textContent = wasLiked ? 'Boosted' : 'Boost';
        }
        if (countEl) countEl.textContent = prevCount;
        showToast('Network error. Please try again.', 'error');
      } finally {
        delete btn.dataset.loading;
      }
    });
  });
}

// ---- Upvote Sparkles Micro-Animation ----
function createUpvoteSparkles(button) {
  const rect = button.getBoundingClientRect();
  const particleCount = 8;
  const colors = ['#5e6ad2', '#707ce6', '#38bdf8', '#f59e0b', '#10b981', '#ec4899'];

  for (let i = 0; i < particleCount; i++) {
    const p = document.createElement('span');
    p.className = 'upvote-particle';

    const angle = (i / particleCount) * 2 * Math.PI + (Math.random() * 0.4 - 0.2);
    const distance = 26 + Math.random() * 20;
    const destX = Math.cos(angle) * distance;
    const destY = Math.sin(angle) * distance - 8;

    p.style.setProperty('--dest-x', `${destX}px`);
    p.style.setProperty('--dest-y', `${destY}px`);
    p.style.backgroundColor = colors[i % colors.length];

    const size = 5 + Math.random() * 3;
    p.style.width = `${size}px`;
    p.style.height = `${size}px`;
    p.style.left = `${rect.left + rect.width / 2 + window.scrollX}px`;
    p.style.top = `${rect.top + rect.height / 2 + window.scrollY}px`;

    document.body.appendChild(p);
    setTimeout(() => p.remove(), 700);
  }
}

// ---- Toast Notifications ----
function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container') || createToastContainer();
  const toast = document.createElement('div');
  const icon = type === 'error' ? 'bi-exclamation-triangle-fill'
    : type === 'success' ? 'bi-check-circle-fill'
    : 'bi-info-circle-fill';

  toast.className = `toast-notification toast-${type} show`;
  toast.innerHTML = `<i class="bi ${icon} me-2"></i>${message}`;
  container.appendChild(toast);

  setTimeout(() => {
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function createToastContainer() {
  const c = document.createElement('div');
  c.id = 'toast-container';
  c.style.cssText = `
    position: fixed; bottom: 1.5rem; right: 1.5rem;
    z-index: 9999; display: flex; flex-direction: column; gap: 0.5rem;
  `;
  document.body.appendChild(c);
  addToastStyles();
  return c;
}

function addToastStyles() {
  if (document.getElementById('toast-styles')) return;
  const style = document.createElement('style');
  style.id = 'toast-styles';
  style.textContent = `
    .toast-notification {
      background: #1a1f2e;
      border: 1px solid rgba(255,255,255,0.1);
      color: #e8eaf0;
      padding: 0.875rem 1.25rem;
      border-radius: 10px;
      font-size: 0.875rem;
      font-weight: 500;
      max-width: 360px;
      opacity: 0;
      transform: translateX(20px);
      transition: all 0.3s ease;
      box-shadow: 0 8px 24px rgba(0,0,0,0.4);
    }
    .toast-notification.show { opacity: 1; transform: translateX(0); }
    .toast-error { border-left: 3px solid #ff4757; }
    .toast-success { border-left: 3px solid #2ed573; }
    .toast-info { border-left: 3px solid #6c63ff; }
  `;
  document.head.appendChild(style);
}

// ---- Auto-dismiss alerts ----
function initAlerts() {
  document.querySelectorAll('.message-alert').forEach(alert => {
    setTimeout(() => {
      if (alert && alert.parentNode) {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
        bsAlert.close();
      }
    }, 5000);
  });
}

// ---- Image Gallery ----
function initGallery() {
  const mainImg = document.getElementById('gallery-main-img');
  if (!mainImg) return;

  document.querySelectorAll('.gallery-thumb').forEach(thumb => {
    thumb.addEventListener('click', function () {
      document.querySelectorAll('.gallery-thumb').forEach(t => t.classList.remove('active'));
      this.classList.add('active');
      const src = this.dataset.full || this.querySelector('img')?.src;
      if (src) {
        mainImg.style.opacity = '0';
        setTimeout(() => {
          mainImg.src = src;
          mainImg.style.opacity = '1';
        }, 150);
      }
    });
  });

  // Lightbox on main image click
  mainImg.style.cursor = 'zoom-in';
  mainImg.addEventListener('click', function () {
    openLightbox(this.src);
  });
}

function openLightbox(src) {
  const overlay = document.createElement('div');
  overlay.style.cssText = `
    position: fixed; inset: 0; background: rgba(0,0,0,0.92); z-index: 10000;
    display: flex; align-items: center; justify-content: center; cursor: zoom-out;
    animation: fadeIn 0.2s ease;
  `;
  const img = document.createElement('img');
  img.src = src;
  img.style.cssText = 'max-width: 90vw; max-height: 90vh; border-radius: 8px; object-fit: contain;';
  overlay.appendChild(img);
  overlay.addEventListener('click', () => overlay.remove());
  document.body.appendChild(overlay);

  const style = document.createElement('style');
  style.textContent = '@keyframes fadeIn { from { opacity:0 } to { opacity:1 } }';
  document.head.appendChild(style);
}

// ---- Image Upload Preview ----
function initImagePreviews() {
  const inputs = document.querySelectorAll('input[type="file"][accept*="image"]');

  inputs.forEach(input => {
    const previewId = input.dataset.previewTarget || input.id + '-preview';
    let previewContainer = document.getElementById(previewId);

    if (!previewContainer) {
      previewContainer = document.createElement('div');
      previewContainer.id = previewId;
      previewContainer.className = 'image-preview-grid';
      input.parentNode.insertBefore(previewContainer, input.nextSibling);
    }

    input.addEventListener('change', function () {
      previewContainer.innerHTML = '';
      const files = Array.from(this.files || []);

      files.forEach((file, idx) => {
        if (!file.type.startsWith('image/')) return;

        const reader = new FileReader();
        reader.onload = (e) => {
          const item = document.createElement('div');
          item.className = 'preview-item';
          item.innerHTML = `
            <img src="${e.target.result}" alt="Preview ${idx + 1}" />
            <button type="button" class="preview-remove" aria-label="Remove image" data-index="${idx}">
              <i class="bi bi-x"></i>
            </button>
          `;
          previewContainer.appendChild(item);
        };
        reader.readAsDataURL(file);
      });
    });
  });
}

// ---- Single thumbnail preview ----
function initThumbnailPreview() {
  const thumbnailInput = document.getElementById('thumbnail-upload');
  if (!thumbnailInput) return;

  const existingPreview = document.getElementById('thumbnail-preview');
  if (!existingPreview) return;

  thumbnailInput.addEventListener('change', function () {
    const file = this.files?.[0];
    if (file && file.type.startsWith('image/')) {
      const reader = new FileReader();
      reader.onload = (e) => {
        existingPreview.src = e.target.result;
        existingPreview.style.display = 'block';
      };
      reader.readAsDataURL(file);
    }
  });
}

// ---- Drag & Drop Upload Zone ----
function initDragDrop() {
  document.querySelectorAll('.upload-zone').forEach(zone => {
    const inputId = zone.dataset.inputId;
    const input = inputId ? document.getElementById(inputId) : zone.querySelector('input[type="file"]');

    if (!input) return;

    zone.addEventListener('click', () => input.click());

    zone.addEventListener('dragover', (e) => {
      e.preventDefault();
      zone.classList.add('drag-over');
    });

    zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));

    zone.addEventListener('drop', (e) => {
      e.preventDefault();
      zone.classList.remove('drag-over');
      if (e.dataTransfer.files.length) {
        const dt = new DataTransfer();
        Array.from(e.dataTransfer.files).forEach(f => dt.items.add(f));
        input.files = dt.files;
        input.dispatchEvent(new Event('change', { bubbles: true }));
      }
    });
  });
}

// ---- Tags input with chip display ----
function initTagsInput() {
  const input = document.getElementById('tags-input');
  if (!input) return;

  const wrapper = document.createElement('div');
  wrapper.className = 'tags-display mt-2 d-flex flex-wrap gap-1';
  input.parentNode.insertBefore(wrapper, input.nextSibling);

  function updateTags() {
    wrapper.innerHTML = '';
    const tags = input.value.split(',').map(t => t.trim()).filter(Boolean);
    tags.forEach(tag => {
      if (!tag) return;
      const chip = document.createElement('span');
      chip.className = 'card-tag';
      chip.textContent = tag;
      wrapper.appendChild(chip);
    });
  }

  input.addEventListener('input', updateTags);
  updateTags();
}

// ---- Delete confirmation ----
function initDeleteConfirm() {
  document.querySelectorAll('[data-confirm]').forEach(el => {
    el.addEventListener('click', function (e) {
      if (!confirm(this.dataset.confirm || 'Are you sure?')) {
        e.preventDefault();
      }
    });
  });
}

// ---- Scroll reveal animation ----
function initScrollReveal() {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('revealed');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.1, rootMargin: '0px 0px -40px 0px' });

  document.querySelectorAll('.project-card, .reveal-on-scroll').forEach(el => {
    el.style.opacity = '0';
    el.style.transform = 'translateY(20px)';
    el.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
    observer.observe(el);
  });

  // CSS for revealed state
  const style = document.createElement('style');
  style.textContent = '.revealed { opacity: 1 !important; transform: translateY(0) !important; }';
  document.head.appendChild(style);
}

// ---- Navbar scroll effect ----
function initNavbarScroll() {
  const nav = document.getElementById('main-nav');
  if (!nav) return;

  window.addEventListener('scroll', () => {
    if (window.scrollY > 20) {
      nav.style.boxShadow = '0 4px 20px rgba(0,0,0,0.4)';
    } else {
      nav.style.boxShadow = 'none';
    }
  }, { passive: true });
}

// ---- Daily Sprint Countdown Timer ----
function initDailySprintTimer() {
  const timerEl = document.getElementById('daily-sprint-timer');
  if (!timerEl) return;

  function updateTimer() {
    const now = new Date();
    // Midnight UTC
    const nextMidnightUTC = new Date(Date.UTC(
      now.getUTCFullYear(),
      now.getUTCMonth(),
      now.getUTCDate() + 1,
      0, 0, 0, 0
    ));
    const diff = Math.max(0, nextMidnightUTC - now);
    const hours = Math.floor(diff / (1000 * 60 * 60));
    const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
    const seconds = Math.floor((diff % (1000 * 60)) / 1000);

    const pad = (n) => String(n).padStart(2, '0');
    timerEl.textContent = `${pad(hours)}h ${pad(minutes)}m ${pad(seconds)}s`;
  }

  updateTimer();
  setInterval(updateTimer, 1000);
}

// ---- Init ----
document.addEventListener('DOMContentLoaded', () => {
  initLikeButtons();
  initAlerts();
  initGallery();
  initImagePreviews();
  initThumbnailPreview();
  initDragDrop();
  initTagsInput();
  initDeleteConfirm();
  initScrollReveal();
  initNavbarScroll();
  initDailySprintTimer();
});
