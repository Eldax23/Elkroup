from rest_framework.pagination import CursorPagination


class SittingRequestPagination(CursorPagination):
    page_size = 20
    # newest requests first
    ordering = ('-created_at' , '-id')


# the missed days are added by the view , because they are about the whole stay and not only this page
class CheckInPagination(CursorPagination):
    page_size = 20
    ordering = ('-created_at' , '-id')

    def get_paginated_response_schema(self , schema):
        response = super().get_paginated_response_schema(schema)
        response['properties']['missed_days'] = {
            'type': 'array' , 'items': {'type': 'string' , 'format': 'date'}
            , 'description': 'the days that passed without a check-in , oldest first'
        }
        response.setdefault('required' , []).append('missed_days')
        return response
