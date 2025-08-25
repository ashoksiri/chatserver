"""
Utility functions for chat functionality.
"""
import os
import uuid
from django.core.files.storage import default_storage
from django.conf import settings


def handle_file_upload(uploaded_file, room_id):
    """
    Handle file upload with security checks.
    """
    # Generate unique filename
    file_extension = os.path.splitext(uploaded_file.name)[1]
    unique_filename = f"{uuid.uuid4()}{file_extension}"
    
    # Create upload path
    upload_path = f"chat_attachments/{room_id}/{unique_filename}"
    
    # Save file
    saved_path = default_storage.save(upload_path, uploaded_file)
    
    return saved_path, unique_filename


def validate_file_type(file):
    """
    Validate uploaded file type.
    """
    allowed_types = getattr(settings, 'ALLOWED_FILE_TYPES', [])
    
    if not allowed_types:
        return True
    
    return file.content_type in allowed_types


def validate_file_size(file):
    """
    Validate uploaded file size.
    """
    max_size = getattr(settings, 'MAX_FILE_SIZE', 5 * 1024 * 1024)  # 5MB default
    return file.size <= max_size


def get_file_type_category(content_type):
    """
    Categorize file type for display purposes.
    """
    if content_type.startswith('image/'):
        return 'image'
    elif content_type.startswith('video/'):
        return 'video'
    elif content_type.startswith('audio/'):
        return 'audio'
    elif content_type == 'application/pdf':
        return 'pdf'
    elif content_type in ['application/msword', 
                         'application/vnd.openxmlformats-officedocument.wordprocessingml.document']:
        return 'document'
    elif content_type in ['application/vnd.ms-excel',
                         'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']:
        return 'spreadsheet'
    elif content_type in ['application/zip', 'application/x-rar-compressed']:
        return 'archive'
    else:
        return 'file'


def format_file_size(size_bytes):
    """
    Format file size for display.
    """
    if size_bytes == 0:
        return "0B"
    
    size_names = ["B", "KB", "MB", "GB"]
    size = size_bytes
    i = 0
    
    while size >= 1024 and i < len(size_names) - 1:
        size /= 1024
        i += 1
    
    return f"{size:.1f}{size_names[i]}"