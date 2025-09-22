from flask import Flask, render_template, request, jsonify
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired
import mysql.connector
from geventwebsocket.handler import WebSocketHandler
from gevent.pywsgi import WSGIServer
import time
import socket
import serial
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.cluster import KMeans
import numpy as np

app = Flask(__name__)
app.config['SECRET_KEY'] = 'my-bus-project-2025'  # Change this for security!

# Database connection
try:
    db = mysql.connector.connect(
        host="localhost",
        user="root",
        password="yourpassword",
        database="yourdatabase"
    )
    cursor = db.cursor()
    print("Database connection established.")
except mysql.connector.Error as err:
    print(f"Database connection failed: {err}")

# Form for roll number input
class RollForm(FlaskForm):
    roll_number = StringField('Roll Number (e.g., 21KB1A0)', validators=[DataRequired()])
    submit = SubmitField('Search')
    reload = SubmitField('Reload')

# Get Pi's IP address
def get_ip_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except:
        ip = '127.0.0.1'  # Fallback to localhost
    finally:
        s.close()
    return ip

# Generate Google Maps URL with improved centering
def get_maps_url(lat, lon):
    if lat == 0.0 and lon == 0.0:
        return "https://www.google.com/maps/embed?pb=!1m14!1m12!1m3!1d1!2d0!3d0!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!5e0!3m2!1sen!2sin!4v0"
    # Adjusted pb parameter with a smaller radius for precise centering
    url = f"https://www.google.com/maps/embed?pb=!1m14!1m12!1m3!1d1000!2d{lon}!3d{lat}!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f15!5e0!3m2!1sen!2sin!4v{int(time.time())}"
    print(f"Generated map URL: {url}")  # Debugging
    return url

# Generate external Google Maps link
def get_maps_link(lat, lon):
    return f"https://www.google.com/maps?q={lat},{lon}"

# Function to read GPS data directly
def get_gps_location():
    try:
        gps = serial.Serial('/dev/ttyS0', 9600, timeout=1)
        for _ in range(60):  # Try for 60 seconds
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
                    gps.close()
                    print(f"Raw GPS data parsed: Lat {lat:.6f}, Lon {lon:.6f}")  # Debugging
                    return lat, lon
            time.sleep(1)
        gps.close()
        print("No valid GPS fix obtained after 60 seconds")
        return 0.0, 0.0
    except Exception as e:
        print(f"GPS reading error: {e}")
        return 0.0, 0.0

# WebSocket for live location (optional)
@app.route('/ws')
def ws():
    if 'websocket' in request.environ:
        ws = request.environ['websocket']
        while True:
            lat, lon = get_gps_location()
            ws.send(f"{lat},{lon}")
            time.sleep(5)
    return ""

# Live location endpoint with direct GPS fetch
@app.route('/get_live_location')
def get_live_location():
    try:
        lat, lon = get_gps_location()
        print(f"Fetched live GPS location: Lat {lat:.6f}, Lon {lon:.6f}")  # Debugging
        if lat == 0.0 and lon == 0.0:
            print("Warning: No valid GPS fix obtained")
        map_url = get_maps_url(lat, lon)
        maps_link = get_maps_link(lat, lon)
        cursor.execute("INSERT INTO current_location (latitude, longitude) VALUES (%s, %s)", (lat, lon))
        db.commit()
        return jsonify({'latitude': lat, 'longitude': lon, 'map_url': map_url, 'maps_link': maps_link})
    except Exception as e:
        print(f"Error fetching live location: {e}")
        return jsonify({'latitude': 0.0, 'longitude': 0.0, 'map_url': get_maps_url(0.0, 0.0), 'maps_link': get_maps_link(0.0, 0.0)})

@app.route('/predict')
def predict():
    try:
        cursor.execute("SELECT timestamp, latitude, longitude FROM event_log")
        data = cursor.fetchall()
        if data:
            df = pd.DataFrame(data, columns=['timestamp', 'lat', 'lon'])
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            # Convert decimal.Decimal to float and use only lat, lon for training
            X = np.array([[float(row[1]), float(row[2])] for row in data], dtype=float)
            y = np.random.rand(len(df)) * 10  # Simulated delay as float
            model = LinearRegression().fit(X, y)
            cursor.execute("SELECT latitude, longitude FROM current_location ORDER BY timestamp DESC LIMIT 1")
            live_loc = cursor.fetchone()
            if live_loc:
                live_loc = [float(live_loc[0]), float(live_loc[1])]
            else:
                live_loc = get_gps_location()
            # Predict using only lat, lon (2 features)
            prediction = model.predict([live_loc])[0]
            print(f"Predicted Delay: {prediction:.2f} minutes")
            return f"Predicted Delay: {prediction:.2f} minutes"
        print("No prediction data available yet.")
        return "No prediction data available yet."
    except Exception as e:
        print(f"Prediction error: {e}")
        return f"Prediction error: {e}"

@app.route('/behavior/<roll_number>')
def behavior(roll_number):
    try:
        cursor.execute("SELECT timestamp, action FROM event_log WHERE roll_number = %s ORDER BY timestamp DESC", (roll_number,))
        data = cursor.fetchall()
        if data:
            df = pd.DataFrame(data, columns=['timestamp', 'action'])
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df['hour'] = df['timestamp'].dt.hour
            df['is_enter'] = df['action'] == 'enter'
            X = df[['hour', 'is_enter']].values
            kmeans = KMeans(n_clusters=2, random_state=42).fit(X)
            labels = kmeans.labels_
            behavior_pattern = "Regular" if labels.mean() > 0.5 else "Irregular"
            return f"Student Behavior: {behavior_pattern} (based on entry/exit patterns)"
        return "No behavior data available."
    except Exception as e:
        return f"Behavior analysis error: {e}"

@app.route('/', methods=['GET', 'POST'])
def index():
    form = RollForm()
    events = []
    live_loc = (0, 0)  # Default, only updated on button click
    map_url = ""  # Empty until requested
    maps_link = ""  # Empty until requested
    if form.validate_on_submit():
        roll = form.roll_number.data
        if form.submit.data:  # Search button
            cursor.execute("SELECT * FROM event_log WHERE roll_number = %s ORDER BY timestamp DESC", (roll,))
            events = cursor.fetchall()
        elif form.reload.data:  # Reload button
            events = []  # Clear events
            form.roll_number.data = ""  # Reset input
    return render_template('index.html', form=form, events=events, live_loc=live_loc, map_url=map_url, maps_link=maps_link)

if __name__ == '__main__':
    ip_address = get_ip_address()
    print(f"Bus Tracking Admin running on http://{ip_address}:5000 (local) and http://{ip_address}:5000 (network)")
    http_server = WSGIServer(('0.0.0.0', 5000), app, handler_class=WebSocketHandler)
    http_server.serve_forever()
