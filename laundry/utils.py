"""
Laundry Batch-Based Prediction Utility
=======================================
Assigns users to batches based on queue position (submitted_at order).
Calculates expected delivery from the SLOT START TIME, not from now().
Dynamically updates status based on current time.
"""

from math import ceil
from datetime import timedelta
from django.utils import timezone
from django.conf import settings


# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------
WASH_TIME = getattr(settings, 'LAUNDRY_WASH_TIME', 60)    # minutes per cycle
DRY_TIME  = getattr(settings, 'LAUNDRY_DRY_TIME', 30)     # minutes for drying


# ===================================================================
# CORE: Assign batches and compute expected delivery for a slot
# ===================================================================

def assign_batches_and_predict(slot):
    """
    For a given slot, fetch all non-cancelled bookings, sort by
    submitted_at, assign batch numbers, and compute:
      - batch_start  : when this batch starts washing
      - expected_delivery : batch_start + wash_time + dry_time
      - dynamic_status : PENDING / WASHING / COMPLETED based on now()

    Returns a list of dicts (one per booking), in queue order.
    """
    from .models import Booking

    machines = slot.max_capacity                        # machines = slot capacity
    slot_start = slot.get_start_datetime()

    if slot_start is None:
        return []

    # All non-cancelled bookings for this slot, in queue order
    bookings = list(
        Booking.objects.filter(slot=slot)
        .exclude(status='CANCELLED')
        .order_by('submitted_at', 'pk')
    )

    now = timezone.now()
    results = []

    for index, booking in enumerate(bookings):
        batch_number = index // machines
        batch_start = slot_start + timedelta(minutes=batch_number * WASH_TIME)
        batch_end   = batch_start + timedelta(minutes=WASH_TIME)
        delivery    = batch_end + timedelta(minutes=DRY_TIME)

        # Dynamic status based on current time
        if now >= batch_end:
            dynamic_status = 'COMPLETED'
        elif now >= batch_start:
            dynamic_status = 'WASHING'
        else:
            dynamic_status = 'PENDING'

        # How many users are ahead in the queue?
        users_ahead = index  # 0-based index = number of people before you

        results.append({
            'booking': booking,
            'batch_number': batch_number,
            'batch_start': batch_start,
            'expected_delivery': delivery,
            'dynamic_status': dynamic_status,
            'queue_position': index + 1,
            'users_ahead': users_ahead,
        })

    return results


def update_bookings_for_slot(slot):
    """
    Recalculate and SAVE expected_delivery + status for every booking
    in this slot. Call this whenever you need to refresh the data
    (e.g., after a new booking, a cancellation, or on page load).
    """
    results = assign_batches_and_predict(slot)

    for r in results:
        booking = r['booking']
        changed = False

        if booking.expected_delivery != r['expected_delivery']:
            booking.expected_delivery = r['expected_delivery']
            changed = True

        if booking.status != r['dynamic_status']:
            booking.status = r['dynamic_status']
            changed = True

        if changed:
            booking.save(update_fields=['expected_delivery', 'status'])

    return results


# ===================================================================
# PREDICTION: What a NEW user would get if they book now
# ===================================================================

def predict_for_new_booking(slot):
    """
    Calculate what batch a new booking would land in, and the
    expected delivery time. Does NOT create any booking.

    Returns a dict with:
      - expected_delivery
      - waiting_minutes   (from slot start to delivery)
      - batch_number
      - queue_position
      - users_ahead
      - load_status       ('low' | 'medium' | 'high')
      - load_message
    """
    from .models import Booking

    machines = slot.max_capacity
    slot_start = slot.get_start_datetime()

    if slot_start is None:
        return None

    # Current non-cancelled count
    current_count = (
        Booking.objects.filter(slot=slot)
        .exclude(status='CANCELLED')
        .count()
    )

    # The new booking would be at this index
    new_index = current_count
    batch_number = new_index // machines
    batch_start = slot_start + timedelta(minutes=batch_number * WASH_TIME)
    batch_end   = batch_start + timedelta(minutes=WASH_TIME)
    delivery    = batch_end + timedelta(minutes=DRY_TIME)

    # Total wait from slot start
    total_wait = (batch_number + 1) * WASH_TIME + DRY_TIME

    # Load classification
    if batch_number == 0:
        load_status  = 'low'
        load_message = 'Low load: Your laundry will be ready soon!'
    elif batch_number <= 2:
        load_status  = 'medium'
        hours = total_wait / 60
        load_message = f'Medium load: Expected wait ~{hours:.1f} hours'
    else:
        load_status  = 'high'
        hours = total_wait / 60
        load_message = f'High load: Your laundry will be delayed by ~{hours:.1f} hours'

    return {
        'expected_delivery': delivery,
        'waiting_minutes': total_wait,
        'batch_number': batch_number,
        'queue_position': new_index + 1,
        'users_ahead': new_index,
        'load_status': load_status,
        'load_message': load_message,
    }


# ===================================================================
# SLOT LOAD INFO: Lightweight for home-page cards
# ===================================================================

def get_slot_load_info(slot):
    """
    Quick load status for a slot card on the home page.
    """
    from .models import Booking

    machines = slot.max_capacity
    pending = (
        Booking.objects.filter(slot=slot)
        .exclude(status='CANCELLED')
        .count()
    )

    batch_number = pending // machines  # which batch a new user would go to

    if batch_number == 0:
        return {'load_status': 'low', 'label': 'Low Load', 'pending': pending}
    elif batch_number <= 2:
        return {'load_status': 'medium', 'label': 'Medium Load', 'pending': pending}
    else:
        return {'load_status': 'high', 'label': 'High Load', 'pending': pending}
