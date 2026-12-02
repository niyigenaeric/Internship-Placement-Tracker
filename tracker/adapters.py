from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.db import transaction

from tracker.models import Student


class GoogleStudentSocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_auto_signup_allowed(self, request, sociallogin):
        return False

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        Student.objects.get_or_create(profile=user.profile)
        return user
