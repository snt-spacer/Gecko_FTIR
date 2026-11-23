"""Independent PySide6 window for controlling the GECKO WS2813 LED strip."""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QLabel,
    QPushButton,
    QLineEdit,
    QComboBox,
    QSlider,
    QSpinBox,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QMessageBox,
)

try:
    import serial
    from serial import SerialException
except ImportError:  # pyserial is installed in the application's Python environment
    serial = None
    SerialException = Exception


class LEDControlWindow(QWidget):
    """Controls an ESP32 LED firmware using newline-terminated serial commands."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.Window, True)
        self.setWindowTitle("GECKO Material | Lighting Control")
        self.setMinimumWidth(390)

        self.esp32 = None
        self.is_on = False

        self._build_ui()
        self.setStyleSheet("""
            QWidget {
                background-color: #20242b;
                color: #e8eaf0;
            }
            QPushButton {
                background-color: #354252;
                color: white;
                border: 1px solid #536276;
                padding: 9px 16px;
                border-radius: 6px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #47617b; }
            QPushButton:disabled {
                background-color: #292f38;
                color: #737d89;
                border-color: #343b45;
            }
            QLineEdit, QComboBox, QSpinBox {
                background-color: #11151a;
                color: #e8eaf0;
                border: 1px solid #49515d;
                border-radius: 5px;
                padding: 7px;
            }
            QSlider::groove:horizontal {
                height: 6px;
                background: #49515d;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #9ba9bb;
                width: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }
        """)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        title = QLabel("LIGHTING CONTROL")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #ffffff;")
        layout.addWidget(title)

        connection_layout = QGridLayout()
        connection_layout.addWidget(QLabel("ESP32 serial port:"), 0, 0)
        self.port_input = QLineEdit("COM3")
        self.port_input.setPlaceholderText("e.g. COM3")
        connection_layout.addWidget(self.port_input, 0, 1)

        self.connect_button = QPushButton("Connect")
        self.connect_button.clicked.connect(self.connect_esp32)
        connection_layout.addWidget(self.connect_button, 0, 2)
        layout.addLayout(connection_layout)

        self.connection_status = QLabel("DISCONNECTED")
        self.connection_status.setStyleSheet("color: #ffd18a; font-weight: 600;")
        layout.addWidget(self.connection_status)

        power_layout = QHBoxLayout()
        self.on_button = QPushButton("Turn ON")
        self.on_button.clicked.connect(self.turn_on)
        self.off_button = QPushButton("Turn OFF")
        self.off_button.clicked.connect(self.turn_off)
        power_layout.addWidget(self.on_button)
        power_layout.addWidget(self.off_button)
        layout.addLayout(power_layout)

        color_layout = QHBoxLayout()
        color_layout.addWidget(QLabel("LED color:"))
        self.color_combo = QComboBox()
        self.color_combo.addItems(["White", "Red", "Green", "Blue"])
        self.color_combo.currentTextChanged.connect(self.set_color)
        color_layout.addWidget(self.color_combo, 1)
        layout.addLayout(color_layout)

        brightness_layout = QGridLayout()
        brightness_layout.addWidget(QLabel("Brightness:"), 0, 0)
        self.brightness_value = QSpinBox()
        self.brightness_value.setRange(0, 255)
        self.brightness_value.setValue(80)
        brightness_layout.addWidget(self.brightness_value, 0, 1)
        self.brightness_slider = QSlider(Qt.Horizontal)
        self.brightness_slider.setRange(0, 255)
        self.brightness_slider.setValue(80)
        brightness_layout.addWidget(self.brightness_slider, 1, 0, 1, 2)
        self.brightness_slider.valueChanged.connect(
            self.brightness_value.setValue
        )

        self.brightness_value.valueChanged.connect(
            self.brightness_slider.setValue
        )

        # Send brightness only when the slider is released.
        self.brightness_slider.sliderReleased.connect(
        lambda: self.set_brightness(self.brightness_slider.value())
        )

        # Send brightness when the user finishes editing the numeric value.
        self.brightness_value.editingFinished.connect(
        lambda: self.set_brightness(self.brightness_value.value())
        )
        
        layout.addLayout(brightness_layout)

        self._set_controls_enabled(False)

    def _set_controls_enabled(self, enabled):
        self.on_button.setEnabled(enabled)
        self.off_button.setEnabled(enabled)
        self.color_combo.setEnabled(enabled)
        self.brightness_slider.setEnabled(enabled)
        self.brightness_value.setEnabled(enabled)
        self.port_input.setEnabled(not enabled)
        self.connect_button.setEnabled(not enabled)

    def _send_command(self, command):
        if self.esp32 is None or not self.esp32.is_open:
            return False
        try:
            self.esp32.write((command + "\n").encode("utf-8"))
            self.esp32.flush()
            return True
        except Exception as error:
            QMessageBox.critical(self, "Serial communication error", str(error))
            self.disconnect_esp32()
            return False

    def connect_esp32(self):
        if serial is None:
            QMessageBox.critical(
                self,
                "Missing dependency",
                "PySerial is not installed. Run: python -m pip install pyserial",
            )
            return

        port = self.port_input.text().strip()
        if not port:
            QMessageBox.warning(self, "Port required", "Enter the ESP32 COM port.")
            return

        try:
            self.esp32 = serial.Serial(port, 115200, timeout=0.5, write_timeout=0.5)
            time.sleep(2)  # Allow the ESP32 to reset after opening the serial port.
            self.is_on = False
            self.connection_status.setText(f"CONNECTED — {port}")
            self.connection_status.setStyleSheet("color: #8ee0ad; font-weight: 600;")
            self._set_controls_enabled(True)
        except Exception as error:
            self.esp32 = None
            QMessageBox.critical(self, "Connection error", f"Could not connect to {port}:\n{error}")

    def disconnect_esp32(self):
        if self.esp32 is not None:
            try:
                if self.esp32.is_open:
                    self.esp32.close()
            except Exception:
                pass
        self.esp32 = None
        self.is_on = False
        self.connection_status.setText("DISCONNECTED")
        self.connection_status.setStyleSheet("color: #ffd18a; font-weight: 600;")
        self._set_controls_enabled(False)

    def turn_on(self):
        color = self.color_combo.currentText().upper()
        if self._send_command(f"COLOR:{color}") and self._send_command("ON"):
            self.is_on = True

    def turn_off(self):
        if self._send_command("OFF"):
            self.is_on = False

    def set_color(self, color):
        # The ESP32 firmware's COLOR command also refreshes the LEDs.
        # Send it only while the strip is on to avoid turning it on unexpectedly.
        if self.is_on:
            self._send_command(f"COLOR:{color.upper()}")

    def set_brightness(self, value):
        if self.esp32 is not None and self.is_on:
            self._send_command(f"BRIGHTNESS:{int(value)}")

    def closeEvent(self, event):
        event.accept()
