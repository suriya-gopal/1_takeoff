"""Paging for long lists: 12 items per page, with links that keep the other filters in the address."""

from django.core.paginator import Paginator

PER_PAGE = 12


def paginate(request, items, param="page"):
    """
    One page of `items` (a queryset or list), chosen by ?<param>=N in the address.

    Paginator.get_page treats a missing or bad number as page 1 and a too-large number as the last page,
    so a mistyped address never gives an error. The page gets `prev_url` and `next_url`: the current address
    with only the page number changed, so a search keeps its words when you turn the page.
    """
    page = Paginator(items, PER_PAGE).get_page(request.GET.get(param))

    def url(number):
        query = request.GET.copy()
        query[param] = number
        return "?" + query.urlencode()

    page.prev_url = url(page.previous_page_number()) if page.has_previous() else ""
    page.next_url = url(page.next_page_number()) if page.has_next() else ""
    return page


def url_with(request, **changes):
    """The current address with some parameters set (value given) or removed (value None); back to page 1."""
    query = request.GET.copy()
    query.pop("page", None)
    for key, value in changes.items():
        if value is None:
            query.pop(key, None)
        else:
            query[key] = value
    return "?" + query.urlencode()
