import csv
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (CreateUserForm, EditUserForm, EquipmentForm, IncidentForm, InventoryForm,
                    ResearchProjectForm, ResearchUpdateForm, StationForm,
                    StockForm, TicketForm, WeatherForm)
from .models import (Alert, AuditLog, Equipment, Incident, InventoryItem,
                     MaintenanceTicket, Notification, Profile, ResearchProject,
                     ResearchUpdate, Station, StockTransaction, WeatherReading)
from .permissions import can_manage, check_station, require_roles, role, visible_stations
from .services import check_inventory_alert, log_action, notify_station, record_stock, update_alert, refresh_equipment_alerts


def show(request, template, section='', **data):
    return render(request, template, {'section': section, 'is_manager': can_manage(request.user), 'is_admin': role(request.user) == 'ADMIN', **data})


def scoped(request, model, station_path='station'):
    return model.objects.filter(**{f'{station_path}__in': visible_stations(request.user)})


def accessible_project(request, pk):
    if role(request.user) == 'TECHNICIAN':
        raise PermissionDenied('Your role does not access research projects.')
    project = get_object_or_404(scoped(request, ResearchProject), pk=pk)
    if role(request.user) == 'SCIENTIST' and project.lead_id != request.user.pk:
        raise PermissionDenied('You may only access your assigned research projects.')
    return project


def generic_form(request, form, title, section, subtitle='', back='dashboard', submit='Save changes'):
    return show(request, 'shared/form.html', section, form=form, page_title=title,
                subtitle=subtitle, back_url=back, submit_label=submit)


@login_required
def dashboard(request):
    stations = visible_stations(request.user)
    refresh_equipment_alerts(stations)
    station_ids = list(stations.values_list('id', flat=True))
    items = scoped(request, InventoryItem)
    equipment = scoped(request, Equipment)
    tickets = scoped(request, MaintenanceTicket, 'equipment__station')
    incidents = scoped(request, Incident)
    projects = scoped(request, ResearchProject)
    alerts = scoped(request, Alert).filter(active=True)
    low_stock = items.filter(quantity__lte=F('minimum_stock'))
    latest_weather = WeatherReading.objects.filter(station_id__in=station_ids).select_related('station').order_by('-recorded_at')[:3]
    featured_station = stations.first()
    weather_points = []
    if featured_station:
        readings = list(WeatherReading.objects.filter(station=featured_station).order_by('-recorded_at')[:12])
        weather_points = [{'label': r.recorded_at.strftime('%d %b'), 'value': float(r.temperature)} for r in reversed(readings)]
    current_user_role = role(request.user)
    if current_user_role == 'TECHNICIAN':
        tickets = tickets.filter(assigned_to=request.user)
    if current_user_role == 'SCIENTIST':
        projects = projects.filter(lead=request.user)
    return show(request, 'dashboard.html', 'dashboard',
                station_count=stations.count(), staff_count=Profile.objects.filter(station_id__in=station_ids).count(),
                equipment_count=equipment.count(), active_alert_count=alerts.count(),
                critical_incident_count=incidents.filter(status__in=['OPEN', 'ACKNOWLEDGED'], severity__in=['HIGH', 'CRITICAL']).count(),
                low_stock_count=low_stock.count(), tickets_open_count=tickets.exclude(status__in=['CLOSED', 'CANCELLED']).count(),
                research_count=projects.filter(status='ACTIVE').count(),
                stations=stations, alerts=alerts[:5], low_items=low_stock[:5],
                recent_tickets=tickets.select_related('equipment', 'assigned_to').order_by('-created_at')[:6],
                latest_weather=latest_weather, featured_station=featured_station,
                weather_points=weather_points, recent_incidents=incidents.order_by('-created_at')[:4],
                time_now=timezone.now())


@login_required
def profile(request):
    return show(request, 'people/profile.html', 'profile', own_profile=request.user.profile,
                recent_logs=AuditLog.objects.filter(actor=request.user)[:8])


@login_required
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-input'
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Your password has been changed.')
        return redirect('profile')
    return generic_form(request, form, 'Change password', 'profile',
                        'Choose a strong password that you do not reuse elsewhere.', 'profile', 'Update password')


@login_required
def stations_list(request):
    stations = visible_stations(request.user)
    return show(request, 'stations/list.html', 'stations', stations=stations)


@login_required
def station_detail(request, pk):
    station = get_object_or_404(visible_stations(request.user), pk=pk)
    return show(request, 'stations/detail.html', 'stations', station=station,
                staff=Profile.objects.filter(station=station).select_related('user')[:8],
                inventory_count=InventoryItem.objects.filter(station=station).count(),
                equipment_count=Equipment.objects.filter(station=station).count(),
                active_alerts=Alert.objects.filter(station=station, active=True)[:6],
                weather=WeatherReading.objects.filter(station=station).first())


@require_roles('ADMIN')
def station_edit(request, pk):
    station = get_object_or_404(Station, pk=pk)
    form = StationForm(request.POST or None, instance=station)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        log_action(request.user, 'UPDATE_STATION', obj)
        messages.success(request, 'Station information updated.')
        return redirect('station_detail', pk=obj.pk)
    return generic_form(request, form, 'Edit station', 'stations', back='stations_list')


@login_required
def people_list(request):
    if not can_manage(request.user):
        raise PermissionDenied()
    users = User.objects.select_related('profile', 'profile__station').order_by('username')
    if role(request.user) != 'ADMIN':
        users = users.filter(profile__station__in=visible_stations(request.user))
    q = request.GET.get('q', '').strip()
    if q:
        users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    return show(request, 'people/list.html', 'people', users=users[:150], q=q)


@require_roles('ADMIN')
def user_create(request):
    form = CreateUserForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        log_action(request.user, 'CREATE_USER', user, user.profile.get_role_display())
        messages.success(request, f'Account {user.username} was created.')
        return redirect('people_list')
    return generic_form(request, form, 'Create user account', 'people',
                        'Assign a role and station. Never share passwords publicly.', 'people_list', 'Create account')


@require_roles('ADMIN')
def user_edit(request, pk):
    user = get_object_or_404(User.objects.select_related('profile'), pk=pk)
    if user.is_superuser:
        raise PermissionDenied('Superuser accounts must be managed via the secured administration interface.')
    form = EditUserForm(request.POST or None, instance=user)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        log_action(request.user, 'UPDATE_USER', obj, f'Role: {obj.profile.role}; Active: {obj.is_active}')
        messages.success(request, 'User account updated.')
        return redirect('people_list')
    return generic_form(request, form, f'Edit account: {user.username}', 'people',
                        'Update station assignment, role and active status.', 'people_list')


@login_required
def inventory_list(request):
    items = scoped(request, InventoryItem).select_related('station')
    q = request.GET.get('q', '').strip()
    if q:
        items = items.filter(Q(name__icontains=q) | Q(category__icontains=q) | Q(station__name__icontains=q))
    if request.GET.get('low') == '1':
        items = items.filter(quantity__lte=F('minimum_stock'))
    return show(request, 'inventory/list.html', 'inventory', items=items[:200], q=q,
                low_only=request.GET.get('low') == '1', total=items.count(), low_count=scoped(request, InventoryItem).filter(quantity__lte=F('minimum_stock')).count())


@require_roles('ADMIN', 'MANAGER')
def inventory_create(request):
    form = InventoryForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            opening_stock = item.quantity
            item.quantity = Decimal('0')
            item.save()
            if opening_stock > 0:
                record_stock(item.pk, 'IN', opening_stock, request.user, 'Opening balance')
            else:
                check_inventory_alert(item)
            log_action(request.user, 'CREATE_INVENTORY_ITEM', item)
        messages.success(request, 'Inventory item added successfully.')
        return redirect('inventory_detail', pk=item.pk)
    return generic_form(request, form, 'Add inventory item', 'inventory',
                        'The opening quantity will be recorded as an auditable stock receipt.', 'inventory_list', 'Add item')


@require_roles('ADMIN', 'MANAGER')
def inventory_edit(request, pk):
    item = get_object_or_404(scoped(request, InventoryItem), pk=pk)
    form = InventoryForm(request.POST or None, instance=item, stations=visible_stations(request.user))
    form.fields.pop('quantity', None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        check_inventory_alert(obj)
        log_action(request.user, 'UPDATE_INVENTORY_ITEM', obj)
        messages.success(request, 'Item details updated.')
        return redirect('inventory_detail', pk=obj.pk)
    return generic_form(request, form, 'Edit inventory item', 'inventory',
                        'Use stock transactions to change quantity.', 'inventory_list')


@login_required
def inventory_detail(request, pk):
    item = get_object_or_404(scoped(request, InventoryItem).select_related('station'), pk=pk)
    return show(request, 'inventory/detail.html', 'inventory', item=item,
                entries=item.transactions.select_related('recorded_by')[:30])


@require_roles('ADMIN', 'MANAGER')
def stock_add(request, pk):
    item = get_object_or_404(scoped(request, InventoryItem), pk=pk)
    form = StockForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            record_stock(item.pk, form.cleaned_data['action'], form.cleaned_data['quantity'], request.user, form.cleaned_data['notes'])
        except ValidationError as ex:
            form.add_error('quantity', ex)
        else:
            messages.success(request, 'Stock transaction recorded.')
            return redirect('inventory_detail', pk=item.pk)
    return generic_form(request, form, f'Stock transaction: {item.name}', 'inventory',
                        f'Current balance: {item.quantity} {item.unit}', 'inventory_list', 'Record transaction')


@login_required
def equipment_list(request):
    assets = scoped(request, Equipment).select_related('station').order_by('station__name', 'name')
    q = request.GET.get('q', '').strip()
    if q:
        assets = assets.filter(Q(name__icontains=q) | Q(asset_code__icontains=q))
    status = request.GET.get('status', '')
    if status in dict(Equipment.STATUS):
        assets = assets.filter(status=status)
    return show(request, 'equipment/list.html', 'equipment', assets=assets[:200], q=q, selected_status=status,
                status_choices=Equipment.STATUS)


@require_roles('ADMIN', 'MANAGER')
def equipment_create(request):
    form = EquipmentForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        asset = form.save()
        refresh_equipment_alerts(Station.objects.filter(pk=asset.station_id))
        log_action(request.user, 'CREATE_EQUIPMENT', asset)
        messages.success(request, 'Equipment added to registry.')
        return redirect('equipment_detail', pk=asset.pk)
    return generic_form(request, form, 'Register equipment', 'equipment', back='equipment_list', submit='Register equipment')


@require_roles('ADMIN', 'MANAGER')
def equipment_edit(request, pk):
    asset = get_object_or_404(scoped(request, Equipment), pk=pk)
    form = EquipmentForm(request.POST or None, instance=asset, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        refresh_equipment_alerts(Station.objects.filter(pk=obj.station_id))
        log_action(request.user, 'UPDATE_EQUIPMENT', obj)
        messages.success(request, 'Equipment updated.')
        return redirect('equipment_detail', pk=obj.pk)
    return generic_form(request, form, 'Edit equipment', 'equipment', back='equipment_list')


@login_required
def equipment_detail(request, pk):
    asset = get_object_or_404(scoped(request, Equipment).select_related('station'), pk=pk)
    return show(request, 'equipment/detail.html', 'equipment', asset=asset, tickets=asset.tickets.select_related('assigned_to')[:12])


@login_required
def tickets_list(request):
    tickets = scoped(request, MaintenanceTicket, 'equipment__station').select_related('equipment', 'equipment__station', 'assigned_to')
    if role(request.user) == 'TECHNICIAN':
        tickets = tickets.filter(Q(assigned_to=request.user) | Q(reported_by=request.user))
    elif role(request.user) == 'SCIENTIST':
        tickets = tickets.filter(reported_by=request.user)
    q = request.GET.get('q', '').strip()
    if q:
        tickets = tickets.filter(Q(title__icontains=q) | Q(equipment__name__icontains=q))
    return show(request, 'tickets/list.html', 'tickets', tickets=tickets.order_by('-created_at')[:200], q=q)


@require_roles('ADMIN', 'MANAGER', 'TECHNICIAN')
def ticket_create(request):
    form = TicketForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'GET' and request.GET.get('equipment'):
        asset = Equipment.objects.filter(pk=request.GET['equipment'], station__in=visible_stations(request.user)).first()
        if asset:
            form.fields['equipment'].initial = asset
    if request.method == 'POST' and form.is_valid():
        ticket = form.save(commit=False)
        ticket.reported_by = request.user
        ticket.save()
        log_action(request.user, 'CREATE_TICKET', ticket)
        notify_station(ticket.station, 'New maintenance ticket', ticket.title, reverse('ticket_detail', args=[ticket.pk]))
        if ticket.priority == 'CRITICAL':
            update_alert(ticket.station, f'ticket:{ticket.pk}', f'Critical maintenance: {ticket.title}',
                         ticket.description[:200], 'CRITICAL', True, reverse('ticket_detail', args=[ticket.pk]))
        messages.success(request, 'Maintenance ticket created.')
        return redirect('ticket_detail', pk=ticket.pk)
    return generic_form(request, form, 'Report equipment fault', 'tickets', back='tickets_list', submit='Create ticket')


@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(scoped(request, MaintenanceTicket, 'equipment__station').select_related('equipment', 'reported_by', 'assigned_to'), pk=pk)
    if role(request.user) == 'TECHNICIAN' and ticket.assigned_to_id != request.user.pk and ticket.reported_by_id != request.user.pk:
        raise PermissionDenied()
    if role(request.user) == 'SCIENTIST' and ticket.reported_by_id != request.user.pk:
        raise PermissionDenied()
    techs = User.objects.filter(is_active=True, profile__role='TECHNICIAN', profile__station=ticket.station).order_by('username')
    return show(request, 'tickets/detail.html', 'tickets', ticket=ticket, techs=techs,
                assigned_tech=ticket.assigned_to_id == request.user.pk)


@require_POST
@require_roles('ADMIN', 'MANAGER', 'TECHNICIAN')
@transaction.atomic
def ticket_action(request, pk):
    ticket = get_object_or_404(scoped(request, MaintenanceTicket, 'equipment__station').select_for_update(), pk=pk)
    action = request.POST.get('action')
    manager = can_manage(request.user)
    assigned = ticket.assigned_to_id == request.user.pk
    if action == 'assign' and manager and ticket.status in ('OPEN', 'ASSIGNED'):
        tech = get_object_or_404(User, pk=request.POST.get('technician'), is_active=True,
                                 profile__role='TECHNICIAN', profile__station=ticket.station)
        ticket.assigned_to = tech
        ticket.status = 'ASSIGNED'
        Notification.objects.create(recipient=tech, title='New maintenance assignment', message=ticket.title,
                                    url=reverse('ticket_detail', args=[ticket.pk]))
    elif action == 'start' and (manager or assigned) and ticket.status == 'ASSIGNED':
        ticket.status = 'IN_PROGRESS'
    elif action == 'review' and (manager or assigned) and ticket.status == 'IN_PROGRESS':
        ticket.status = 'REVIEW'
    elif action == 'close' and manager and ticket.status == 'REVIEW':
        resolution = request.POST.get('resolution', '').strip()
        if not resolution:
            messages.error(request, 'Add resolution notes before closing a ticket.')
            return redirect('ticket_detail', pk=pk)
        ticket.resolution = resolution[:2000]
        ticket.status = 'CLOSED'
        ticket.closed_at = timezone.now()
        update_alert(ticket.station, f'ticket:{ticket.pk}', f'Critical maintenance: {ticket.title}',
                     ticket.description[:200], 'CRITICAL', False, reverse('ticket_detail', args=[ticket.pk]))
    elif action == 'reopen' and manager and ticket.status == 'REVIEW':
        ticket.status = 'IN_PROGRESS'
    elif action == 'cancel' and manager and ticket.status in ('OPEN', 'ASSIGNED', 'IN_PROGRESS'):
        ticket.status = 'CANCELLED'
        update_alert(ticket.station, f'ticket:{ticket.pk}', f'Critical maintenance: {ticket.title}',
                     ticket.description[:200], 'CRITICAL', False, reverse('ticket_detail', args=[ticket.pk]))
    else:
        raise PermissionDenied('Invalid ticket transition or insufficient permissions.')
    ticket.save()
    log_action(request.user, f'TICKET_{action.upper()}', ticket)
    messages.success(request, 'Ticket status updated.')
    return redirect('ticket_detail', pk=pk)


@login_required
def research_list(request):
    projects = scoped(request, ResearchProject).select_related('station', 'lead')
    if role(request.user) == 'SCIENTIST':
        projects = projects.filter(lead=request.user)
    elif role(request.user) == 'TECHNICIAN':
        projects = projects.none()
    q = request.GET.get('q', '').strip()
    if q:
        projects = projects.filter(Q(title__icontains=q) | Q(field__icontains=q))
    return show(request, 'research/list.html', 'research', projects=projects.order_by('-created_at')[:150], q=q)


@require_roles('ADMIN', 'MANAGER')
def research_create(request):
    form = ResearchProjectForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        project = form.save()
        log_action(request.user, 'CREATE_RESEARCH', project)
        if project.lead:
            Notification.objects.create(recipient=project.lead, title='Research project assigned', message=project.title,
                                        url=reverse('research_detail', args=[project.pk]))
        messages.success(request, 'Research project created.')
        return redirect('research_detail', pk=project.pk)
    return generic_form(request, form, 'New research project', 'research', back='research_list', submit='Create project')


@login_required
def research_detail(request, pk):
    project = accessible_project(request, pk)
    return show(request, 'research/detail.html', 'research', project=project, updates=project.updates.select_related('author')[:30])


@require_roles('ADMIN', 'MANAGER', 'SCIENTIST')
def research_update(request, pk):
    project = accessible_project(request, pk)
    form = ResearchUpdateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        update = form.save(commit=False)
        update.project = project
        update.author = request.user
        update.save()
        log_action(request.user, 'RESEARCH_UPDATE', update, project.title)
        messages.success(request, 'Research progress saved.')
        return redirect('research_detail', pk=pk)
    return generic_form(request, form, f'Progress update: {project.title}', 'research', back='research_list', submit='Publish update')


@login_required
def incidents_list(request):
    incidents = scoped(request, Incident).select_related('station', 'reported_by').order_by('-created_at')
    q = request.GET.get('q', '').strip()
    if q:
        incidents = incidents.filter(Q(title__icontains=q) | Q(category__icontains=q))
    return show(request, 'incidents/list.html', 'incidents', incidents=incidents[:180], q=q)


@login_required
def incident_create(request):
    form = IncidentForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        incident = form.save(commit=False)
        incident.reported_by = request.user
        incident.save()
        log_action(request.user, 'REPORT_INCIDENT', incident)
        notify_station(incident.station, f'New incident: {incident.get_severity_display()}',
                       incident.title, reverse('incident_detail', args=[incident.pk]))
        if incident.severity in ('HIGH', 'CRITICAL'):
            update_alert(incident.station, f'incident:{incident.pk}', f'{incident.get_severity_display()} incident: {incident.title}',
                         incident.description[:200], 'CRITICAL', True, reverse('incident_detail', args=[incident.pk]))
        messages.success(request, 'Incident recorded and station management notified.')
        return redirect('incident_detail', pk=incident.pk)
    return generic_form(request, form, 'Report incident', 'incidents',
                        'For recordkeeping only. Use established emergency channels for urgent situations.', 'incidents_list', 'Submit incident')


@login_required
def incident_detail(request, pk):
    incident = get_object_or_404(scoped(request, Incident).select_related('station', 'reported_by'), pk=pk)
    return show(request, 'incidents/detail.html', 'incidents', incident=incident)


@require_POST
@require_roles('ADMIN', 'MANAGER')
def incident_action(request, pk):
    incident = get_object_or_404(scoped(request, Incident), pk=pk)
    action = request.POST.get('action')
    if action == 'acknowledge' and incident.status == 'OPEN':
        incident.status = 'ACKNOWLEDGED'
    elif action == 'resolve' and incident.status in ('OPEN', 'ACKNOWLEDGED'):
        notes = request.POST.get('notes', '').strip()
        if not notes:
            messages.error(request, 'Please describe the resolution.')
            return redirect('incident_detail', pk=pk)
        incident.status = 'RESOLVED'
        incident.resolution_notes = notes[:2000]
        incident.resolved_at = timezone.now()
        update_alert(incident.station, f'incident:{incident.pk}', f'Incident: {incident.title}',
                     incident.description[:200], 'CRITICAL', False, reverse('incident_detail', args=[incident.pk]))
    else:
        raise PermissionDenied('Invalid incident action.')
    incident.save()
    log_action(request.user, f'INCIDENT_{action.upper()}', incident)
    messages.success(request, 'Incident updated.')
    return redirect('incident_detail', pk=pk)


@login_required
def weather_list(request):
    stations = visible_stations(request.user)
    station_id = request.GET.get('station')
    station = stations.filter(pk=station_id).first() if station_id and station_id.isdigit() else stations.first()
    readings = WeatherReading.objects.filter(station=station) if station else WeatherReading.objects.none()
    recent = list(readings[:20])
    points = [{'label': r.recorded_at.strftime('%d %b'), 'value': float(r.temperature)} for r in reversed(recent)]
    return show(request, 'weather/list.html', 'weather', stations=stations, selected_station=station,
                latest=recent[0] if recent else None, readings=recent, weather_points=points)


@require_roles('ADMIN', 'MANAGER')
def weather_create(request):
    form = WeatherForm(request.POST or None, stations=visible_stations(request.user))
    if request.method == 'POST' and form.is_valid():
        reading = form.save(commit=False)
        reading.source = 'MANUAL'
        reading.save()
        log_action(request.user, 'WEATHER_READING', reading)
        messages.success(request, 'Weather observation recorded.')
        return redirect('weather_list')
    return generic_form(request, form, 'Add weather observation', 'weather',
                        'These are manually entered readings, not verified live instrument data.', 'weather_list', 'Save reading')


@login_required
def notifications_list(request):
    alerts = Notification.objects.filter(recipient=request.user)[:100]
    return show(request, 'notifications/list.html', 'notifications', notifications=alerts)


@login_required
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=['is_read'])
    return redirect('notifications_list')


@login_required
def reports(request):
    if not can_manage(request.user):
        raise PermissionDenied()
    stations = visible_stations(request.user)
    item_qs = scoped(request, InventoryItem)
    ticket_qs = scoped(request, MaintenanceTicket, 'equipment__station')
    incident_qs = scoped(request, Incident)
    equipment_qs = scoped(request, Equipment)
    stock = list(item_qs.filter(category='FUEL').select_related('station'))
    fuel = []
    for item in stock:
        latest = list(item.transactions.filter(action='OUT').order_by('-created_at')[:15])
        if latest:
            total = sum((t.quantity for t in latest), Decimal('0'))
            days = len(set(t.created_at.date() for t in latest))
            average = total / days if days else Decimal('0')
            estimate = round(float(item.quantity / average), 1) if average else None
        else:
            average, estimate = Decimal('0'), None
        fuel.append({'item': item, 'avg': average, 'days': estimate})
    return show(request, 'reports/index.html', 'reports', stations=stations,
                stats={'assets': equipment_qs.count(), 'tickets': ticket_qs.exclude(status__in=['CLOSED', 'CANCELLED']).count(),
                       'incidents': incident_qs.exclude(status='RESOLVED').count(), 'items': item_qs.count()},
                fuel=fuel, transactions=scoped(request, StockTransaction, 'item__station').select_related('item')[:10],
                logs=AuditLog.objects.filter(actor__profile__station__in=stations).select_related('actor')[:12] if role(request.user) != 'ADMIN' else AuditLog.objects.select_related('actor')[:12])


def csv_value(value):
    if value is None:
        return ''
    s = str(value)
    if s.startswith(('=', '+', '-', '@')):
        return "'" + s
    return s


@require_roles('ADMIN', 'MANAGER')
def report_export(request, kind):
    if kind not in ('inventory', 'equipment', 'tickets', 'incidents', 'research'):
        raise Http404()
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="polar_desk_{kind}.csv"'
    writer = csv.writer(response)
    if kind == 'inventory':
        writer.writerow(['Station', 'Item', 'Category', 'Quantity', 'Unit', 'Minimum stock'])
        rows = [[x.station.name, x.name, x.get_category_display(), x.quantity, x.unit, x.minimum_stock]
                for x in scoped(request, InventoryItem).select_related('station')]
    elif kind == 'equipment':
        writer.writerow(['Station', 'Asset code', 'Name', 'Category', 'Status'])
        rows = [[x.station.name, x.asset_code, x.name, x.get_category_display(), x.get_status_display()]
                for x in scoped(request, Equipment).select_related('station')]
    elif kind == 'tickets':
        writer.writerow(['Station', 'Equipment', 'Ticket', 'Priority', 'Status', 'Created'])
        rows = [[x.equipment.station.name, x.equipment.name, x.title, x.priority, x.get_status_display(), x.created_at.isoformat()]
                for x in scoped(request, MaintenanceTicket, 'equipment__station').select_related('equipment__station')]
    elif kind == 'incidents':
        writer.writerow(['Station', 'Title', 'Severity', 'Status', 'Created'])
        rows = [[x.station.name, x.title, x.severity, x.status, x.created_at.isoformat()]
                for x in scoped(request, Incident).select_related('station')]
    else:
        writer.writerow(['Station', 'Project', 'Field', 'Lead', 'Status'])
        rows = [[x.station.name, x.title, x.get_field_display(), x.lead.username if x.lead else '', x.get_status_display()]
                for x in scoped(request, ResearchProject).select_related('station', 'lead')]
    for row in rows:
        writer.writerow([csv_value(value) for value in row])
    return response
