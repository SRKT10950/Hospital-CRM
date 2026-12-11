"""Shared DRF pagination classes."""
from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """Consistent page/page_size pagination for collection endpoints."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
