
from app import app
from database import init_db

# Initialize database before Gunicorn serves requests
init_db()
