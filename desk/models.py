from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Station(models.Model):
    STATUS = [('ACTIVE', 'Operational'), ('MAINTENANCE', 'Limited operations'), ('INACTIVE', 'Inactive')]
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    region = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    longitude = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    capacity = models.PositiveIntegerField(default=40)
    status = models.CharField(max_length=20, choices=STATUS, default='ACTIVE')

    def __str__(self):
        return self.name


class Profile(models.Model):
    ROLES = [('ADMIN', 'Central Administrator'), ('MANAGER', 'Station Manager'), ('SCIENTIST', 'Scientist'), ('TECHNICIAN', 'Technician')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=12, choices=ROLES, default='SCIENTIST')
    station = models.ForeignKey(Station, on_delete=models.PROTECT, null=True, blank=True, related_name='staff')
    designation = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)

    def __str__(self):
        return f'{self.user.username} ({self.get_role_display()})'


class InventoryItem(models.Model):
    CATEGORY = [('FUEL', 'Fuel'), ('FOOD', 'Food'), ('MEDICAL', 'Medical'), ('LAB', 'Laboratory'), ('GENERAL', 'General')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='inventory_items')
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=16, choices=CATEGORY, default='GENERAL')
    unit = models.CharField(max_length=30, default='units')
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    minimum_stock = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['station__name', 'name']
        constraints = [
            models.UniqueConstraint(fields=['station', 'name'], name='unique_inventory_item_per_station'),
            models.CheckConstraint(condition=Q(quantity__gte=0), name='stock_nonnegative'),
            models.CheckConstraint(condition=Q(minimum_stock__gte=0), name='minimum_stock_nonnegative'),
        ]

    @property
    def is_low(self):
        return self.quantity <= self.minimum_stock

    def __str__(self):
        return f'{self.name} — {self.station.name}'


class StockTransaction(models.Model):
    ACTION = [('IN', 'Stock received'), ('OUT', 'Stock consumed')]
    item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name='transactions')
    action = models.CharField(max_length=3, choices=ACTION)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    notes = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at', '-pk']
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name='stock_transaction_positive')]


class Equipment(models.Model):
    CATEGORY = [('POWER', 'Power & Energy'), ('HEATING', 'Heating'), ('COMMUNICATION', 'Communication'), ('SCIENCE', 'Scientific'), ('OTHER', 'Other')]
    STATUS = [('WORKING', 'Operational'), ('SERVICE', 'Needs Service'), ('DOWN', 'Out of Order')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='equipment')
    name = models.CharField(max_length=150)
    asset_code = models.CharField(max_length=35, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY)
    status = models.CharField(max_length=12, choices=STATUS, default='WORKING')
    serial_number = models.CharField(max_length=80, blank=True)
    last_serviced = models.DateField(null=True, blank=True)
    next_service = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.asset_code} — {self.name}'


class MaintenanceTicket(models.Model):
    PRIORITY = [('LOW', 'Low'), ('MEDIUM', 'Medium'), ('HIGH', 'High'), ('CRITICAL', 'Critical')]
    STATUS = [('OPEN', 'Open'), ('ASSIGNED', 'Assigned'), ('IN_PROGRESS', 'In Progress'), ('REVIEW', 'Ready for Verification'), ('CLOSED', 'Closed'), ('CANCELLED', 'Cancelled')]
    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT, related_name='tickets')
    title = models.CharField(max_length=160)
    description = models.TextField()
    priority = models.CharField(max_length=12, choices=PRIORITY, default='MEDIUM')
    status = models.CharField(max_length=20, choices=STATUS, default='OPEN')
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='reported_tickets')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='assigned_tickets', null=True, blank=True)
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    @property
    def station(self):
        return self.equipment.station

    def __str__(self):
        return self.title


class ResearchProject(models.Model):
    FIELD = [('CLIMATE', 'Climate'), ('OCEAN', 'Ocean Sciences'), ('ATMOSPHERE', 'Atmosphere'), ('GEOLOGY', 'Geology'), ('BIOLOGY', 'Biology'), ('OTHER', 'Other')]
    STATUS = [('PLANNED', 'Planned'), ('ACTIVE', 'Active'), ('COMPLETED', 'Completed')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='projects')
    title = models.CharField(max_length=200)
    field = models.CharField(max_length=20, choices=FIELD, default='OTHER')
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='led_projects', null=True, blank=True)
    description = models.TextField()
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=15, choices=STATUS, default='PLANNED')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class ResearchUpdate(models.Model):
    project = models.ForeignKey(ResearchProject, on_delete=models.CASCADE, related_name='updates')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    progress = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    notes = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class WeatherReading(models.Model):
    SOURCE = [('SIMULATED', 'Simulated demo data'), ('MANUAL', 'Manual entry')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='weather_readings')
    temperature = models.DecimalField(max_digits=6, decimal_places=1)
    wind_speed = models.DecimalField(max_digits=6, decimal_places=1, validators=[MinValueValidator(0)])
    humidity = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    condition = models.CharField(max_length=60, default='Clear')
    source = models.CharField(max_length=15, choices=SOURCE, default='MANUAL')
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-recorded_at']


class Incident(models.Model):
    CATEGORY = [('SAFETY', 'Safety'), ('MEDICAL', 'Medical'), ('EQUIPMENT', 'Equipment'), ('ENVIRONMENT', 'Environment'), ('OTHER', 'Other')]
    SEVERITY = [('LOW', 'Low'), ('MEDIUM', 'Medium'), ('HIGH', 'High'), ('CRITICAL', 'Critical')]
    STATUS = [('OPEN', 'Open'), ('ACKNOWLEDGED', 'Acknowledged'), ('RESOLVED', 'Resolved')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='incidents')
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=15, choices=CATEGORY, default='SAFETY')
    severity = models.CharField(max_length=12, choices=SEVERITY, default='MEDIUM')
    status = models.CharField(max_length=16, choices=STATUS, default='OPEN')
    description = models.TextField()
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resolution_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title


class Alert(models.Model):
    SEVERITY = [('INFO', 'Information'), ('WARNING', 'Warning'), ('CRITICAL', 'Critical')]
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name='alerts')
    key = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=160)
    message = models.TextField()
    severity = models.CharField(max_length=12, choices=SEVERITY, default='WARNING')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=300)
    url = models.CharField(max_length=250, default='/')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=70)
    object_id = models.PositiveIntegerField()
    details = models.CharField(max_length=350, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
