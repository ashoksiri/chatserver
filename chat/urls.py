"""
URL patterns for chat API endpoints.
"""
from django.urls import path
from . import views

urlpatterns = [
    # Chat rooms
    path('rooms/', views.ChatRoomListView.as_view(), name='chat-room-list'),
    path('rooms/create/', views.create_or_get_room, name='create-chat-room'),
    path('rooms/<uuid:pk>/', views.ChatRoomDetailView.as_view(), name='chat-room-detail'),
    path('rooms/<uuid:room_id>/participants/', views.room_participants, name='room-participants'),
    
    # Messages
    path('rooms/<uuid:room_id>/messages/', views.MessageListView.as_view(), name='message-list'),
    path('rooms/<uuid:room_id>/upload/', views.upload_file, name='file-upload'),
    path('rooms/<uuid:room_id>/read/', views.mark_messages_read, name='mark-messages-read'),
    path('messages/<uuid:message_id>/delete/', views.delete_message, name='delete-message'),
]