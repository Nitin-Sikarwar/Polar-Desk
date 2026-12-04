from django.contrib import admin
from .models import (Alert, AuditLog, Equipment, Incident, InventoryItem, MaintenanceTicket,
                     Notification, Profile, ResearchProject, ResearchUpdate, Station,
                     StockTransaction, WeatherReading)

@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'region', 'status')

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'station', 'designation')
    list_filter = ('role', 'station')

@admin.register(InventoryItem)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'station', 'quantity', 'unit', 'minimum_stock')
    list_filter = ('station', 'category')

@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ('asset_code', 'name', 'station', 'status')
    list_filter = ('station', 'status')

@admin.register(MaintenanceTicket)
class MaintenanceAdmin(admin.ModelAdmin):
    list_display = ('title', 'equipment', 'priority', 'status', 'assigned_to')
    list_filter = ('priority', 'status')

@admin.register(ResearchProject)
class ResearchAdmin(admin.ModelAdmin):
    list_display = ('title', 'station', 'lead', 'status')
    list_filter = ('station', 'status')

@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ('title', 'station', 'severity', 'status', 'created_at')
    list_filter = ('station', 'severity', 'status')

for model in (StockTransaction, ResearchUpdate, WeatherReading, Alert, Notification, AuditLog):
    admin.site.register(model)
