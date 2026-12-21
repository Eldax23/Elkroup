from rest_framework.pagination import CursorPagination


class SitterPagination(CursorPagination):
    page_size = 20
    # newest sitters first
    ordering = ('-created_at' , '-id')
