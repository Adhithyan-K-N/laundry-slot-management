from datetime import date, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone

from .models import LaundrySlot, Booking
from .utils import (
    predict_for_new_booking,
    get_slot_load_info,
    update_bookings_for_slot,
    assign_batches_and_predict,
)


@login_required(login_url='login')
def home(request):
    today = date.today()
    tomorrow = today + timedelta(days=1)

    slots = LaundrySlot.objects.filter(
        date__in=[today, tomorrow],
        is_active=True
    ).order_by('date', 'time_slot')

    # Hide started slots & attach load info
    valid_slots = []
    for slot in slots:
        if slot.has_started():
            continue
        slot.load_info = get_slot_load_info(slot)
        valid_slots.append(slot)

    user_booking = Booking.objects.filter(
        user=request.user,
        status__in=['PENDING', 'WASHING'],
    ).first()

    return render(request, 'home.html', {
        'slots': valid_slots,
        'user_booking': user_booking,
    })


@login_required(login_url='login')
def book_slot(request, slot_id):
    slot = get_object_or_404(LaundrySlot, id=slot_id, is_active=True)

    if slot.has_started():
        messages.error(request, "This slot has already started.")
        return redirect('home')

    # One active booking per user
    if Booking.objects.filter(
        user=request.user,
        status__in=['PENDING', 'WASHING'],
    ).exists():
        messages.error(request, "You already have an active booking.")
        return redirect('home')

    # ---- Predict what this new booking will get ----
    prediction = predict_for_new_booking(slot)

    booking = Booking.objects.create(
        user=request.user,
        slot=slot,
        status='PENDING',
        expected_delivery=prediction['expected_delivery'] if prediction else None,
    )

    # Recalculate ALL bookings for this slot (fixes ordering for everyone)
    update_bookings_for_slot(slot)

    # Refresh the booking to get the saved values
    booking.refresh_from_db()

    # Build success message
    if booking.expected_delivery:
        eta = timezone.localtime(booking.expected_delivery).strftime('%I:%M %p')
        wait = prediction['waiting_minutes']
        load = prediction['load_status'].capitalize()
        ahead = prediction['users_ahead']

        msg = (
            f"Booked successfully! "
            f"Estimated delivery: {eta} (~{wait} min). "
            f"Load: {load}."
        )
        if ahead > 0:
            msg += f" {ahead} user(s) ahead of you."
    else:
        msg = "Booked successfully!"

    messages.success(request, msg)
    return redirect('home')


@login_required(login_url='login')
def my_bookings(request):
    # ---- Dynamic status refresh ----
    # Get all slots that the user has non-cancelled bookings in
    user_slots = (
        Booking.objects.filter(user=request.user)
        .exclude(status='CANCELLED')
        .values_list('slot_id', flat=True)
        .distinct()
    )

    # Recalculate status + delivery for each slot
    for slot_id in user_slots:
        try:
            slot = LaundrySlot.objects.get(pk=slot_id)
            update_bookings_for_slot(slot)
        except LaundrySlot.DoesNotExist:
            pass

    # Now fetch bookings with up-to-date statuses
    bookings = Booking.objects.filter(
        user=request.user
    ).select_related('slot').order_by('-submitted_at')

    # Attach queue info to each non-cancelled booking
    for booking in bookings:
        if booking.status == 'CANCELLED':
            booking.queue_info = None
            continue

        results = assign_batches_and_predict(booking.slot)
        for r in results:
            if r['booking'].pk == booking.pk:
                booking.queue_info = r
                break
        else:
            booking.queue_info = None

    return render(request, 'laundry/my_bookings.html', {
        'bookings': bookings,
    })


@login_required(login_url='login')
def cancel_booking(request, booking_id):
    booking = get_object_or_404(
        Booking,
        id=booking_id,
        user=request.user,
        status__in=['PENDING', 'WASHING'],
    )

    booking.status = 'CANCELLED'
    booking.save()

    # Recalculate remaining bookings (queue shifts up)
    update_bookings_for_slot(booking.slot)

    messages.success(request, "Booking cancelled successfully.")
    return redirect('my_bookings')
