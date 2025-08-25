"""
URL patterns for authentication endpoints.
"""
from django.urls import path
from accounts import views

urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('users/search/', views.UserSearchView.as_view(), name='user-search'),
    path('users/<int:user_id>/status/', views.user_status, name='user-status'),
]