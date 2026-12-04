import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'polar_desk.settings')
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
