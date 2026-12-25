from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class Pagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200

    def get_paginated_response(self, data):
        return Response({"results": data, "__page__": {
            "page": self.page.number, "page_size": self.get_page_size(self.request),
            "total": self.page.paginator.count, "pages": self.page.paginator.num_pages}})
