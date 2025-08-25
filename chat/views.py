"""
API views for chat functionality.
"""
import logging
from rest_framework import status, generics, permissions
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.db.models import Q, Max
from chat.models import ChatRoom, Message, MessageAttachment

from chat.serializers import (
    ChatRoomSerializer,
    FilesUploadSerializer, 
    MessageSerializer, 
    CreateChatRoomSerializer,
    FileUploadSerializer
)
from channels.layers import get_channel_layer
from .utils import handle_file_upload

logger = logging.getLogger(__name__)
User = get_user_model()


class ChatRoomListView(generics.ListAPIView):
    """
    List all chat rooms for the authenticated user.
    """
    serializer_class = ChatRoomSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        return ChatRoom.objects.filter(
            participants=user,
            is_active=True
        ).prefetch_related('participants', 'messages').annotate(
            last_message_time=Max('messages__created_at')
        ).order_by('-last_message_time')
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['user'] = self.request.user
        return context


class ChatRoomDetailView(generics.RetrieveAPIView):
    """
    Retrieve details of a specific chat room.
    """
    serializer_class = ChatRoomSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return ChatRoom.objects.filter(
            participants=self.request.user,
            is_active=True
        ).prefetch_related('participants', 'messages')
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['user'] = self.request.user
        return context


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def create_or_get_room(request):
    """
    Create a new chat room or get existing one between two users.
    """
    serializer = CreateChatRoomSerializer(
        data=request.data, 
        context={'request': request}
    )
    serializer.is_valid(raise_exception=True)
    
    participant_id = serializer.validated_data['participant_id']
    participant = get_object_or_404(User, id=participant_id)
    
    # Get or create room between users
    room, created = ChatRoom.get_or_create_room(request.user, participant)
    
    # Serialize room data
    room_serializer = ChatRoomSerializer(
        room, 
        context={'request': request, 'user': request.user}
    )
    
    return Response({
        'room': room_serializer.data,
        'created': created
    }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class MessageListView(generics.ListAPIView):
    """
    List messages in a chat room with pagination.
    """
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        room_id = self.kwargs['room_id']
        
        # Verify user is participant in the room
        try:
            room = ChatRoom.objects.get(
                id=room_id,
                participants=self.request.user,
                is_active=True
            )
        except ChatRoom.DoesNotExist:
            return Message.objects.none()
        
        return Message.objects.filter(room=room).select_related(
            'sender'
        ).prefetch_related('attachments').order_by('created_at')


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_file(request, room_id):
    """
    Upload file attachment for a message.
    """
    try:
        # Verify user is participant in the room
        room = ChatRoom.objects.get(
            id=room_id,
            participants=request.user,
            is_active=True
        )
    except ChatRoom.DoesNotExist:
        return Response({
            'error': 'Chat room not found or access denied'
        }, status=status.HTTP_404_NOT_FOUND)
    
    # Validate file upload
    file_serializer = FilesUploadSerializer(data=request.data)
    file_serializer.is_valid(raise_exception=True)
    
    uploaded_file = file_serializer.validated_data['file']
    
    try:
        # Create message with file attachment
        message = Message.objects.create(
            room=room,
            sender=request.user,
            content= file_serializer.message,
            # content=f"Sent a file: {uploaded_file.name}",
            # message_type='image' if uploaded_file.content_type.startswith('image/') else 'file'
        )
        
        attachments = []
        # Create attachment
        for f in uploaded_file:
            attachment = MessageAttachment.objects.create(
                message=message,
                file=f,
                original_filename=f.name,
                file_type=f.content_type,
                file_size=f.size
            )
            attachments.append(attachment)
        
        # Update room timestamp
        room.save()
        
        # Serialize message
        message_serializer = MessageSerializer(
            message, 
            context={'request': request}
        )

        attachments = [ {
                'id': attachment.id,
                'filename': attachment.original_filename,
                'file_url': request.build_absolute_uri(attachment.file.url),
                'file_type': attachment.file_type,
                'file_size': attachment.file_size,
                'is_image': attachment.is_image()
            } for attachment in attachments ]
        
        # Get the channel layer
        # channel_layer = get_channel_layer()
        # room_group_name = f'chat_{room_id}'
        # channel_layer.group_send(
        #     room_group_name,
        #     {
        #         'type': 'chat_message',  # This should match the method in ChatConsumer
        #         'message': message,
        #     }
        # )
        
        return Response({
            'message': message_serializer.data,
            'attachments': attachments
        }, status=status.HTTP_201_CREATED)
        
    except Exception as e:
        logger.error(f"File upload error: {str(e)}")
        return Response({
            'error': 'File upload failed'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def mark_messages_read(request, room_id):
    """
    Mark messages as read in a chat room.
    """
    try:
        # Verify user is participant in the room
        room = ChatRoom.objects.get(
            id=room_id,
            participants=request.user,
            is_active=True
        )
    except ChatRoom.DoesNotExist:
        return Response({
            'error': 'Chat room not found or access denied'
        }, status=status.HTTP_404_NOT_FOUND)
    
    # Mark all unread messages as read
    unread_messages = Message.objects.filter(
        room=room,
        is_read=False
    ).exclude(sender=request.user)
    
    updated_count = 0
    for message in unread_messages:
        message.mark_as_read()
        updated_count += 1
    
    return Response({
        'marked_read': updated_count,
        'message': f'{updated_count} messages marked as read'
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def room_participants(request, room_id):
    """
    Get participants of a chat room.
    """
    try:
        room = ChatRoom.objects.get(
            id=room_id,
            participants=request.user,
            is_active=True
        )
    except ChatRoom.DoesNotExist:
        return Response({
            'error': 'Chat room not found or access denied'
        }, status=status.HTTP_404_NOT_FOUND)
    
    participants = room.participants.all()
    from accounts.serializers import UserSearchSerializer
    
    serializer = UserSearchSerializer(
        participants, 
        many=True, 
        context={'request': request}
    )
    
    return Response({
        'participants': serializer.data
    })


@api_view(['DELETE'])
@permission_classes([permissions.IsAuthenticated])
def delete_message(request, message_id):
    """
    Delete a message (only by sender).
    """
    try:
        message = Message.objects.get(
            id=message_id,
            sender=request.user
        )
        
        # Verify user is participant in the room
        if not message.room.participants.filter(id=request.user.id).exists():
            return Response({
                'error': 'Access denied'
            }, status=status.HTTP_403_FORBIDDEN)
        
        message.delete()
        
        return Response({
            'message': 'Message deleted successfully'
        })
        
    except Message.DoesNotExist:
        return Response({
            'error': 'Message not found or access denied'
        }, status=status.HTTP_404_NOT_FOUND)