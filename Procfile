web: python manage.py migrate && python manage.py collectstatic --noinput && gunicorn jasbee_classes.wsgi --bind 0.0.0.0:$PORT --log-file -
