"""Local ERP browser privacy; HTTPS deployment requires separate settings."""
from django.utils.cache import add_never_cache_headers

class PrivateERPResponseMiddleware:
    def __init__(self,get_response):
        self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        if request.path_info.startswith(('/companies/','/login/','/logout/')) or getattr(request,'user',None) is not None and request.user.is_authenticated:
            add_never_cache_headers(response)
        response.setdefault('Referrer-Policy','same-origin')
        return response
