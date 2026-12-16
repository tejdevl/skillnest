from django.utils.cache import add_never_cache_headers
from rest_framework.pagination import PageNumberPagination


class PrivateResponseMixin:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        add_never_cache_headers(response)
        return response


class InboxPagination(PageNumberPagination):
    page_size = 20
    last_page_strings = ()
