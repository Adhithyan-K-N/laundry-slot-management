from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages

# Create your views here.
def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")
        display_name = request.POST.get("display_name")

        if not email.endswith("@vidyaacademy.ac.in"):
            messages.error(request, "Use your college email to login")
            return redirect("login")

        user = authenticate(request, username=email, password=password)

        if user is not None:
            login(request, user)

            # store display name in session
            request.session['display_name'] = display_name

            return redirect("home")
        else:
            messages.error(request, "Invalid email or password")

    return render(request, "accounts/login.html")


def logout_view(request):
    logout(request)
    return redirect("login")