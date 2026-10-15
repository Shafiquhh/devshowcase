import random
from django.core.signing import Signer, BadSignature

SIGNER_SALT = 'registration-captcha-salt'


def generate_captcha():
    """
    Generate a cryptographic math challenge.
    Returns:
        dict: {
            'question': '12 + 7',
            'token': '<signed_expected_answer>'
        }
    """
    a = random.randint(3, 19)
    b = random.randint(2, 12)
    expected = a + b

    signer = Signer(salt=SIGNER_SALT)
    token = signer.sign(str(expected))

    return {
        'question': f'{a} + {b}',
        'token': token,
    }


def verify_captcha(answer, token):
    """
    Verify the user answer against the cryptographically signed token.
    Returns bool.
    """
    if not answer or not token:
        return False

    signer = Signer(salt=SIGNER_SALT)
    try:
        expected = signer.unsign(token)
        return str(answer).strip() == str(expected).strip()
    except (BadSignature, Exception):
        return False
