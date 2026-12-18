import socket

class CloudHealthMiddleware:
    """ALB health checks send the private target IP as Host; normalize only
    the unauthenticated read-only health path. Never relax other Host checks."""
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        health = request.path_info == '/health/' and request.method in ('GET', 'HEAD')
        if health:
            request.META['HTTP_HOST'] = 'localhost'
        response = self.get_response(request)
        if health:
            response['X-ERP-Pod'] = socket.gethostname()
            response['Cache-Control'] = 'no-store'
        return response
