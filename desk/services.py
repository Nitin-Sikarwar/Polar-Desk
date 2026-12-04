from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from .models import Alert, AuditLog, Equipment, InventoryItem, Notification, Profile, StockTransaction


def log_action(user, action, instance, details=''):
    AuditLog.objects.create(actor=user, action=action, entity=instance.__class__.__name__, object_id=instance.pk, details=details[:350])


def notify_station(station, title, message, url):
    users = Profile.objects.filter(role__in=['ADMIN', 'MANAGER']).filter(
        Q(role='ADMIN') | Q(station=station)
    ).select_related('user')
    Notification.objects.bulk_create([
        Notification(recipient=p.user, title=title, message=message[:300], url=url)
        for p in users if p.user.is_active
    ])


def update_alert(station, key, title, message, severity='WARNING', active=True, url='/'):
    alert, created = Alert.objects.get_or_create(key=key, defaults={
        'station': station, 'title': title, 'message': message, 'severity': severity, 'active': active,
    })
    was_active = alert.active if not created else False
    if not created:
        alert.station = station
        alert.title = title
        alert.message = message
        alert.severity = severity
        alert.active = active
        alert.resolved_at = None if active else (alert.resolved_at or timezone.now())
        alert.save()
    if active and not was_active:
        notify_station(station, title, message, url)
    return alert


def check_inventory_alert(item):
    low = item.quantity <= item.minimum_stock
    return update_alert(
        item.station, f'inventory:{item.pk}', f'Low stock: {item.name}',
        f'{item.station.name}: {item.quantity} {item.unit} remaining; minimum {item.minimum_stock} {item.unit}.',
        'WARNING', low, reverse('inventory_detail', args=[item.pk]),
    )


@transaction.atomic
def record_stock(item_id, action, amount, user, notes=''):
    item = InventoryItem.objects.select_for_update().get(pk=item_id)
    amount = Decimal(str(amount))
    if amount <= 0:
        raise ValidationError('Quantity must be greater than zero.')
    if action not in ('IN', 'OUT'):
        raise ValidationError('Invalid stock transaction type.')
    change = amount if action == 'IN' else -amount
    if item.quantity + change < 0:
        raise ValidationError(f'Not enough stock. Available: {item.quantity} {item.unit}.')
    item.quantity += change
    item.full_clean()
    item.save(update_fields=['quantity', 'updated_at'])
    entry = StockTransaction.objects.create(
        item=item, action=action, quantity=amount, balance_after=item.quantity,
        recorded_by=user, notes=notes,
    )
    check_inventory_alert(item)
    log_action(user, 'STOCK_TRANSACTION', entry, f'{action} {amount} {item.unit} of {item.name}')
    return entry


def refresh_equipment_alerts(stations):
    for asset in Equipment.objects.filter(station__in=stations):
        overdue = bool(asset.next_service and asset.next_service < timezone.localdate())
        due_key = f'service:{asset.pk}'
        if overdue or Alert.objects.filter(key=due_key, active=True).exists():
            update_alert(asset.station, due_key, f'Overdue service: {asset.name}',
                         f'{asset.asset_code} service was due on {asset.next_service}.',
                         'WARNING', overdue, f'/equipment/{asset.pk}/')
        down_key = f'equipment:{asset.pk}'
        down = asset.status == 'DOWN'
        if down or Alert.objects.filter(key=down_key, active=True).exists():
            update_alert(asset.station, down_key, f'Equipment out of order: {asset.name}',
                         f'{asset.asset_code} is marked out of order.',
                         'CRITICAL', down, f'/equipment/{asset.pk}/')
