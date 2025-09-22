import RPi.GPIO as GPIO
GPIO.setwarnings(False)  # Suppress GPIO warnings
from mfrc522 import SimpleMFRC522
import serial
import mysql.connector
import time
import requests
import threading

# Initialize RFID reader
reader = SimpleMFRC522()

# Initialize GPS
gps = serial.Serial('/dev/ttyS0', 9600, timeout=1)

# Database connection
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="yourpassword",
    database="yourdatabase"
)
cursor = db.cursor()

# SMS API details (Twilio free trial - replace with your actual credentials if needed)
SMS_API_URL = "your twilio api url"
SMS_AUTH_TOKEN = "your twilio auth token"
SMS_FROM_NUMBER = "your twilio from number"

# Track the last action for each roll number
action_state = {}  # Dictionary to store {roll_number: "enter" or "exit"}

def get_gps_location():
    for _ in range(60):
        line = gps.readline().decode('utf-8', errors='ignore').strip()
        if line.startswith('$GPGGA'):
            parts = line.split(',')
            if len(parts) > 5 and parts[2] and parts[4]:
                lat = float(parts[2]) / 100
                lat_deg = int(lat)
                lat_min = (lat - lat_deg) * 100
                lat = lat_deg + (lat_min / 60)
                if parts[3] == 'S':
                    lat = -lat
                lon = float(parts[4]) / 100
                lon_deg = int(lon)
                lon_min = (lon - lon_deg) * 100
                lon = lon_deg + (lon_min / 60)
                if parts[5] == 'W':
                    lon = -lon
                return lat, lon
        time.sleep(1)
    return 0.0, 0.0

def send_sms(phone_number, message):
    data = {"To": phone_number, "From": SMS_FROM_NUMBER, "Body": message}
    auth = ("your_account_sid", SMS_AUTH_TOKEN)
    response = requests.post(SMS_API_URL, data=data, auth=auth)
    return response.status_code == 201

def update_live_location():
    while True:
        lat, lon = get_gps_location()
        if lat != 0.0 or lon != 0.0:  # Only update if valid
            try:
                cursor.execute("INSERT INTO current_location (latitude, longitude) VALUES (%s, %s)", (lat, lon))
                db.commit()
                print(f"Updated live bus location: Lat {lat:.6f}, Lon {lon:.6f}")
            except Exception as e:
                print(f"Error updating live bus location: {e}")
        time.sleep(5)  # Update every 5 seconds

print("Bus system started. Waiting for RFID scans...")
print("First scan of a card = 'enter', second scan = 'exit'.")

try:
    # Start live location update thread
    threading.Thread(target=update_live_location, daemon=True).start()

    while True:
        # RFID read with error handling
        try:
            id, text = reader.read()
            rfid_tag = text.strip()
            print(f"RFID Tag ID (Serial Number): {id}")
            print(f"Roll Number: {rfid_tag}")
        except Exception as e:
            print(f"Error reading RFID: {e}")
            rfid_tag = ""

        if rfid_tag:
            # Determine action based on previous state
            if rfid_tag not in action_state:
                action_state[rfid_tag] = "enter"  # First scan is enter
            else:
                action_state[rfid_tag] = "exit" if action_state[rfid_tag] == "enter" else "enter"  # Toggle

            query = "SELECT name, parent_phone FROM students WHERE roll_number = %s"
            cursor.execute(query, (rfid_tag,))
            result = cursor.fetchone()

            if result:
                name, phone_number = result
                print(f"Found student: {name}, Phone: {phone_number}")

                lat, lon = get_gps_location()
                if lat == 0.0 and lon == 0.0:
                    print("No GPS fix, skipping SMS and log")
                    continue

                map_link = f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}"
                message = f"Student {name} {action_state[rfid_tag]}ed the bus. View: {map_link}"

                if send_sms(phone_number, message):
                    print("SMS sent successfully")
                else:
                    print("Failed to send SMS")

                log_query = "INSERT INTO event_log (roll_number, action, latitude, longitude) VALUES (%s, %s, %s, %s)"
                cursor.execute(log_query, (rfid_tag, action_state[rfid_tag], lat, lon))
                db.commit()
                print("Event logged in database")
            else:
                print(f"No student found with roll_number: {rfid_tag}")
        else:
            print("No valid roll number read")

        time.sleep(1)
except KeyboardInterrupt:
    print("Stopped by user")
finally:
    gps.close()
    cursor.close()
    db.close()
    GPIO.cleanup()
