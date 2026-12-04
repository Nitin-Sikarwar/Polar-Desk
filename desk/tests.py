from decimal import Decimal
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from .models import Alert, Equipment, Incident, InventoryItem, MaintenanceTicket, Profile, Station, StockTransaction
from .services import record_stock


class PolarDeskTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.bharati = Station.objects.create(code='BH', name='Bharati', region='Antarctica')
        cls.maitri = Station.objects.create(code='MT', name='Maitri', region='Antarctica')
        def create(username, role, station):
            user = User.objects.create_user(username=username, password='TestStrong123!')
            user.profile.role = role
            user.profile.station = station
            user.profile.save()
            return user
        cls.admin_user = create('admin1', 'ADMIN', None)
        cls.manager = create('manager1', 'MANAGER', cls.bharati)
        cls.other_manager = create('manager2', 'MANAGER', cls.maitri)
        cls.scientist = create('scientist1', 'SCIENTIST', cls.bharati)
        cls.technician = create('tech1', 'TECHNICIAN', cls.bharati)
        cls.item = InventoryItem.objects.create(station=cls.bharati, name='Diesel', category='FUEL', unit='litres', quantity=Decimal('100'), minimum_stock=Decimal('50'))
        cls.other_item = InventoryItem.objects.create(station=cls.maitri, name='Medical Kits', category='MEDICAL', unit='units', quantity=Decimal('10'), minimum_stock=Decimal('5'))
        cls.asset = Equipment.objects.create(station=cls.bharati, asset_code='BH-01', name='Generator', category='POWER')

    def test_login_required(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_scoped_inventory(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse('inventory_list'))
        self.assertContains(response, 'Diesel')
        self.assertNotContains(response, 'Medical Kits')
        self.assertEqual(self.client.get(reverse('inventory_detail', args=[self.other_item.pk])).status_code, 404)

    def test_staff_cannot_create_stock_transaction(self):
        self.client.force_login(self.scientist)
        response = self.client.post(reverse('stock_add', args=[self.item.pk]), {'action': 'OUT', 'quantity': 10})
        self.assertEqual(response.status_code, 403)

    def test_stock_transfer_atomic_and_auditable(self):
        record_stock(self.item.pk, 'OUT', 55, self.manager, 'Test consumption')
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, Decimal('45'))
        self.assertEqual(StockTransaction.objects.count(), 1)
        self.assertTrue(Alert.objects.filter(key=f'inventory:{self.item.pk}', active=True).exists())
        with self.assertRaises(ValidationError):
            record_stock(self.item.pk, 'OUT', 500, self.manager)
        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, Decimal('45'))
        record_stock(self.item.pk, 'IN', 60, self.manager)
        self.assertFalse(Alert.objects.get(key=f'inventory:{self.item.pk}').active)

    def test_inventory_create_cannot_choose_other_station(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('inventory_create'), {
            'station': self.maitri.pk, 'name': 'Forbidden Item', 'category': 'FOOD',
            'unit': 'boxes', 'quantity': 10, 'minimum_stock': 2,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(InventoryItem.objects.filter(name='Forbidden Item').exists())

    def test_ticket_transition_permissions(self):
        ticket = MaintenanceTicket.objects.create(equipment=self.asset, title='Repair', description='Check output',
            reported_by=self.manager, assigned_to=self.technician, status='ASSIGNED')
        self.client.force_login(self.technician)
        response = self.client.post(reverse('ticket_action', args=[ticket.pk]), {'action': 'start'})
        self.assertEqual(response.status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'IN_PROGRESS')
        response = self.client.post(reverse('ticket_action', args=[ticket.pk]), {'action': 'close', 'resolution': 'Fixed'})
        self.assertEqual(response.status_code, 403)
        self.client.post(reverse('ticket_action', args=[ticket.pk]), {'action': 'review'})
        self.client.force_login(self.manager)
        self.client.post(reverse('ticket_action', args=[ticket.pk]), {'action': 'close', 'resolution': 'Verified repair'})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'CLOSED')

    def test_incident_station_isolation(self):
        incident = Incident.objects.create(station=self.maitri, title='Safety review', category='SAFETY',
                                            severity='HIGH', description='Test case', reported_by=self.other_manager)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse('incident_detail', args=[incident.pk])).status_code, 404)

    def test_reports_restricted(self):
        self.client.force_login(self.scientist)
        self.assertEqual(self.client.get(reverse('reports')).status_code, 403)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse('report_export', args=['inventory'])).status_code, 200)
