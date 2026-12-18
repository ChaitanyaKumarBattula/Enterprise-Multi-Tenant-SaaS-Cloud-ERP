import os
from pathlib import Path
from urllib.parse import quote
BASE_DIR=Path(__file__).resolve().parents[2]
def secret(name):
    return (Path('/run/secrets')/name).read_text().strip()
SECRET_KEY=secret('django_key')
DEBUG=False
ALLOWED_HOSTS=['localhost','127.0.0.1','testserver']
INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.staticfiles','rest_framework','apps.core']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','apps.core.privacy_middleware.PrivateERPResponseMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth']}}]
role=os.getenv('DB_ROLE','runtime')
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':'p06_erp','HOST':os.getenv('DB_HOST','db'),'USER':'p06_'+role,'PASSWORD':secret('db_'+role),'PORT':5432,'CONN_MAX_AGE':0}}
AUTH_USER_MODEL='core.User'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
STATIC_URL='/static/'
MEDIA_ROOT=BASE_DIR/'private_media'
TIME_ZONE='Asia/Kolkata'
USE_TZ=True
SESSION_COOKIE_HTTPONLY=True
CSRF_COOKIE_HTTPONLY=True
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS='DENY'
REST_FRAMEWORK={'DEFAULT_PERMISSION_CLASSES':['rest_framework.permissions.IsAuthenticated']}
redis_url='redis://:'+quote(secret('redis_password'),safe='')+'@'+os.getenv('REDIS_HOST','redis')+':6379/'
CELERY_BROKER_URL=redis_url+'0'
CELERY_RESULT_BACKEND=redis_url+'1'
CELERY_ACCEPT_CONTENT=['json']
CELERY_TASK_SERIALIZER='json'
CELERY_RESULT_EXPIRES=60
LOGIN_URL='/login/'
LOGIN_REDIRECT_URL='/companies/'
LOGOUT_REDIRECT_URL='/'

SESSION_COOKIE_AGE=3600
SESSION_COOKIE_SAMESITE="Lax"
CSRF_COOKIE_SAMESITE="Lax"

SECURE_REFERRER_POLICY="same-origin"
