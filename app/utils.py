# utils.py
import cv2
import numpy as np
from facenet_pytorch import MTCNN, InceptionResnetV1
from scipy.spatial.distance import cosine
import pickle

# Initialize face detection and recognition models
device = 'cuda'

mtcnn = MTCNN(keep_all=True, device=device)
resnet = InceptionResnetV1(pretrained='vggface2').eval().to(device)

def preprocess_image(image_data, min_size=600):
    # Decode image data to numpy array
    image_array = np.frombuffer(image_data.getvalue(), dtype=np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)  # Assuming it's a color image

    # Resize image to meet minimum size requirement
    h, w, _ = image.shape
    if min(h, w) < min_size:
        ratio = min_size / min(h, w)
        image = cv2.resize(image, (int(w * ratio), int(h * ratio)))

    return image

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
