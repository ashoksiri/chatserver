"""
Serializers for chat-related models.
"""
from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import ChatRoom, Message, MessageAttachment, TypingStatus

User = get_user_model()


class ParticipantSerializer(serializers.ModelSerializer):
    """
    Serializer for chat room participants.
    """
    full_name = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ('id', 'username', 'full_name', 'avatar_url', 'is_online', 'last_seen')
    
    def get_full_name(self, obj):
        return obj.get_full_name()
    
    def get_avatar_url(self, obj):
        if obj.avatar:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.avatar.url)
            return obj.avatar.url
        return None


class MessageAttachmentSerializer(serializers.ModelSerializer):
    """
    Serializer for message attachments.
    """
    file_url = serializers.SerializerMethodField()
    is_image = serializers.SerializerMethodField()
    
    class Meta:
        model = MessageAttachment
        fields = ('id', 'original_filename', 'file_type', 'file_size', 
                 'file_url', 'is_image', 'uploaded_at')
    
    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None
    
    def get_is_image(self, obj):
        return obj.is_image()


class MessageSerializer(serializers.ModelSerializer):
    """
    Serializer for chat messages.
    """
    sender = ParticipantSerializer(read_only=True)
    attachments = MessageAttachmentSerializer(many=True, read_only=True)
    
    class Meta:
        model = Message
        fields = ('id', 'content', 'sender', 'created_at', 'updated_at', 
                 'is_read', 'read_at', 'message_type', 'attachments')
        read_only_fields = ('id', 'sender', 'created_at', 'updated_at', 
                           'is_read', 'read_at')


class ChatRoomSerializer(serializers.ModelSerializer):
    """
    Serializer for chat rooms.
    """
    participants = ParticipantSerializer(many=True, read_only=True)
    last_message = MessageSerializer(read_only=True)
    unread_count = serializers.SerializerMethodField()
    other_participant = serializers.SerializerMethodField()
    
    class Meta:
        model = ChatRoom
        fields = ('id', 'participants', 'created_at', 'updated_at', 
                 'last_message', 'unread_count', 'other_participant')
    
    def get_unread_count(self, obj):
        user = self.context.get('user')
        if user:
            return obj.get_unread_count(user)
        return 0
    
    def get_other_participant(self, obj):
        user = self.context.get('user')
        if user:
            other_user = obj.get_other_participant(user)
            if other_user:
                return ParticipantSerializer(
                    other_user, 
                    context=self.context
                ).data
        return None


class CreateChatRoomSerializer(serializers.Serializer):
    """
    Serializer for creating a new chat room.
    """
    participant_id = serializers.IntegerField()
    
    def validate_participant_id(self, value):
        try:
            user = User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError("User not found.")
        
        # Check if trying to create room with self
        request_user = self.context.get('request').user
        if user == request_user:
            raise serializers.ValidationError("Cannot create chat with yourself.")
        
        return value


class FileUploadSerializer(serializers.ModelSerializer):
    """
    Serializer for file uploads.
    """
    file = serializers.FileField()
    
    class Meta:
        model = MessageAttachment
        fields = ('file',)
    
    def validate_file(self, value):
        # File size validation
        from django.conf import settings
        max_size = getattr(settings, 'MAX_FILE_SIZE', 5 * 1024 * 1024)  # 5MB default
        
        if value.size > max_size:
            raise serializers.ValidationError(
                f"File size cannot exceed {max_size / (1024 * 1024):.1f}MB"
            )
        
        # File type validation
        allowed_types = getattr(settings, 'ALLOWED_FILE_TYPES', [])
        if allowed_types and value.content_type not in allowed_types:
            raise serializers.ValidationError(
                f"File type {value.content_type} is not allowed."
            )
        
        return value
    
class FilesUploadSerializer(serializers.ModelSerializer):
    """
    Serializer for file uploads.
    """
    file = serializers.ListField(child=serializers.FileField())
    content = serializers.CharField()
    
    class Meta:
        model = MessageAttachment
        fields = ('file', 'content', )
    
    def validate_file(self, value):
        # File size validation
        from django.conf import settings
        max_size = getattr(settings, 'MAX_FILE_SIZE', 5 * 1024 * 1024)  # 5MB default

        if any( f.size > max_size for f in value):
            raise serializers.ValidationError(
                f"File size cannot exceed {max_size / (1024 * 1024):.1f}MB"
            )
        
        # File type validation
        allowed_types = getattr(settings, 'ALLOWED_FILE_TYPES', [])
        
        if allowed_types:
            not_allowed = [f.content_type for f in value if f.content_type not in allowed_types]
            if not_allowed:
                raise serializers.ValidationError(
                    f"File type {', '.join(not_allowed)} is not allowed."
                )
        
        return value
    
    @property
    def message(self):
        return self.validated_data['content']


class TypingStatusSerializer(serializers.ModelSerializer):
    """
    Serializer for typing status.
    """
    user = ParticipantSerializer(read_only=True)
    
    class Meta:
        model = TypingStatus
        fields = ('user', 'is_typing', 'last_typed')