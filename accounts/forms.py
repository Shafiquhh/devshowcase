from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from .models import UserProfile
from PIL import Image as PILImage


from .captcha import verify_captcha, generate_captcha


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, widget=forms.EmailInput(attrs={
        'class': 'form-control',
        'placeholder': 'Enter your email',
    }))
    first_name = forms.CharField(max_length=30, required=False, widget=forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': 'First name (optional)',
    }))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': 'Last name (optional)',
    }))
    captcha_answer = forms.CharField(
        label="Human Verification",
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter result',
            'autocomplete': 'off',
            'id': 'id_captcha_answer',
        }),
    )
    captcha_token = forms.CharField(
        required=True,
        widget=forms.HiddenInput(attrs={'id': 'id_captcha_token'}),
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if field_name != 'captcha_token':
                field.widget.attrs.update({'class': 'form-control'})

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("A user with this email already exists.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        captcha_answer = cleaned_data.get('captcha_answer')
        captcha_token = cleaned_data.get('captcha_token')

        if not verify_captcha(captcha_answer, captcha_token):
            self.add_error('captcha_answer', 'Incorrect answer. Please solve the security question.')
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            field.widget.attrs.update({'class': 'form-control'})


class UserUpdateForm(forms.ModelForm):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(max_length=30, required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'class': 'form-control'})

    def clean_email(self):
        email = self.cleaned_data.get('email')
        user = self.instance
        if User.objects.filter(email=email).exclude(pk=user.pk).exists():
            raise forms.ValidationError("A user with this email already exists.")
        return email


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ('bio', 'avatar', 'website', 'github_username', 'twitter_username')
        widgets = {
            'bio': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Tell us about yourself...'}),
            'website': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://yourwebsite.com'}),
            'github_username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'GitHub username'}),
            'twitter_username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Twitter/X username'}),
        }

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        from django.core.files.uploadedfile import UploadedFile
        # Only validate when a new file was actually uploaded by user
        if avatar and isinstance(avatar, UploadedFile):
            # Check size
            if avatar.size > 2 * 1024 * 1024:
                raise forms.ValidationError("Avatar image must be 2 MB or smaller.")
            # Validate using Pillow
            try:
                avatar.seek(0)
                img = PILImage.open(avatar.file)
                if img.format not in ('JPEG', 'PNG', 'GIF', 'WEBP'):
                    raise forms.ValidationError(
                        "Upload a valid image. Only JPEG, PNG, GIF, and WebP are allowed."
                    )
                avatar.seek(0)
            except forms.ValidationError:
                raise
            except Exception:
                try:
                    avatar.seek(0)
                except Exception:
                    pass
                raise forms.ValidationError("The uploaded file is not a valid image.")
        return avatar
