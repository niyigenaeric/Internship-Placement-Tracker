from django.conf import settings

from tracker.coordinator_helpers import is_coordinator, pending_counts


def google_oauth(request):
    return {"google_oauth_enabled": settings.GOOGLE_OAUTH_ENABLED}


def coordinator_counts(request):
    """Give every coordinator page the same sidebar badge counts.

    Previously only a few views passed these counts, so the sidebar badges
    appeared on some coordinator pages and vanished on others.
    """
    match = getattr(request, "resolver_match", None)
    if not match or not (match.url_name or "").startswith("coordinator"):
        return {}
    user = getattr(request, "user", None)
    if user is None or not is_coordinator(user):
        return {}
    return pending_counts()
