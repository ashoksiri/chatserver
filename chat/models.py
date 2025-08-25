"""
Chat application models for messages, rooms, and attachments.
"""
import os
import uuid
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


def attachment_upload_path(instance, filename):
    """
    Generate upload path for chat attachments.
    """
    ext = filename.split('.')[-1]
    filename = f"{uuid.uuid4()}.{ext}"
    return f"chat_attachments/{instance.message.room.id}/{filename}"


class ChatRoom(models.Model):
    """
    Chat room model for private conversations between two users.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participants = models.ManyToManyField(User, related_name='chat_rooms')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'chat_rooms'
    
    def __str__(self):
        participants_list = list(self.participants.all())
        if len(participants_list) >= 2:
            return f"Chat: {participants_list[0].username} & {participants_list[1].username}"
        return f"Chat Room {self.id}"
    
    def get_other_participant(self, user):
        """Get the other participant in a two-user chat."""
        return self.participants.exclude(id=user.id).first()
    
    def get_last_message(self):
        """Get the most recent message in this room."""
        return self.messages.order_by('-created_at').first()
    
    def get_unread_count(self, user):
        """Get count of unread messages for a specific user."""
        return self.messages.filter(
            is_read=False
        ).exclude(sender=user).count()
    
    @classmethod
    def get_or_create_room(cls, user1, user2):
        """
        Get existing room between two users or create a new one.
        """
        # Check if room already exists between these users
        existing_room = cls.objects.filter(
            participants=user1
        ).filter(
            participants=user2
        ).filter(
            # participants__count=2
        ).first()
        
        if existing_room:
            return existing_room, False
        
        # Create new room
        room = cls.objects.create()
        room.participants.add(user1, user2)
        return room, True


class Message(models.Model):
    """
    Message model for chat messages.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    content = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    message_type = models.CharField(
        max_length=20,
        choices=[
            ('text', 'Text'),
            ('file', 'File'),
            ('image', 'Image'),
            ('system', 'System'),
        ],
        default='text'
    )
    
    class Meta:
        db_table = 'chat_messages'
        ordering = ['created_at']
    
    def __str__(self):
        return f"Message from {self.sender.username} in {self.room}"
    
    def mark_as_read(self):
        """Mark message as read."""
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])
    
    def get_attachment(self):
        """Get the first attachment for this message."""
        return self.attachments.first()


class MessageAttachment(models.Model):
    """
    File attachment model for messages.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to=attachment_upload_path)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=100)
    file_size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'message_attachments'
    
    def __str__(self):
        return f"Attachment: {self.original_filename}"
    
    def delete(self, *args, **kwargs):
        """Delete file when attachment is deleted."""
        if self.file:
            if os.path.isfile(self.file.path):
                os.remove(self.file.path)
        super().delete(*args, **kwargs)
    
    def get_file_url(self):
        """Get the URL for the attachment file."""
        if self.file:
            return self.file.url
        return None
    
    def is_image(self):
        """Check if the attachment is an image."""
        image_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
        return self.file_type in image_types


class TypingStatus(models.Model):
    """
    Model to track typing status in chat rooms.
    """
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='typing_statuses')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    is_typing = models.BooleanField(default=False)
    last_typed = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'typing_statuses'
        unique_together = ['room', 'user']
    
    def __str__(self):
        return f"{self.user.username} typing in {self.room}"


class UserRoomLastSeen(models.Model):
    """
    Track when users last saw messages in each room.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE)
    last_seen_message = models.ForeignKey(
        Message, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True
    )
    last_seen_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'user_room_last_seen'
        unique_together = ['user', 'room']
    
    def __str__(self):
        return f"{self.user.username} last seen in {self.room}"