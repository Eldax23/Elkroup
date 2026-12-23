from rest_framework.pagination import CursorPagination


class SittingRequestPagination(CursorPagination):
    page_size = 20
    # newest requests first
    ordering = ('-created_at' , '-id')
