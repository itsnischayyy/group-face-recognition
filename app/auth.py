# app/auth.py

from flask import Blueprint, request, redirect, url_for, make_response, jsonify, current_app
from flask.wrappers import Response
from flask.globals import session
from flask_cors import cross_origin
from dotenv import load_dotenv
from google.oauth2 import id_token
from google_auth_oauthlib.flow import Flow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import jwt, json
import os
import google
import pathlib
from connect_db import insert_user_into_db, connect_db, insert_event_into_db
import requests
from bson import ObjectId
from models import Events
import boto3

# from datetime import datetime, timedelta

load_dotenv()

# os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
client_secrets_file = os.path.join(pathlib.Path(__file__).parent.parent, "credentials.json")
algorithm = os.getenv("ALGORITHM")
BACKEND_URL = os.getenv("BACKEND_URL")
FRONTEND_URL = os.getenv("FRONTEND_URL")

authenticate_user = Blueprint('authenticate_user', __name__)

SCOPES = [
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/drive.readonly",
    "openid",
]

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
# JWT_EXPIRATION_DELTA = timedelta(hours=1)

s3_client = boto3.client(
    's3',
    aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
)
S3_BUCKET_NAME = os.getenv('S3_BUCKET_NAME')  # Make sure to set this in your .env file



# Authenticate start for login or singup
@authenticate_user.route('/authenticate', methods=['POST', 'OPTIONS'])
@cross_origin(origin='https://c6c6-2405-201-200b-b005-c0f0-15c-3178-72fa.ngrok-free.app', supports_credentials=True)
def authenticate():
    flow = Flow.from_client_secrets_file(
        client_secrets_file,
        scopes=SCOPES,
        # redirect_uri=url_for('authenticate_user.auth_callback', _external=True)
        redirect_uri=('https://c6c6-2405-201-200b-b005-c0f0-15c-3178-72fa.ngrok-free.app/auth-callback')
    )
    authorization_url, state = flow.authorization_url(
        access_type='offline',  # Change to 'offline' for obtaining refresh token
        include_granted_scopes='true',
        prompt='consent'
    )
    return Response(
        response=json.dumps({'auth_url': authorization_url}),
        status=200,
        mimetype='application/json'
    )

# Oauth callback for authentication end for login or signup
@authenticate_user.route('/auth-callback')
def auth_callback():
    state = request.args.get('state', None)
    flow = Flow.from_client_secrets_file(
        client_secrets_file,
        scopes=SCOPES,
        state=state,
        # redirect_uri=url_for('authenticate_user.auth_callback', _external=True)
        redirect_uri=('https://c6c6-2405-201-200b-b005-c0f0-15c-3178-72fa.ngrok-free.app/auth-callback')
    )
    flow.fetch_token(authorization_response=request.url)
    credentials = flow.credentials
    
    
    request_session = requests.session()
    token_request = google.auth.transport.requests.Request(session=request_session)

    id_info = id_token.verify_oauth2_token(
        id_token=credentials._id_token, request=token_request,
        audience=GOOGLE_CLIENT_ID
    )
    session["google_id"] = id_info.get("sub")
    
    # removing the specific audience, as it is throwing error
    del id_info['aud']
    user_id = insert_user_into_db(
        id_info.get('name'),
        id_info.get('email'),
        id_info.get('picture')
    )
    
    print(user_id)
    
    
    jwt_token = generate_jwt(credentials, id_info, user_id)
    
    # Create response with JWT token in a cookie
    response = make_response(redirect(f"https://facerec-xt.netlify.app/login?jwt_token={jwt_token}"))
    # response = make_response(redirect("http://localhost:5173"))
    response.set_cookie('jwt_token', jwt_token, samesite="Lax")
    return response


# Define the route for retrieving user_info from the token
@authenticate_user.route('/user-info', methods=['POST'])
def get_user_info():
    
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Authorization header missing or invalid'}), 401
    
    token = auth_header.split(' ')[1]
    
    # # Check if the request contains a session cookie
    # if 'jwt_token' not in request.cookies:
    #     return jsonify({'error': 'Session cookie not found'}), 401

    # # Get the token from the session cookie
    # token = request.cookies.get('jwt_token')

    # Decode the token
    try:
        decoded_token = jwt.decode(token, JWT_SECRET_KEY, algorithms=[algorithm])
        print(decoded_token)
    except jwt.ExpiredSignatureError:
        return jsonify({'error': 'Token has expired'}), 401
    except jwt.InvalidTokenError:
        return jsonify({'error': 'Invalid token'}), 401

    # Extract user_info from the decoded token
    user_info = decoded_token.get('user_info')

    if not user_info:
        return jsonify({'error': 'User info not found in token'}), 400

    return jsonify(user_info), 200


# Endpoint for creating events
@authenticate_user.route('/create-event', methods=['POST'])
def create_event():
    try:
        
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Authorization header missing or invalid'}), 401
        
        token = auth_header.split(' ')[1]
        
        # # Check if the request contains a session cookie with JWT token
        # if 'jwt_token' not in request.cookies:
        #     return jsonify({'error': 'Session cookie not found'}), 401

        # # Get the token from the session cookie
        # token = request.cookies.get('jwt_token')

        # Get MongoDB _id using the JWT token
        user_id = get_mongodb_id_from_token(token)

        if not user_id:
            return jsonify({'error': 'Invalid or expired token'}), 401

        # Extract event details from the form data
        eventname = request.form.get('event_name')
        eventdesc = request.form.get('event_desc')
        
        insert_event_into_db(
        user_id,
        eventname,
        eventdesc
        )

        return jsonify({'message': 'Event created successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    
    
@authenticate_user.route('/event/<string:event_id>', methods=['GET'])
def get_event(event_id):
    # Check if the request contains a session cookie with JWT token
    # if 'jwt_token' not in request.cookies:
    #     return jsonify({'error': 'Session cookie not found'}), 401

    # # Get the token from the session cookie
    # token = request.cookies.get('jwt_token')

    # # Get MongoDB _id using the JWT token
    # user_id = get_mongodb_id_from_token(token)

    # if not user_id:
    #     return jsonify({'error': 'Invalid or expired token'}), 401

    try:
        # Use the user_id and event_id to query for the specific event
        # event = Events.objects(id=ObjectId(event_id), user_id=user_id).first()  
        event = Events.objects.get(id=event_id)


        if not event:
            return jsonify({'error': 'Event not found'}), 404

        # Serialize the event to JSON
        event_json = {
            'event_id': str(event.id),
            'eventname': event.eventname,
            'eventdesc': event.eventdesc,
            'eventemblink': event.eventemblink
        }

        return jsonify(event_json), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    


@authenticate_user.route('/user-events', methods=['GET'])
def get_user_events():
    
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Authorization header missing or invalid'}), 401
    
    token = auth_header.split(' ')[1]
    
    # Check if the request contains a session cookie with JWT token
    # if 'jwt_token' not in request.cookies:
    #     return jsonify({'error': 'Session cookie not found'}), 401

    # # Get the token from the session cookie
    # token = request.cookies.get('jwt_token')

    # Get MongoDB _id using the JWT token
    user_id = get_mongodb_id_from_token(token)

    if not user_id:
        return jsonify({'error': 'Invalid or expired token'}), 401

    try:
        # Use the user_id to query for all events associated with the user
        events = Events.objects(user_id=user_id)  # Assuming 'user_id' is a StringField in your Events Document

        # Serialize the query set to JSON
        events_json = []
        for event in events:
            event_dict = {
                'event_id': str(event.id),
                'eventname': event.eventname,
                'eventdesc': event.eventdesc,
                'eventemblink': event.eventemblink
            }
            events_json.append(event_dict)

        return jsonify(events_json), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    
# @authenticate_user.route('/upload/<string:event_id>', methods=['POST'])
def upload_file_to_s3(file):
    
    filename = file.split('/')[-1]
        
    if file:
        filename = f"{file}"
        # s3_client.upload_fileobj(file, S3_BUCKET_NAME, filename)
        with open(file, 'rb') as file:
            s3_client.upload_fileobj(file, S3_BUCKET_NAME, filename)

        return jsonify({"message": f"Successfully uploaded {filename} to {S3_BUCKET_NAME}."})

    return jsonify({"error": "No file provided"}), 400



# Functions Below

def generate_jwt(credentials, id_info, user_id):
    # now = datetime.utcnow()
    payload = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes,
        'user_info': id_info,
        'user_id': user_id,  # Include user ObjectId here
        # 'exp': now + JWT_EXPIRATION_DELTA
    }
    jwt_token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=algorithm)
    return jwt_token


def get_service(jwt_token):
    try:
        decoded_token = jwt.decode(jwt_token, JWT_SECRET_KEY, algorithms=[algorithm])
        credentials = Credentials(
            token=decoded_token['token'],
            refresh_token=decoded_token['refresh_token'],
            token_uri=decoded_token['token_uri'],
            client_id=decoded_token['client_id'],
            client_secret=decoded_token['client_secret'],
            scopes=decoded_token['scopes']
        )

        # Verify expiration if necessary
        # if datetime.utcnow() > decoded_token['exp']:
        #     return None

        service = build('drive', 'v3', credentials=credentials)
        return service
    except jwt.ExpiredSignatureError:
        # Handle expired token
        return None
    except jwt.InvalidTokenError:
        # Handle invalid token
        return None


def get_mongodb_id_from_token(jwt_token):
    try:
        decoded_token = jwt.decode(jwt_token, JWT_SECRET_KEY, algorithms=[algorithm])
        user_id = decoded_token.get('user_id')
        print(user_id)
        if user_id:
            return user_id
        else:
            return None
        
    except jwt.ExpiredSignatureError:
        # Handle expired token
        return None
    except jwt.InvalidTokenError:
        # Handle invalid token
        return None