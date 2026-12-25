from rest_framework.pagination import CursorPagination


# the unread count is added by the view , because it's about all of them and not only this page
class NotificationPagination(CursorPagination):
    page_size = 20
    # newest first
    ordering = ('-created_at' , '-id')

    def get_paginated_response_schema(self , schema):
        response = super().get_paginated_response_schema(schema)
        response['properties']['unread_count'] = {'type': 'integer'}
        response.setdefault('required' , []).append('unread_count')
        return response
