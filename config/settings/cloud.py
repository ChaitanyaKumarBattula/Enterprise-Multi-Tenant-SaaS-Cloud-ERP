"""V19 isolated cloud settings; local Docker settings remain untouched."""
import os
import ssl
from urllib.parse import quote
from .local import *  # existing application, auth and privacy settings

DEBUG = False
ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'testserver']
ALLOWED_HOSTS += [s for s in os.getenv('CLOUD_ALLOWED_HOSTS', '').split(',') if s]
MIDDLEWARE.insert(0, 'cloud_app.middleware.CloudHealthMiddleware')
DATABASES['default']['OPTIONS'] = {
    'sslmode': 'verify-full', 'sslrootcert': '/etc/ssl/certs/rds-global.pem',
    'connect_timeout': 10,
}
redis_url = ('rediss://:' + quote(secret('redis_password'), safe='') + '@' +
             os.environ['REDIS_HOST'] + ':6379/')
CELERY_BROKER_URL = redis_url + '0?ssl_cert_reqs=required'
CELERY_RESULT_BACKEND = redis_url + '1?ssl_cert_reqs=required'
CELERY_BROKER_USE_SSL = {'ssl_cert_reqs': ssl.CERT_REQUIRED}
CELERY_REDIS_BACKEND_USE_SSL = {'ssl_cert_reqs': ssl.CERT_REQUIRED}
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# HTTP is blocked at the ALB except health unless TLS is configured. The
# localhost browser tunnel is authenticated/encrypted at the Kubernetes API.
CLOUD_HTTPS = os.getenv('CLOUD_HTTPS', 'false') == 'true'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = CLOUD_HTTPS
CSRF_COOKIE_SECURE = CLOUD_HTTPS
CSRF_TRUSTED_ORIGINS = ['https://' + os.environ['CLOUD_DOMAIN']] if CLOUD_HTTPS else []
