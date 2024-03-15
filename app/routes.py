# app/routes.py

from flask import Blueprint, request, jsonify, session
from app.embeddings import save_embeddings, preprocess_image, get_embeddings, find_similar_images_with_embeddings
from app.auth import get_service, get_mongodb_id_from_token
from googleapiclient.http import MediaIoBaseDownload
from io import BytesIO
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
import pickle
import boto3
import os
from dotenv import load_dotenv
from bson import ObjectId
from models import Events
from connect_db import insert_user_into_db, connect_db, insert_event_into_db

main = Blueprint('main', __name__)


s3_client = boto3.client(
    's3',
    aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
)
S3_BUCKET_NAME = os.getenv('S3_BUCKET_NAME')  # Make sure to set this in your .env file


@main.route('/authed')
def index():
    return jsonify({"message": "You are authenticated and authorized."})


@main.route('/save_embeddings/<string:event_id>', methods=['POST'])
def save_embeddings_api(event_id):
    # event_name = request.form['event_name']
    drive_link = request.form['drive_link']
    
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Authorization header missing or invalid'}), 401
    
    jwt_token = auth_header.split(' ')[1]
    
    # jwt_token = request.cookies.get('jwt_token')
    
    user_id = get_mongodb_id_from_token(jwt_token)
        
    event = Events.objects.get(id=event_id)
    
    event.driveLink = drive_link
    event.save()
    
    # Implement authentication logic
    service = get_service(jwt_token)
    if service:
        # Call save_embeddings function passing appropriate arguments
        # print(drive_link)
        # print(event_id)
        save_embeddings(drive_link, service, event_id, user_id)
        return jsonify({"message": "Embeddings saved successfully."})
    else:
        return jsonify({"error": "Failed to authenticate."})


@main.route('/find_similar_images', methods=['POST'])
def find_similar_images_api():
    target_image_link = request.form['target_image_link']
    embeddings_file_key = request.form['embeddings_file_key']
    
    # jwt_token = request.cookies.get('jwt_token')
    
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Authorization header missing or invalid'}), 401
    
    jwt_token = auth_header.split(' ')[1]
    
    # save_folder = 'FaceRec/similar_images' 
    print("jwt_token",jwt_token)
    
    service = get_service(jwt_token)
    if service:
        # Extract file ID from the target image link
        file_id = target_image_link.split('/')[-2]
        
        # Download and preprocess the target image
        target_image_request = service.files().get_media(fileId=file_id)
        target_image_fh = BytesIO()
        target_image_downloader = MediaIoBaseDownload(target_image_fh, target_image_request)
        done = False
        while not done:
            status, done = target_image_downloader.next_chunk()

        # Extract embeddings of the target image
        target_image = preprocess_image(target_image_fh)
        target_embeddings = get_embeddings(target_image)

        # # Fetch embeddings file content directly from Drive
        # embeddings_file_id = embeddings_file_link.split('/')[-2]
        # embeddings_file_request = service.files().get_media(fileId=embeddings_file_id)
        # embeddings_file_fh = BytesIO()
        # embeddings_file_downloader = MediaIoBaseDownload(embeddings_file_fh, embeddings_file_request)
        # done = False
        # while not done:
        #     status, done = embeddings_file_downloader.next_chunk()

        # # Reset the file pointer to the beginning
        # embeddings_file_fh.seek(0)

        # # Deserialize embeddings from the file content
        # saved_embeddings = pickle.load(embeddings_file_fh)
        
        
        response = s3_client.get_object(Bucket=S3_BUCKET_NAME, Key=embeddings_file_key)
        embeddings_file_content = response['Body'].read()

        # Deserialize embeddings from the file content
        saved_embeddings = pickle.loads(embeddings_file_content)

        # Find similar images using embeddings
        similar_images = find_similar_images_with_embeddings(target_embeddings, saved_embeddings)
        
        return jsonify({"similar_images": similar_images})
    else:
        return jsonify({"error": "Failed to authenticate."})

    
    
@main.route('/find_similar_photo/<string:event_id>', methods=['POST'])
def find_similar_photo_api(event_id):
    
    # target_image_link = request.form['target_image_link']
    
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    # No need to save the file to the server
    image_data = file.read()
    
    
    event = Events.objects.get(id=ObjectId(event_id))  # Adjust if your ID format is different
    if not event:
        return jsonify({"error": "Event not found"}), 404
    print("event id found", event)
    # Assuming the eventemblink field stores the embeddings file key
    embeddings_file_key = event.eventemblink
    
    target_image = preprocess_image(BytesIO(image_data))
    target_embeddings = get_embeddings(target_image)
    
    # Download the embeddigns from the s3
    response = s3_client.get_object(Bucket=S3_BUCKET_NAME, Key=embeddings_file_key)
    embeddings_file_content = response['Body'].read()
    
    print("Response Received from S3", response)

    # Deserialize embeddings from the file content
    saved_embeddings = pickle.loads(embeddings_file_content)

    # Find similar images using embeddings
    similar_images = find_similar_images_with_embeddings(target_embeddings, saved_embeddings)
    
    return jsonify({"similar_images": similar_images})

    # else:
    #     return jsonify({"error": "Failed to authenticate."})
    



# @main.route('/find_similar_images', methods=['POST'])
# def find_similar_images_api():
#     target_image_link = request.form['target_image_link']
#     save_folder = 'FaceRec/similar_images' 
    
#     service = get_service()
#     if service:
#         # Extract file ID from the target image link
#         file_id = target_image_link.split('/')[-2]
        
#         # Download and preprocess the target image
#         target_image_request = service.files().get_media(fileId=file_id)
#         target_image_fh = BytesIO()
#         target_image_downloader = MediaIoBaseDownload(target_image_fh, target_image_request)
#         done = False
#         while not done:
#             status, done = target_image_downloader.next_chunk()

#         # Extract embeddings of the target image
#         target_image = preprocess_image(target_image_fh)
#         target_embeddings = get_embeddings(target_image)

#         # Access the saved embeddings file in FaceRec folder
#         saved_embeddings_file_id = None
#         root_files = service.files().list(q="mimeType!='application/vnd.google-apps.folder' and trashed=false").execute()
#         for file in root_files.get('files', []):
#             if file['name'] == 'saved_embeddings.pkl':
#                 saved_embeddings_file_id = file['id']
#                 break

#         if saved_embeddings_file_id:
#             saved_embeddings_request = service.files().get_media(fileId=saved_embeddings_file_id)
#             saved_embeddings_fh = BytesIO()
#             saved_embeddings_downloader = MediaIoBaseDownload(saved_embeddings_fh, saved_embeddings_request)
#             done = False
#             while not done:
#                 status, done = saved_embeddings_downloader.next_chunk()

#             # Reset the file pointer to the beginning
#             saved_embeddings_fh.seek(0)

#             # Find similar images using embeddings
#             similar_images = find_similar_images_with_embeddings(service, target_embeddings, saved_embeddings_fh, save_folder)
#             return jsonify({"similar_images": similar_images})
#         else:
#             return jsonify({"error": "saved_embeddings.pkl file not found."})

#     else:
#         return jsonify({"error": "Failed to authenticate."})

