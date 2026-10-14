"""
Secure image upload validation utilities.
Validates actual file content using magic bytes and Pillow.
Compatible with Python 3.13+ (imghdr removed from stdlib).
"""
import logging
from django.conf import settings
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

# Allowed image formats as detected by Pillow
ALLOWED_PILLOW_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}

# Allowed file extensions
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}

# Allowed browser-reported MIME types (not trusted alone)
ALLOWED_CONTENT_TYPES = {
    'image/jpeg', 'image/jpg', 'image/png',
    'image/webp', 'image/gif',
}

# Magic byte signatures for image formats
IMAGE_MAGIC_SIGNATURES = [
    (b'\xff\xd8\xff', 'JPEG'),
    (b'\x89PNG\r\n\x1a\n', 'PNG'),
    (b'GIF87a', 'GIF'),
    (b'GIF89a', 'GIF'),
    (b'RIFF', 'WEBP'),  # RIFF....WEBP
]


def _check_magic_bytes(header: bytes) -> str | None:
    """Return format name if magic bytes match a known image format, else None."""
    for magic, fmt in IMAGE_MAGIC_SIGNATURES:
        if header[:len(magic)] == magic:
            if fmt == 'WEBP' and b'WEBP' not in header[:12]:
                continue
            return fmt
    return None


def validate_image_file(uploaded_file):
    """
    Validates that an uploaded file is a genuine, safe image.

    Checks:
    1. File size within limits
    2. File extension is acceptable
    3. Content-type header (advisory only)
    4. Magic bytes confirm an image format
    5. Pillow can open and verify the image

    Raises ValidationError on failure.
    """
    if not uploaded_file:
        return

    max_size = getattr(settings, 'MAX_IMAGE_SIZE_BYTES', 5 * 1024 * 1024)

    # 1. Size check
    if uploaded_file.size > max_size:
        max_mb = max_size / (1024 * 1024)
        raise ValidationError(
            f'Image size ({uploaded_file.size / 1024 / 1024:.1f} MB) exceeds '
            f'the {max_mb:.0f} MB limit.'
        )

    # 2. Extension check
    name = (uploaded_file.name or '').lower()
    if not any(name.endswith(ext) for ext in ALLOWED_EXTENSIONS):
        raise ValidationError(
            'Unsupported file extension. Upload a JPEG, PNG, WebP, or GIF image.'
        )

    # 3. Content-type (advisory)
    content_type = getattr(uploaded_file, 'content_type', '') or ''
    if content_type and content_type not in ALLOWED_CONTENT_TYPES:
        raise ValidationError(
            f'Invalid content type: {content_type}. '
            'Only image files are accepted.'
        )

    # 4. Magic bytes check — read first 12 bytes
    try:
        uploaded_file.seek(0)
        header = uploaded_file.read(12)
        uploaded_file.seek(0)
    except Exception:
        raise ValidationError('Could not read the uploaded file.')

    detected_fmt = _check_magic_bytes(header)
    if detected_fmt is None:
        raise ValidationError(
            'File content does not match a valid image format. '
            'Only JPEG, PNG, WebP, and GIF images are accepted.'
        )

    # 5. Pillow open + verify (catches corrupted/malicious files)
    try:
        from PIL import Image, UnidentifiedImageError
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)

        # Check Pillow agrees on the format
        if img.format not in ALLOWED_PILLOW_FORMATS:
            raise ValidationError(
                f'Unsupported image format: {img.format}. '
                'Only JPEG, PNG, WebP, and GIF images are accepted.'
            )

        img.verify()  # Raises if image is corrupted
        uploaded_file.seek(0)
    except ValidationError:
        raise
    except Exception as e:
        uploaded_file.seek(0)
        raise ValidationError(
            'The image file is invalid or corrupted. Please upload a valid image.'
        )

    logger.debug(
        f'Image validated OK: name={uploaded_file.name}, '
        f'size={uploaded_file.size}, format={detected_fmt}'
    )


def get_image_dimensions(uploaded_file) -> tuple[int, int]:
    """Returns (width, height) using Pillow. Returns (0, 0) on error."""
    try:
        from PIL import Image
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        width, height = img.size
        uploaded_file.seek(0)
        return width, height
    except Exception:
        try:
            uploaded_file.seek(0)
        except Exception:
            pass
        return 0, 0
