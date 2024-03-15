# app/embeddings.py

import os
import cv2
import numpy as np
from facenet_pytorch import MTCNN, InceptionResnetV1
from scipy.spatial.distance import cosine
import pickle
from googleapiclient.http import MediaIoBaseDownload
from googleapiclient.http import MediaIoBaseUpload
from io import BytesIO
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from models import Events
from app.auth import upload_file_to_s3
import PIL
from PIL import Image, ImageOps



# Initialize face detection and recognition models
device = 'cuda'

mtcnn = MTCNN(keep_all=True, device=device)
resnet = InceptionResnetV1(pretrained='vggface2').eval().to(device)


def preprocess_image(image_data, min_size=600):
    try:
        # Decode image data to numpy array
        image_array = np.frombuffer(image_data.getvalue(), dtype=np.uint8)
        image1 = cv2.imdecode(image_array, cv2.IMREAD_COLOR)  # Assuming it's a color image

        # Convert image to RGB color space
        image = cv2.cvtColor(image1, cv2.COLOR_BGR2RGB)

        # Resize image to meet minimum size requirement
        h, w, _ = image.shape
        if min(h, w) < min_size:
            ratio = min_size / min(h, w)
            image = cv2.resize(image, (int(w * ratio), int(h * ratio)))
        return image
    except HttpError as e:
        
        return None


def get_embeddings(image):
    faces = mtcnn(image)
    if faces is not None:
        # Ensure grayscale images have 3 channels
        if len(faces.shape) == 3:
            faces = faces.unsqueeze(0)

        # Move faces tensor to the same device as the model
        faces = faces.to(device)

        embeddings = resnet(faces).detach().cpu().numpy()
        return embeddings
    else:
        return None


def save_embeddings(drive_link, service, event_id, user_id):
    def save_embeddings_in_folder(folder_id, embeddings_dict):
        try:
            # List all files within the specified folder
            files = []
            page_token = None
            while True:
                response = service.files().list(q=f"'{folder_id}' in parents",
                                                fields='nextPageToken, files(id, name)',
                                                pageToken=page_token).execute()
                files.extend(response.get('files', []))
                page_token = response.get('nextPageToken', None)
                if page_token is None:
                    break

            for file in files:
                # Print the file ID
                print("File ID:", file['id'])

                # Download file content
                file_id = file['id']
                request = service.files().get_media(fileId=file_id)
                fh = BytesIO()
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                
                if not file['mimeType'].startswith('image/'):
                    print(f"Skipping non-image file: {file['name']}")
                    continue

                # Process the file content and extract embeddings
                try:
                    image = preprocess_image(fh)
                    embeddings = get_embeddings(image)
                    if embeddings is not None:
                        embeddings_dict[file['id']] = {
                            'name': file['name'],
                            'embeddings': embeddings
                        }
                except HttpError as e:
                    print(f"{e}")
                    continue
        
        except HttpError as e:
            # Handle the case where the folder cannot be downloaded directly
            print(f"Error downloading folder: {e}")

            # Recursively traverse subfolders
            subfolders = service.files().list(q=f"'{folder_id}' in parents and mimeType='application/vnd.google-apps.folder'",
                                              fields='files(id, name)').execute().get('files', [])
            for subfolder in subfolders:
                save_embeddings_in_folder(subfolder['id'], embeddings_dict)


    # Extract folder ID from the drive link
    folder_id = drive_link.split('/')[-1].split('?')[0]  # Extract folder ID and remove any query parameters

    all_embeddings = {}
    save_embeddings_in_folder(folder_id, all_embeddings)

    # Save embeddings to a file
    save_path = f'{user_id}_{event_id}.pkl'
    with open(save_path, 'wb') as f:
        pickle.dump(all_embeddings, f)
    
    upload_file_to_s3(save_path)
    
    event = Events.objects.get(id=event_id)
    
    event.eventemblink = save_path.split('/')[-1]
    event.save()
    
    print("Embeddings saved locally successfully at:", save_path)
    return all_embeddings

def load_embeddings(file_path):
    with open(file_path, 'rb') as f:
        all_embeddings = pickle.load(f)
        return all_embeddings

def find_similar_images_with_embeddings( target_embeddings, saved_embeddings, threshold=0.35):
    
    # saved_embeddings.seek(0)  # Reset the file pointer to the beginning
    # saved_embeddings = pickle.load(saved_embeddings)
    
    similar_images = []
    for img_name, img_data in saved_embeddings.items():
        embeddings = img_data['embeddings']
        for embedding in embeddings:
            for target_embedding in target_embeddings:
                similarity = cosine(embedding.flatten(), target_embedding.flatten())
                if similarity <= threshold:
                    img_link = f"https://drive.google.com/file/d/{img_name}/view"
                    similar_images.append((img_link, similarity))
                    print(f"Image Name: https://drive.google.com/file/d/{img_name}/view, Distance: {similarity}")
                    # if similarity < 0.24:
                        
    return similar_images
