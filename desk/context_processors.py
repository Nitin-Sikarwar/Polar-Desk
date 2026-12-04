from .models import Notification


def global_context(request):
    if not request.user.is_authenticated:
        return {}
    profile = getattr(request.user, 'profile', None)
    return {
        'current_profile': profile,
        'nav_unread_count': Notification.objects.filter(recipient=request.user, is_read=False).count(),
    }
