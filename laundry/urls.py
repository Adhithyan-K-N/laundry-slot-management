from django.urls import path
from .views import home, book_slot,my_bookings,cancel_booking

urlpatterns = [
    path('', home, name='home'),
    path('book/<int:slot_id>/', book_slot, name='book_slot'),
     path('my-bookings/', my_bookings, name='my_bookings'),
    path('cancel/<int:booking_id>/', cancel_booking, name='cancel_booking'),
]
