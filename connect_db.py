# connect_db.py

from dotenv import load_dotenv
from mongoengine import connect
from models import User, Events
import uuid
import os

def connect_db():
    try:
        load_dotenv()
        connect(host=os.getenv("CLUSTER_URL"))
        print("Database cluster connected")
    except Exception as e:
        print(e.args)

def insert_user_into_db(username, email, picture):
    try:
        user_id = None
        try:
            user = User.objects.get(username=username)
            user_id = str(user.id)  # Convert ObjectId to string
            print({"_id": user_id, "message": "User already exists"})
            return user_id  # Return the user's ObjectId
        except User.DoesNotExist:
            new_user = User(
                username=username, 
                uuid=uuid.uuid4().hex,
                email=email,
                picture=picture
            )
            new_user.save()
            user_id = str(new_user.id)  # Convert ObjectId to string
            print({"_id": user_id, "message": "User created"})
        return user_id  # Return the user's ObjectId
    except Exception as e:
        print({"error": e.args})
        return None
    
    
def insert_event_into_db(user_id, eventname, eventdesc):
    # try:
        # Convert user_uuid string to a UUID object, assuming user_uuid is in a valid UUID format
        # user_uuid_obj = uuid.UUID(user_uuid)

        # Create and save the new event
        new_event = Events(
            user_id=user_id,
            eventname=eventname,
            eventdesc=eventdesc
        )
        new_event.save()

        # Convert the event's ObjectId to string and return it along with a message
        event_id = str(new_event.id)  # Convert ObjectId to string
        print({"_id": event_id, "message": "Event created"})
        return event_id  # Return the event's ObjectId as a string
    
    # except Exception as e:
    #     print({"error": e.args})
    #     return None
