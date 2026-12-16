import hashlib
import secrets

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from tracker.forms import RecruiterActivationForm
from tracker.models import OrganizationMembership, Profile, RecruiterInvite


def hash_recruiter_invite_code(code):
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def generate_recruiter_invite_code():
    return secrets.token_urlsafe(24)


def activate_recruiter_invite(data):
    form = RecruiterActivationForm(data)
    if not form.is_valid():
        return None, form

    email = form.cleaned_data["email"]
    user_model = get_user_model()
    try:
        with transaction.atomic():
            invite = (
                RecruiterInvite.objects.select_for_update()
                .select_related("organization")
                .filter(
                    code_hash=hash_recruiter_invite_code(
                        form.cleaned_data["code"]
                    )
                )
                .first()
            )
            if (
                invite is None
                or invite.used_at is not None
                or invite.expires_at <= timezone.now()
            ):
                form.add_error(
                    "code",
                    "This invitation code is invalid, expired, or already used.",
                )
                return None, form

            if user_model._default_manager.filter(
                Q(email__iexact=email) | Q(username__iexact=email)
            ).exists():
                form.add_error(
                    "email",
                    "An account with this email already exists. Sign in instead.",
                )
                return None, form

            full_name = form.cleaned_data["full_name"]
            name_parts = full_name.split(None, 1)
            username = email
            if len(username) > 150:
                username = f"recruiter-{secrets.token_hex(16)}"
                while user_model._default_manager.filter(
                    username__iexact=username
                ).exists():
                    username = f"recruiter-{secrets.token_hex(16)}"
            user = user_model.objects.create_user(
                username=username,
                email=email,
                password=form.cleaned_data["password"],
                first_name=name_parts[0],
                last_name=name_parts[1] if len(name_parts) > 1 else "",
            )
            profile = user.profile
            profile.role = Profile.Role.RECRUITER
            profile.save(update_fields=["role", "updated_at"])
            OrganizationMembership.objects.create(
                organization=invite.organization,
                profile=profile,
            )
            invite.used_at = timezone.now()
            invite.used_by = user
            invite.save(update_fields=["used_at", "used_by"])
    except IntegrityError:
        if user_model._default_manager.filter(
            Q(email__iexact=email) | Q(username__iexact=email)
        ).exists():
            form.add_error(
                "email",
                "An account with this email already exists. Sign in instead.",
            )
            return None, form
        raise

    return user, form
