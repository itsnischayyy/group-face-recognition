# app/__init__.py

from flask import Flask, request
from flask_cors import CORS
from .auth import authenticate_user
from .routes import main
from connect_db import connect_db, insert_user_into_db, insert_event_into_db

def create_app():
    app = Flask(__name__)
    app.secret_key = 'FaceRec1.0'
    app.register_blueprint(main)
    app.register_blueprint(authenticate_user)
     # Set session cookie settings
    app.config['SESSION_COOKIE_SECURE'] = True  # Requires HTTPS
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # Allow cross-site usage
    
    app.config['Access-Control-Allow-Origin'] = 'https://facerec-xt.netlify.app'
    
    connect_db()
    
    # Define allowed origins as a list
    allowed_origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://172.17.176.1:5173",
        "http://192.168.29.108:5173",
        "https://facerec-xt.netlify.app"
    ]
    
    # Enable CORS with allowed origins list
    CORS(app, supports_credentials=True, origins=allowed_origins)
    
    @app.route('/')
    def hello_world():
        return 'Welcome Hello World'
    
    return app

