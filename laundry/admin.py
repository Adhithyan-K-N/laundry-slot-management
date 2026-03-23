from django.contrib import admin
from .models import LaundrySlot, Booking


@admin.register(LaundrySlot)
class LaundrySlotAdmin(admin.ModelAdmin):
    list_display = ('date', 'time_slot', 'max_capacity', 'is_active')
    list_filter = ('is_active', 'date')
    search_fields = ('time_slot',)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('user', 'slot', 'status', 'submitted_at', 'expected_delivery')
    list_filter = ('status',)
    search_fields = ('user__username',)
    list_editable = ('status',)