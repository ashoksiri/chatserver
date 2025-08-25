"""
Authentication and user management views.
"""
from rest_framework import status, generics, permissions
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from django.contrib.auth import login, logout
from django.db.models import Q
from accounts.models import User
from accounts.serializers import (
    UserRegistrationSerializer, 
    UserLoginSerializer, 
    UserProfileSerializer,
    UserSearchSerializer
)

from django.views.decorators.csrf import csrf_exempt

class RegisterView(generics.CreateAPIView):
    """
    User registration endpoint.
    """
    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        
        # Create authentication token
        token, created = Token.objects.get_or_create(user=user)
        
        return Response({
            'user': UserProfileSerializer(user, context={'request': request}).data,
            'token': token.key,
            'message': 'User registered successfully'
        }, status=status.HTTP_201_CREATED)


# @api_view(['POST'])
# @permission_classes([AllowAny])
# def login_view(request):
#     """
#     User login endpoint.
#     """
#     serializer = UserLoginSerializer(data=request.data)
#     serializer.is_valid(raise_exception=True)
    
#     user = serializer.validated_data['user']
#     login(request, user)
    
#     # Get or create authentication token
#     token, created = Token.objects.get_or_create(user=user)
    
#     # Update online status
#     user.set_online_status(True)
    
#     return Response({
#         'user': UserProfileSerializer(user, context={'request': request}).data,
#         'token': token.key,
#         'message': 'Login successful'
#     }, status=status.HTTP_200_OK)

class LoginView(APIView):

    permission_classes = []
    authentication_classes = []

    def post(self, request):

        """
        User login endpoint.
        """
        serializer = UserLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        user = serializer.validated_data['user']
        login(request, user)
        
        # Get or create authentication token
        token, created = Token.objects.get_or_create(user=user)
        
        # Update online status
        user.set_online_status(True)
        
        return Response({
            'user': UserProfileSerializer(user, context={'request': request}).data,
            'token': token.key,
            'message': 'Login successful'
        }, status=status.HTTP_200_OK)

@api_view(['POST'])
def logout_view(request):
    """
    User logout endpoint.
    """
    if request.user.is_authenticated:
        # Update online status
        request.user.set_online_status(False)
        
        # Delete the authentication token
        try:
            request.user.auth_token.delete()
        except:
            pass
        
        logout(request)
    
    return Response({
        'message': 'Logout successful'
    }, status=status.HTTP_200_OK)


class ProfileView(generics.RetrieveUpdateAPIView):
    """
    User profile view and update endpoint.
    """
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_object(self):
        return self.request.user


class UserSearchView(generics.ListAPIView):
    """
    Search users for starting new chats.
    """
    serializer_class = UserSearchSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        query = self.request.query_params.get('q', '')
        if not query:
            return User.objects.none()
        
        return User.objects.filter(
            Q(username__icontains=query) |
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query)
        ).exclude(id=self.request.user.id)[:10]


@api_view(['GET'])
def user_status(request, user_id):
    """
    Get user online status.
    """
    try:
        user = User.objects.get(id=user_id)
        return Response({
            'user_id': user_id,
            'is_online': user.is_online,
            'last_seen': user.last_seen
        })
    except User.DoesNotExist:
        return Response({
            'error': 'User not found'
        }, status=status.HTTP_404_NOT_FOUND)