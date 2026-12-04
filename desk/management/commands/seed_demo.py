from datetime import timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from desk.models import (Equipment, Incident, InventoryItem, MaintenanceTicket,
                         Notification, Profile, ResearchProject, ResearchUpdate,
                         Station, WeatherReading)
from desk.services import check_inventory_alert, log_action, record_stock, update_alert


class Command(BaseCommand):
    help = 'Seed two stations, seven demo accounts and realistic simulated operational data.'

    def add_arguments(self, parser):
        parser.add_argument('--password', default='Demo@12345', help='Demo password for newly created users')

    @transaction.atomic
    def handle(self, *args, **options):
        password = options['password']
        bharati, _ = Station.objects.get_or_create(code='BHARATI', defaults={
            'name': 'Bharati', 'region': 'Larsemann Hills',
            'description': 'Indian Antarctic research station supporting atmospheric, geological and ocean-related scientific work.',
            'latitude': Decimal('-69.4000'), 'longitude': Decimal('76.1800'), 'capacity': 47,
        })
        maitri, _ = Station.objects.get_or_create(code='MAITRI', defaults={
            'name': 'Maitri', 'region': 'Schirmacher Oasis',
            'description': 'Indian Antarctic research station supporting long-term scientific expeditions and field operations.',
            'latitude': Decimal('-70.7500'), 'longitude': Decimal('11.7300'), 'capacity': 45,
        })
        def make_user(username, first, last, role, station=None, designation=''):
            user, created = User.objects.get_or_create(username=username, defaults={
                'first_name': first, 'last_name': last, 'email': f'{username}@example.invalid',
                'is_staff': role == 'ADMIN', 'is_superuser': role == 'ADMIN',
            })
            if created:
                user.set_password(password)
                user.save()
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = role
            profile.station = station
            profile.designation = designation
            profile.save()
            return user
        admin = make_user('admin', 'Central', 'Admin', 'ADMIN', designation='Polar operations administrator')
        manager_b = make_user('manager_bharati', 'Ananya', 'Mehta', 'MANAGER', bharati, 'Station Manager')
        manager_m = make_user('manager_maitri', 'Rohan', 'Nair', 'MANAGER', maitri, 'Station Manager')
        scientist_b = make_user('scientist_bharati', 'Ishita', 'Rao', 'SCIENTIST', bharati, 'Climate Researcher')
        scientist_m = make_user('scientist_maitri', 'Arjun', 'Menon', 'SCIENTIST', maitri, 'Atmospheric Researcher')
        tech_b = make_user('tech_bharati', 'Kabir', 'Joshi', 'TECHNICIAN', bharati, 'Power Systems Technician')
        tech_m = make_user('tech_maitri', 'Neha', 'Singh', 'TECHNICIAN', maitri, 'Mechanical Technician')

        supplies = [
            (bharati, 'Diesel Fuel', 'FUEL', 'litres', '2400', '1200'),
            (bharati, 'Dry Food Rations', 'FOOD', 'boxes', '88', '40'),
            (bharati, 'First Aid Kits', 'MEDICAL', 'kits', '12', '15'),
            (bharati, 'Research Reagents', 'LAB', 'packs', '45', '25'),
            (bharati, 'Emergency Batteries', 'GENERAL', 'units', '27', '12'),
            (maitri, 'Diesel Fuel', 'FUEL', 'litres', '1850', '1000'),
            (maitri, 'Dry Food Rations', 'FOOD', 'boxes', '115', '45'),
            (maitri, 'Medical Supplies', 'MEDICAL', 'boxes', '19', '12'),
            (maitri, 'Lab Sample Containers', 'LAB', 'units', '77', '35'),
        ]
        for station, name, category, unit, quantity, minimum in supplies:
            item, created = InventoryItem.objects.get_or_create(station=station, name=name, defaults={
                'category': category, 'unit': unit, 'quantity': Decimal('0'), 'minimum_stock': Decimal(minimum),
            })
            if created:
                recorder = manager_b if station == bharati else manager_m
                record_stock(item.pk, 'IN', Decimal(quantity), recorder, 'Opening station stock (simulated)')
                if category == 'FUEL':
                    for index in range(7):
                        entry = record_stock(item.pk, 'OUT', Decimal('85' if station == bharati else '60'), recorder,
                                             f'Simulated consumption entry {index + 1}')
                        entry.created_at = timezone.now() - timedelta(days=6 - index)
                        entry.save(update_fields=['created_at'])
                check_inventory_alert(item)

        equipment_data = [
            (bharati, 'Main Diesel Generator', 'BH-POW-001', 'POWER', 'SERVICE'),
            (bharati, 'Heating and Ventilation Unit', 'BH-HTG-002', 'HEATING', 'WORKING'),
            (bharati, 'Satellite Communication Terminal', 'BH-COM-003', 'COMMUNICATION', 'WORKING'),
            (bharati, 'Ice Core Analyzer', 'BH-SCI-004', 'SCIENCE', 'WORKING'),
            (maitri, 'Backup Generator', 'MT-POW-001', 'POWER', 'WORKING'),
            (maitri, 'Water Purification Unit', 'MT-OTH-002', 'OTHER', 'SERVICE'),
            (maitri, 'Meteorological Workstation', 'MT-SCI-003', 'SCIENCE', 'WORKING'),
        ]
        assets = {}
        for station, name, code, category, status in equipment_data:
            asset, _ = Equipment.objects.get_or_create(asset_code=code, defaults={
                'station': station, 'name': name, 'category': category, 'status': status,
                'last_serviced': timezone.localdate() - timedelta(days=58),
                'next_service': timezone.localdate() + timedelta(days=30),
            })
            assets[code] = asset

        ticket, created = MaintenanceTicket.objects.get_or_create(
            equipment=assets['BH-POW-001'], title='Generator output fluctuations',
            defaults={'description': 'Simulated power output instability observed during evening checks.',
                      'priority': 'CRITICAL', 'status': 'ASSIGNED', 'reported_by': tech_b, 'assigned_to': tech_b},
        )
        if created:
            update_alert(bharati, f'ticket:{ticket.pk}', 'Critical maintenance: Generator output fluctuations',
                         'A critical generator maintenance ticket needs attention.', 'CRITICAL', True, f'/tickets/{ticket.pk}/')
        MaintenanceTicket.objects.get_or_create(
            equipment=assets['MT-OTH-002'], title='Water filter pressure check',
            defaults={'description': 'Inspect pressure differential and replace cartridge if needed.',
                      'priority': 'MEDIUM', 'status': 'IN_PROGRESS', 'reported_by': tech_m, 'assigned_to': tech_m},
        )

        project1, created = ResearchProject.objects.get_or_create(
            station=bharati, title='Coastal ice dynamics survey',
            defaults={'field': 'CLIMATE', 'lead': scientist_b,
                      'description': 'Track changes in coastal ice geometry using repeat survey observations and archived datasets.',
                      'start_date': timezone.localdate() - timedelta(days=40), 'status': 'ACTIVE'},
        )
        if created:
            ResearchUpdate.objects.create(project=project1, author=scientist_b, progress=42,
                                          notes='Demo update: initial analysis completed and sample observations indexed.')
        project2, created = ResearchProject.objects.get_or_create(
            station=maitri, title='Upper-atmosphere observation program',
            defaults={'field': 'ATMOSPHERE', 'lead': scientist_m,
                      'description': 'Consolidate atmospheric observation series and produce a seasonal research summary.',
                      'start_date': timezone.localdate() - timedelta(days=28), 'status': 'ACTIVE'},
        )
        if created:
            ResearchUpdate.objects.create(project=project2, author=scientist_m, progress=31,
                                          notes='Demo update: the first observation batch has been quality checked.')

        incident, created = Incident.objects.get_or_create(
            station=bharati, title='Minor coolant leak near utility room',
            defaults={'category': 'SAFETY', 'severity': 'HIGH', 'status': 'ACKNOWLEDGED',
                      'description': 'Simulated incident: a small coolant leak was observed during routine checks.',
                      'reported_by': scientist_b},
        )
        if created:
            update_alert(bharati, f'incident:{incident.pk}', f'High incident: {incident.title}',
                         incident.description, 'CRITICAL', True, f'/incidents/{incident.pk}/')

        conditions = ['Clear', 'Partly cloudy', 'Snow showers', 'Cloudy']
        for station, base_temp in [(bharati, -14), (maitri, -20)]:
            if not WeatherReading.objects.filter(station=station).exists():
                readings = []
                for day in range(20, -1, -1):
                    readings.append(WeatherReading(
                        station=station, temperature=Decimal(str(base_temp + (day % 5) * 1.4 - (day % 3))),
                        wind_speed=Decimal(str(12 + (day * 7) % 31)), humidity=58 + (day * 3) % 35,
                        condition=conditions[day % 4], source='SIMULATED',
                        recorded_at=timezone.now() - timedelta(days=day),
                    ))
                WeatherReading.objects.bulk_create(readings)

        if not Notification.objects.filter(recipient=scientist_b, title='Welcome to Polar Desk').exists():
            Notification.objects.create(recipient=scientist_b, title='Welcome to Polar Desk',
                                        message='Your research workspace is ready.', url=f'/research/{project1.pk}/')
        self.stdout.write(self.style.SUCCESS('Polar Desk demo data is ready.'))
        self.stdout.write('Demo accounts: admin, manager_bharati, manager_maitri, scientist_bharati, scientist_maitri, tech_bharati, tech_maitri')
        self.stdout.write('Password for NEW demo accounts: ' + password)
