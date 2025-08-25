"""
WebSocket consumers for real-time chat functionality.
"""
import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import ChatRoom, Message, MessageAttachment, TypingStatus, UserRoomLastSeen
from .serializers import MessageSerializer

logger = logging.getLogger(__name__)
User = get_user_model()


class ChatConsumer(AsyncWebsocketConsumer):
    """
    WebSocket consumer for handling chat functionality.
    """
    
    async def connect(self):
        """
        Handle WebSocket connection.
        """
        self.user = self.scope['user']
        
        if not self.user.is_authenticated:
            await self.close()
            return
        
        self.room_id = self.scope['url_route']['kwargs']['room_id']
        self.room_group_name = f'chat_{self.room_id}'
        
        # Verify user is participant in this room
        if not await self.is_room_participant():
            await self.close()
            return
        
        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        # Update user online status
        await self.update_user_online_status(True)
        
        # Notify other users that this user is online
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'user_status_update',
                'user_id': self.user.id,
                'is_online': True,
                'username': self.user.username
            }
        )
        
        logger.info(f"User {self.user.username} connected to room {self.room_id}")
    
    async def disconnect(self, close_code):
        """
        Handle WebSocket disconnection.
        """
        if hasattr(self, 'user') and self.user.is_authenticated:
            # Update typing status
            await self.update_typing_status(False)
            
            # Update user online status
            await self.update_user_online_status(False)
            
            # Notify other users that this user is offline
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'user_status_update',
                    'user_id': self.user.id,
                    'is_online': False,
                    'username': self.user.username
                }
            )
            
            # Leave room group
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )
            
            logger.info(f"User {self.user.username} disconnected from room {self.room_id}")
    
    async def receive(self, text_data):
        """
        Handle messages from WebSocket.
        """
        try:
            data = json.loads(text_data)
            message_type = data.get('type')
            
            if message_type == 'chat_message':
                await self.handle_chat_message(data)
            elif message_type == 'typing_start':
                await self.handle_typing_start(data)
            elif message_type == 'typing_stop':
                await self.handle_typing_stop(data)
            elif message_type == 'mark_read':
                await self.handle_mark_read(data)
            elif message_type == 'ping':
                await self.send(text_data=json.dumps({'type': 'pong'}))
            else:
                logger.warning(f"Unknown message type: {message_type}")
                
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON received: {text_data}")
        except Exception as e:
            logger.error(f"Error handling message: {str(e)}")
    
    async def handle_chat_message(self, data):
        """
        Handle chat message sending.
        """
        content = data.get('message', '').strip()
        message_id = data.get('message_id', '').strip()
        message = None
        
        if not content:
            return
        
        # check message already exists
        if message_id:
            message = await self.get_message(message_id)

        # Create message in database
        if not message:
            message = await self.create_message(content)
        
        if message:
            # Serialize message
            # from asgiref.sync import sync_to_async
            # m = sync_to_async(MessageAttachment.objects.filter().first())
            # kk = m.message
            message_data = await self.serialize_message(message)

            print(message_data)
            # print(message_data)
            # print(await self.get_sample_message())
            
            # Send message to room group
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'message': message_data,
                    'sender_id': self.user.id
                }
            )
    
    async def handle_typing_start(self, data):
        """
        Handle typing start notification.
        """
        await self.update_typing_status(True)
        
        # Notify other users in the room
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'typing_status',
                'user_id': self.user.id,
                'username': self.user.username,
                'is_typing': True
            }
        )
    
    async def handle_typing_stop(self, data):
        """
        Handle typing stop notification.
        """
        await self.update_typing_status(False)
        
        # Notify other users in the room
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'typing_status',
                'user_id': self.user.id,
                'username': self.user.username,
                'is_typing': False
            }
        )
    
    async def handle_mark_read(self, data):
        """
        Handle marking messages as read.
        """
        message_id = data.get('message_id')
        if message_id:
            await self.mark_message_read(message_id)
    
    # Group message handlers
    async def chat_message(self, event):
        """
        Handle chat message from group.
        """
        message = event['message']
        sender_id = event['sender_id']
        
        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'type': 'chat_message',
            'message': message,
            'sender_id': sender_id
        }))
    
    async def typing_status(self, event):
        """
        Handle typing status update from group.
        """
        user_id = event['user_id']
        
        # Don't send typing status to the user who is typing
        if user_id != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'typing_status',
                'user_id': user_id,
                'username': event['username'],
                'is_typing': event['is_typing']
            }))
    
    async def user_status_update(self, event):
        """
        Handle user online/offline status update.
        """
        user_id = event['user_id']
        
        # Don't send status update to the user themselves
        if user_id != self.user.id:
            await self.send(text_data=json.dumps({
                'type': 'user_status_update',
                'user_id': user_id,
                'username': event['username'],
                'is_online': event['is_online']
            }))
    
    # Database operations
    @database_sync_to_async
    def is_room_participant(self):
        """
        Check if user is a participant in the chat room.
        """
        try:
            room = ChatRoom.objects.get(id=self.room_id)
            return room.participants.filter(id=self.user.id).exists()
        except ChatRoom.DoesNotExist:
            return False
    
    @database_sync_to_async
    def create_message(self, content):
        """
        Create a new message in the database.
        """
        try:
            room = ChatRoom.objects.get(id=self.room_id)
            message = Message.objects.create(
                room=room,
                sender=self.user,
                content=content,
                message_type='text'
            )
            # Update room's updated_at timestamp
            room.save()
            return message
        except Exception as e:
            logger.error(f"Error creating message: {str(e)}")
            return None
    
    @database_sync_to_async
    def serialize_message(self, message):
        """
        Serialize message for JSON response.
        """
        serializer = MessageSerializer(message)
        return serializer.data
    
    @database_sync_to_async
    def get_message(self, message_id):
        # return MessageAttachment.objects.filter(message__id=message_id).first()
        return Message.objects.filter(id=message_id).first()
    
    @database_sync_to_async
    def update_typing_status(self, is_typing):
        """
        Update user's typing status in the room.
        """
        try:
            room = ChatRoom.objects.get(id=self.room_id)
            typing_status, created = TypingStatus.objects.get_or_create(
                room=room,
                user=self.user,
                defaults={'is_typing': is_typing}
            )
            if not created:
                typing_status.is_typing = is_typing
                typing_status.save()
        except Exception as e:
            logger.error(f"Error updating typing status: {str(e)}")
    
    @database_sync_to_async
    def mark_message_read(self, message_id):
        """
        Mark a message as read.
        """
        try:
            message = Message.objects.get(id=message_id, room_id=self.room_id)
            if message.sender != self.user:
                message.mark_as_read()
        except Message.DoesNotExist:
            logger.error(f"Message {message_id} not found")
        except Exception as e:
            logger.error(f"Error marking message as read: {str(e)}")
    
    @database_sync_to_async
    def update_user_online_status(self, is_online):
        """
        Update user's online status.
        """
        try:
            self.user.set_online_status(is_online)
        except Exception as e:
            logger.error(f"Error updating user online status: {str(e)}")