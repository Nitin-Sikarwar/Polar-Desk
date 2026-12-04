from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from .models import Station


def role(user):
    if not user.is_authenticated:
        return None
    try:
        return user.profile.role
    except Exception:
        return None


def can_manage(user):
    return role(user) in ('ADMIN', 'MANAGER')


def visible_stations(user):
    if role(user) == 'ADMIN':
        return Station.objects.all()
    station_id = getattr(getattr(user, 'profile', None), 'station_id', None)
    return Station.objects.filter(pk=station_id) if station_id else Station.objects.none()


def visible_station_ids(user):
    return visible_stations(user).values_list('pk', flat=True)


def check_station(user, station):
    if role(user) == 'ADMIN':
        return
    if not station or station.pk != getattr(getattr(user, 'profile', None), 'station_id', None):
        raise PermissionDenied('You are not assigned to this station.')


def require_roles(*accepted):
    def decorator(fn):
        @login_required
        @wraps(fn)
        def wrapped(request, *args, **kwargs):
            if role(request.user) not in accepted:
                raise PermissionDenied('Your role does not have this permission.')
            return fn(request, *args, **kwargs)
        return wrapped
    return decorator
