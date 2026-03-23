from django.db import models
from django.contrib.auth.models import User
from datetime import datetime
from django.utils import timezone
import re
from django.core.exceptions import ValidationError


class LaundrySlot(models.Model):
    date = models.DateField()
    time_slot = models.CharField(max_length=50)
    max_capacity = models.PositiveIntegerField()       # = number of machines
    is_active = models.BooleanField(default=True)

    def active_bookings_count(self):
        """Count bookings that are not cancelled."""
        return self.booking_set.exclude(status='CANCELLED').count()

    def available_capacity(self):
        """How many machine slots are still available in the FIRST batch."""
        return max(0, self.max_capacity - self.active_bookings_count())

    def get_start_datetime(self):
        """
        Parse the start time from time_slot string and combine with date.
        Returns an aware datetime, or None if parsing fails.
        """
        match = re.search(
            r'(\d{1,2}:\d{2}\s*(?:AM|PM)?)',
            self.time_slot,
            re.IGNORECASE
        )
        if not match:
            return None

        start_time_str = match.group(1).strip()

        start_time = None
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M %p", "%H:%M%p", "%H:%M"):
            try:
                start_time = datetime.strptime(start_time_str, fmt).time()
                break
            except ValueError:
                pass

        if start_time is None:
            return None

        slot_dt = datetime.combine(self.date, start_time)
        return timezone.make_aware(slot_dt)

    def has_started(self):
        """True if the slot's start time has already passed."""
        start_dt = self.get_start_datetime()
        if start_dt is None:
            return False
        return timezone.now() >= start_dt

    def __str__(self):
        return f"{self.date} | {self.time_slot}"

    def clean(self):
        """
        Prevent admin from creating slots in the past
        or for current/previous time.
        """
        today = timezone.localdate()

        if self.date < today:
            raise ValidationError("Cannot create laundry slot for past date.")

        slot_datetime = self.get_start_datetime()
        if not slot_datetime:
            raise ValidationError("Invalid time slot format.")

        if slot_datetime <= timezone.now():
            raise ValidationError("Cannot create slot for past or current time.")


class Booking(models.Model):
    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('WASHING', 'Washing'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    slot = models.ForeignKey(LaundrySlot, on_delete=models.CASCADE)
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='PENDING'
    )
    booked_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    expected_delivery = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} → {self.slot} ({self.status})"
