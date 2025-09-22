CREATE DATABASE bus_tracking;
USE bus_tracking;

CREATE TABLE students (
    rfid_tag VARCHAR(20) PRIMARY KEY,
    name VARCHAR(100),
    parent_phone VARCHAR(15)
);

CREATE TABLE event_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    rfid_tag VARCHAR(20),
    action VARCHAR(10),
    location VARCHAR(100)
);

INSERT INTO students (rfid_tag, name, parent_phone) VALUES
('yourrollnumber', 'yourname', 'yourparentphonenumber'),
('yourrollnumber', 'yourname', 'yourparentphonenumber'),
('yourrollnumber', 'yourname', 'yourparentphonenumber'),
('yourrollnumber', 'yourname', 'yourparentphonenumber'),
('yourrollnumber', 'yourname', 'yourparentphonenumber');

EXIT;