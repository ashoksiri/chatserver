"""
Custom middleware for WebSocket authentication.
"""
from channels.middleware import BaseMiddleware
from channels.auth import AuthMiddlewareStack
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from django.db import close_old_connections
import logging

logger = logging.getLogger(__name__)
User = get_user_model()


class TokenAuthMiddleware(BaseMiddleware):
    """
    Token authentication middleware for WebSocket connections.
    """
    
    async def __call__(self, scope, receive, send):
        # Close old database connections to prevent usage of timed out connections
        close_old_connections()
        
        # Get token from query string or headers
        token = None
        
        # Try to get token from query string
        query_string = scope.get('query_string', b'').decode()
        if 'token=' in query_string:
            for param in query_string.split('&'):
                if param.startswith('token='):
                    token = param.split('=', 1)[1]
                    break
        
        # Try to get token from headers if not in query string
        if not token:
            headers = dict(scope['headers'])
            auth_header = headers.get(b'authorization', b'').decode()
            if auth_header.startswith('Token '):
                token = auth_header.split(' ', 1)[1]
        
        # Authenticate user with token
        user = AnonymousUser()
        if token:
            try:
                token_obj = await self.get_token(token)
                if token_obj:
                    user = token_obj.user
                    logger.info(f"Authenticated user {user.username} via token")
            except Exception as e:
                logger.error(f"Token authentication error: {str(e)}")
        
        # Add user to scope
        scope['user'] = user
        
        return await super().__call__(scope, receive, send)
    
    async def get_token(self, token_key):
        """
        Get token from database.
        """
        from channels.db import database_sync_to_async
        
        @database_sync_to_async
        def _get_token():
            try:
                return Token.objects.select_related('user').get(key=token_key)
            except Token.DoesNotExist:
                return None
        
        return await _get_token()


def TokenAuthMiddlewareStack(inner):
    """
    Middleware stack with token authentication.
    """
    return TokenAuthMiddleware(AuthMiddlewareStack(inner))