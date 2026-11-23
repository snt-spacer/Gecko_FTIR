
from .led_control_window import LEDControlWindow

from datetime import datetime
import re
import threading
import cv2
import numpy as np

from PySide6.QtCore import (
    Qt,
    QTimer,
    QObject,
    QThread,
    Signal,
    Slot
)

from PySide6.QtGui import QImage, QPixmap

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QLineEdit,
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QGroupBox,
    QCheckBox,
    QFrame,
    QMessageBox
)

from processing.gecko_contact import analyze, Config
from processing.gecko_metrics import calculate_all_metrics


# ============================================================
# ANALYSIS WORKER
# ============================================================

class AnalysisWorker(QObject):

    finished = Signal(object, object, str)

    @Slot(object, object, object)
    def process(self, frame, cfg, calibration):

        try:
            results = analyze(
                frame,
                cfg,
                calibration
            )

            error_message = ""

        except Exception as error:

            results = []

            error_message = (
                f"{type(error).__name__}: {error}"
            )

        self.finished.emit(
            results,
            frame,
            error_message
        )


# ============================================================
# CAMERA THREAD
# ============================================================

class CameraThread(QThread):

    camera_ready = Signal(int, int, float, float, float)
    camera_error = Signal(str)

    def __init__(
        self,
        camera_index,
        width,
        height,
        fps,
        autofocus,
        focus,
        parent=None
    ):

        super().__init__(parent)

        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = fps
        self.autofocus = autofocus
        self.focus = focus

        self._frame_lock = threading.Lock()
        self._latest_frame = None
        self._frame_id = 0

    def get_latest_frame(self):

        with self._frame_lock:

            if self._latest_frame is None:
                return None, self._frame_id

            return self._latest_frame.copy(), self._frame_id

    def run(self):

        camera = cv2.VideoCapture(
            self.camera_index,
            cv2.CAP_DSHOW
        )

        if not camera.isOpened():

            camera.release()

            self.camera_error.emit(
                "Could not open the camera. Check the connection "
                "and camera index."
            )

            return

        camera.set(
            cv2.CAP_PROP_FOURCC,
            cv2.VideoWriter_fourcc(*"MJPG")
        )

        camera.set(
            cv2.CAP_PROP_FRAME_WIDTH,
            self.width
        )

        camera.set(
            cv2.CAP_PROP_FRAME_HEIGHT,
            self.height
        )

        camera.set(
            cv2.CAP_PROP_FPS,
            self.fps
        )

        camera.set(
            cv2.CAP_PROP_AUTOFOCUS,
            self.autofocus
        )

        camera.set(
            cv2.CAP_PROP_FOCUS,
            self.focus
        )

        camera.set(
            cv2.CAP_PROP_BUFFERSIZE,
            1
        )

        actual_width = int(
            camera.get(cv2.CAP_PROP_FRAME_WIDTH)
        )

        actual_height = int(
            camera.get(cv2.CAP_PROP_FRAME_HEIGHT)
        )

        actual_fps = camera.get(
            cv2.CAP_PROP_FPS
        )

        actual_focus = camera.get(
            cv2.CAP_PROP_FOCUS
        )

        actual_autofocus = camera.get(
            cv2.CAP_PROP_AUTOFOCUS
        )

        self.camera_ready.emit(
            actual_width,
            actual_height,
            actual_fps,
            actual_focus,
            actual_autofocus
        )

        try:

            while not self.isInterruptionRequested():

                ret, frame = camera.read()

                if not ret:
                    continue

                with self._frame_lock:

                    self._latest_frame = frame
                    self._frame_id += 1

        finally:

            camera.release()


# ============================================================
# MAIN WINDOW
# ============================================================

class MainWindow(QMainWindow):

    analysis_requested = Signal(object, object, object)

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "GECKO Material | Optical Analysis"
        )

        self.resize(1500, 950)

        # Camera
        self.camera_thread = None
        self.frame = None
        self.processed_frame = None
        self.last_displayed_frame_id = -1

        # Analysis
        self.patch_results = []
        self.metrics_data = None
        self.analysis_busy = False

        self.cfg = Config()
        self.calibration = None

        # Display controls
        self.show_patches = True
        self.show_contact = True
        self.show_engagement = True

        # Camera configuration
        self.camera_index =0
        self.camera_width = 1280
        self.camera_height = 720
        self.camera_fps = 30
        self.camera_autofocus = 0
        self.camera_focus = 525
        self.camera_distance_cm = 11.5

        self.led_window = None

        # Camera timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(
            self.update_frame
        )
        self.timer.setInterval(16)

        self._build_ui()
        self._create_analysis_thread()

    # ========================================================
    # ANALYSIS THREAD
    # ========================================================

    def _create_analysis_thread(self):

        self.analysis_thread = QThread(self)

        self.analysis_worker = AnalysisWorker()

        self.analysis_worker.moveToThread(
            self.analysis_thread
        )

        self.analysis_requested.connect(
            self.analysis_worker.process,
            Qt.QueuedConnection
        )

        self.analysis_worker.finished.connect(
            self.on_analysis_finished,
            Qt.QueuedConnection
        )

        self.analysis_thread.finished.connect(
            self.analysis_worker.deleteLater
        )

        self.analysis_thread.start()

    # ========================================================
    # LED WINDOW
    # ========================================================

    def open_led_control_window(self):

        if self.led_window is None:

            self.led_window = LEDControlWindow(self)

        self.led_window.show()
        self.led_window.raise_()
        self.led_window.activateWindow()

    # ========================================================
    # USER INTERFACE
    # ========================================================

    def _build_ui(self):

        root = QWidget()

        main_layout = QVBoxLayout(root)

        main_layout.setContentsMargins(
            20, 16, 20, 18
        )

        main_layout.setSpacing(14)

        # ----------------------------------------------------
        # HEADER
        # ----------------------------------------------------

        header_layout = QHBoxLayout()

        title = QLabel("GECKO MATERIAL")

        title.setStyleSheet("""
            font-size: 25px;
            font-weight: 700;
            color: #ffffff;
        """)

        subtitle = QLabel(
            "OPTICAL ANALYSIS | FTIR"
        )

        subtitle.setStyleSheet("""
            font-size: 13px;
            color: #9ba9bb;
            padding-left: 12px;
        """)

        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        header_layout.addStretch()

        self.status_label = QLabel(
            "CAMERA STOPPED"
        )

        self.status_label.setStyleSheet("""
            background: #493b28;
            color: #ffd18a;
            padding: 8px 14px;
            border-radius: 6px;
            font-weight: 600;
        """)

        header_layout.addWidget(
            self.status_label
        )

        main_layout.addLayout(header_layout)

        # ----------------------------------------------------
        # CAMERA CONTROLS
        # ----------------------------------------------------

        controls = QHBoxLayout()
        controls.setSpacing(12)

        self.led_button = QPushButton(
            "LED Lighting"
        )

        self.led_button.clicked.connect(
            self.open_led_control_window
        )

        self.start_button = QPushButton(
            "▶  Start Camera"
        )

        self.start_button.clicked.connect(
            self.start_camera
        )

        self.stop_button = QPushButton(
            "■  Stop Camera"
        )

        self.stop_button.clicked.connect(
            self.stop_camera
        )

        self.stop_button.setEnabled(False)

        for button in (
            self.led_button,
            self.start_button,
            self.stop_button
        ):
            button.setMinimumHeight(42)
            controls.addWidget(button)

        controls.addSpacing(20)

        self.patches_checkbox = QCheckBox(
            "Gecko Patches"
        )

        self.contact_checkbox = QCheckBox(
            "Contact"
        )

        self.engagement_checkbox = QCheckBox(
            "Engagement"
        )

        for checkbox in (
            self.patches_checkbox,
            self.contact_checkbox,
            self.engagement_checkbox
        ):
            checkbox.setChecked(True)
            controls.addWidget(checkbox)

        self.patches_checkbox.stateChanged.connect(
            self.toggle_patches
        )

        self.contact_checkbox.stateChanged.connect(
            self.toggle_contact
        )

        self.engagement_checkbox.stateChanged.connect(
            self.toggle_engagement
        )

        controls.addStretch()

        controls.addWidget(
            QLabel("Test #:")
        )

        self.test_number_input = QLineEdit()

        self.test_number_input.setPlaceholderText(
            "Enter test number"
        )

        self.test_number_input.setMaximumWidth(150)

        controls.addWidget(
            self.test_number_input
        )

        self.export_screenshot_button = QPushButton(
            "Export Screenshot"
        )

        self.export_screenshot_button.clicked.connect(
            self.export_screenshot
        )

        controls.addWidget(
            self.export_screenshot_button
        )

        main_layout.addLayout(controls)

        # ----------------------------------------------------
        # IMAGE VIEWS
        # ----------------------------------------------------

        views = QGridLayout()
        views.setSpacing(14)

        self.original_view = self._image_label(
            "Waiting for camera..."
        )

        self.processed_view = self._image_label(
            "Processed image will appear here"
        )

        views.addWidget(
            self._group(
                "ORIGINAL CAMERA FEED",
                self.original_view
            ),
            0,
            0
        )

        views.addWidget(
            self._group(
                "PROCESSED IMAGE",
                self.processed_view
            ),
            0,
            1
        )

        main_layout.addLayout(views, 1)

        # ----------------------------------------------------
        # GLOBAL MEASUREMENTS
        # ----------------------------------------------------

        measurements_title = QLabel(
            "GLOBAL MEASUREMENTS"
        )

        measurements_title.setStyleSheet("""
            font-size: 18px;
            font-weight: 700;
            color: #ffffff;
            padding: 8px 2px 2px 2px;
        """)

        main_layout.addWidget(
            measurements_title
        )

        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(12)

        self.contact_area_card, self.contact_area_value = (
            self._metric_card(
                "CONTACT AREA",
                "0.00 mm²",
                "Total detected contact area"
            )
        )

        self.engagement_area_card, self.engagement_area_value = (
            self._metric_card(
                "ENGAGEMENT AREA",
                "0.00 mm²",
                "Total detected engagement area"
            )
        )

        self.contact_card, self.contact_value = self._metric_card(
            "CONTACT",
            "0.00%",
            "Percentage of ROI in contact"
        )

        self.engagement_card, self.engagement_value = self._metric_card(
            "ENGAGEMENT",
            "0.00%",
            "Percentage of ROI engaged"
        )

        cards = [
            self.contact_area_card,
            self.engagement_area_card,
            self.contact_card,
            self.engagement_card
        ]

        for column, card in enumerate(cards):

            metrics_grid.addWidget(
                card,
                0,
                column
            )

        main_layout.addLayout(metrics_grid)

        # ----------------------------------------------------
        # INDIVIDUAL PATCH MEASUREMENTS
        # ----------------------------------------------------

        patch_title = QLabel(
            "INDIVIDUAL PATCH MEASUREMENTS"
        )

        patch_title.setStyleSheet("""
            font-size: 15px;
            font-weight: 700;
            color: #ffffff;
            padding: 6px 2px;
        """)

        main_layout.addWidget(patch_title)

        self.patch_metrics_label = QLabel(
            "Patch 1: Waiting for detection\n"
            "Patch 2: Waiting for detection"
        )

        self.patch_metrics_label.setStyleSheet("""
            background-color: #2a303a;
            border: 1px solid #414b59;
            border-radius: 8px;
            padding: 12px;
            color: #dce4ef;
            font-size: 12px;
        """)

        self.patch_metrics_label.setMinimumHeight(75)

        main_layout.addWidget(
            self.patch_metrics_label
        )

        self.setCentralWidget(root)

        # ----------------------------------------------------
        # GLOBAL STYLE
        # ----------------------------------------------------

        self.setStyleSheet("""
            QMainWindow, QWidget {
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

            QPushButton:hover {
                background-color: #47617b;
            }

            QPushButton:disabled {
                background-color: #292f38;
                color: #737d89;
                border-color: #343b45;
            }

            QCheckBox {
                spacing: 8px;
                padding: 8px;
                font-size: 13px;
            }

            QGroupBox {
                border: 1px solid #49515d;
                border-radius: 8px;
                margin-top: 10px;
                padding: 10px;
                font-weight: 600;
                color: #dce4ef;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
            }
        """)

    # ========================================================
    # IMAGE AND GROUP COMPONENTS
    # ========================================================

    def _image_label(self, text):

        label = QLabel(text)

        label.setAlignment(
            Qt.AlignCenter
        )

        label.setMinimumSize(
            450,
            300
        )

        label.setStyleSheet("""
            background-color: #11151a;
            border: 1px solid #3b414b;
            border-radius: 5px;
            color: #8995a5;
        """)

        return label

    def _group(self, title, widget):

        box = QGroupBox(title)

        layout = QVBoxLayout(box)

        layout.addWidget(widget)

        return box

    # ========================================================
    # MEASUREMENT CARD
    # ========================================================

    def _metric_card(
        self,
        title,
        initial_value,
        description
    ):

        card = QFrame()

        card.setMinimumHeight(115)

        card.setStyleSheet("""
            QFrame {
                background-color: #2a303a;
                border: 1px solid #414b59;
                border-radius: 9px;
            }
        """)

        layout = QVBoxLayout(card)

        layout.setContentsMargins(
            14, 12, 14, 12
        )

        layout.setSpacing(5)

        title_label = QLabel(title)

        title_label.setStyleSheet("""
            color: #9eacbd;
            font-size: 11px;
            font-weight: 700;
            border: none;
        """)

        value_label = QLabel(initial_value)

        value_label.setStyleSheet("""
            color: #ffffff;
            font-size: 22px;
            font-weight: 700;
            border: none;
        """)

        description_label = QLabel(description)

        description_label.setStyleSheet("""
            color: #8794a5;
            font-size: 10px;
            border: none;
        """)

        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addWidget(description_label)
        layout.addStretch()

        return card, value_label

    # ========================================================
    # SCREENSHOT EXPORT
    # ========================================================

    def export_screenshot(self):

        test_number = re.sub(
            r'[<>:"/\\|?*\x00-\x1f]',
            "_",
            self.test_number_input.text().strip()
        ).strip(" .")

        if not test_number:

            QMessageBox.warning(
                self,
                "Test number required",
                "Enter a valid test number before exporting."
            )

            return

        timestamp = datetime.now().strftime(
            "%Y-%m-%d_%H-%M-%S"
        )

        default_name = (
            f"GECKO_test-{test_number}_{timestamp}.png"
        )

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export interface screenshot",
            default_name,
            "PNG image (*.png)"
        )

        if not file_path:
            return

        if not file_path.lower().endswith(".png"):
            file_path += ".png"

        if not self.grab().save(file_path, "PNG"):

            QMessageBox.critical(
                self,
                "Export error",
                f"Could not save screenshot:\n{file_path}"
            )

            return

        QMessageBox.information(
            self,
            "Screenshot exported",
            f"Screenshot saved to:\n{file_path}"
        )

    # ========================================================
    # CAMERA
    # ========================================================

    def start_camera(self):

        if (
            self.camera_thread is not None
            and self.camera_thread.isRunning()
        ):
            return

        self.last_displayed_frame_id = -1

        self.camera_thread = CameraThread(
            camera_index=self.camera_index,
            width=self.camera_width,
            height=self.camera_height,
            fps=self.camera_fps,
            autofocus=self.camera_autofocus,
            focus=self.camera_focus,
            parent=self
        )

        self.camera_thread.camera_ready.connect(
            self.on_camera_ready
        )

        self.camera_thread.camera_error.connect(
            self.on_camera_error
        )

        self.camera_thread.start()

        self.start_button.setEnabled(False)

        self.status_label.setText(
            "STARTING CAMERA..."
        )

    @Slot(int, int, float, float, float)
    def on_camera_ready(
        self,
        width,
        height,
        fps,
        focus,
        autofocus
    ):

        print("\n========== CAMERA CONFIGURATION ==========")
        print(f"Resolution: {width} x {height}")
        print(f"FPS reported: {fps}")
        print(f"Autofocus: {autofocus}")
        print(f"Manual focus: {focus}")
        print(f"Working distance: {self.camera_distance_cm} cm")
        print("==========================================\n")

        self.status_label.setText(
            "CAMERA CONNECTED"
        )

        self.status_label.setStyleSheet("""
            background: #214b38;
            color: #8ee0ad;
            padding: 8px 14px;
            border-radius: 6px;
            font-weight: 600;
        """)

        self.stop_button.setEnabled(True)

        self.timer.start()

    @Slot(str)
    def on_camera_error(self, message):

        self.status_label.setText(
            "CAMERA ERROR"
        )

        self.start_button.setEnabled(True)

        QMessageBox.critical(
            self,
            "Camera error",
            message
        )

        self.camera_thread = None

    def stop_camera(self):

        self.timer.stop()

        if self.camera_thread is not None:

            if self.camera_thread.isRunning():

                self.camera_thread.requestInterruption()
                self.camera_thread.wait()

            self.camera_thread = None

        self.frame = None
        self.processed_frame = None
        self.patch_results = []
        self.metrics_data = None

        self.analysis_busy = False

        self.last_displayed_frame_id = -1

        self.status_label.setText(
            "CAMERA STOPPED"
        )

        self.status_label.setStyleSheet("""
            background: #493b28;
            color: #ffd18a;
            padding: 8px 14px;
            border-radius: 6px;
            font-weight: 600;
        """)

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

        self.original_view.clear()
        self.original_view.setText(
            "Waiting for camera..."
        )

        self.processed_view.clear()
        self.processed_view.setText(
            "Processed image will appear here"
        )

        self.patch_metrics_label.setText(
            "Patch 1: Waiting for detection\n"
            "Patch 2: Waiting for detection"
        )

        self.reset_metrics()

    # ========================================================
    # LIVE IMAGE ACQUISITION
    # ========================================================

    def update_frame(self):

        if self.camera_thread is None:
            return

        if not self.camera_thread.isRunning():
            return

        frame, frame_id = (
            self.camera_thread.get_latest_frame()
        )

        if frame is None:
            return

        if frame_id == self.last_displayed_frame_id:
            return

        self.last_displayed_frame_id = frame_id

        self.frame = frame

        self.show_image(
            self.original_view,
            frame
        )

        if self.analysis_busy:
            return

        self.analysis_busy = True

        self.analysis_requested.emit(
            frame.copy(),
            self.cfg,
            self.calibration
        )

    # ========================================================
    # ANALYSIS COMPLETION
    # ========================================================

    @Slot(object, object, str)
    def on_analysis_finished(
        self,
        results,
        source_frame,
        error_message
    ):

        self.analysis_busy = False

        self.processed_frame = source_frame

        if error_message:

            print(
                "Analysis error:",
                error_message
            )

            return

        self.patch_results = results

        # Calculate individual and global measurements.
        self.metrics_data = calculate_all_metrics(
            self.patch_results
        )

        self.update_processed_view()
        self.update_metrics()

    # ========================================================
    # DISPLAY TOGGLES
    # ========================================================

    def toggle_patches(self, state):

        self.show_patches = bool(state)

        self.update_processed_view()

    def toggle_contact(self, state):

        self.show_contact = bool(state)

        self.update_processed_view()

    def toggle_engagement(self, state):

        self.show_engagement = bool(state)

        self.update_processed_view()

    # ========================================================
    # MASK OVERLAY
    # ========================================================

    @staticmethod
    def apply_mask_overlay(
        image,
        mask,
        color,
        alpha=0.35
    ):

        if mask is None:
            return image

        if cv2.countNonZero(mask) == 0:
            return image

        overlay = image.copy()

        overlay[mask > 0] = color

        return cv2.addWeighted(
            overlay,
            alpha,
            image,
            1.0 - alpha,
            0
        )

    # ========================================================
    # PROCESSED IMAGE
    # ========================================================

    def update_processed_view(self):

        if self.processed_frame is None:
            return

        processed = self.processed_frame.copy()

        # ----------------------------------------------------
        # CONTACT
        # ----------------------------------------------------

        if self.show_contact:

            for patch in self.patch_results:

                processed = self.apply_mask_overlay(
                    processed,
                    patch["contact_mask"],
                    (0, 200, 0),
                    0.45
                )

        # ----------------------------------------------------
        # ENGAGEMENT
        # ----------------------------------------------------

        if self.show_engagement:

            for patch in self.patch_results:

                processed = self.apply_mask_overlay(
                    processed,
                    patch["engagement_mask"],
                    (0, 0, 255),
                    0.55
                )

        # ----------------------------------------------------
        # GECKO PATCHES
        # ----------------------------------------------------

        if self.show_patches:

            for patch in self.patch_results:

                contour = patch["contour"]

                cv2.drawContours(
                    processed,
                    [contour],
                    -1,
                    (0, 255, 255),
                    2
                )

                x, y, w, h = patch["bbox"]

                cv2.putText(
                    processed,
                    f"GECKO PATCH {patch['patch_id']}",
                    (x, max(20, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 255),
                    2,
                    cv2.LINE_AA
                )

        self.show_image(
            self.processed_view,
            processed
        )

    # ========================================================
    # MEASUREMENTS
    # ========================================================

    def reset_metrics(self):

        self.contact_area_value.setText("0.00 mm²")
        self.engagement_area_value.setText("0.00 mm²")
        self.contact_value.setText("0.00%")
        self.engagement_value.setText("0.00%")

    def update_metrics(self):

        if self.metrics_data is None:
            return

        global_metrics = self.metrics_data["global"]

        self.contact_area_value.setText(
            f"{global_metrics['contact_area_mm2']:.2f} mm²"
        )

        self.engagement_area_value.setText(
            f"{global_metrics['engagement_area_mm2']:.2f} mm²"
        )

        self.contact_value.setText(
            f"{global_metrics['contact_percentage']:.2f}%"
        )

        self.engagement_value.setText(
            f"{global_metrics['engagement_percentage']:.2f}%"
        )

        # Individual patch measurements.
        lines = []

        for patch in self.metrics_data["patches"]:

            lines.append(
                f"PATCH {patch['patch_id']} | "
                f"ROI: {patch['roi_area_mm2']:.2f} mm² | "
                f"Contact: {patch['contact_area_mm2']:.2f} mm² "
                f"({patch['contact_percentage']:.2f}%) | "
                f"Engagement: {patch['engagement_area_mm2']:.2f} mm² "
                f"({patch['engagement_percentage']:.2f}%)"
            )

        if not lines:

            lines = [
                "Patch 1: Not detected",
                "Patch 2: Not detected"
            ]

        self.patch_metrics_label.setText(
            "\n".join(lines)
        )

    # ========================================================
    # IMAGE CONVERSION AND DISPLAY
    # ========================================================

    def show_image(self, label, image):

        if image is None:
            return

        target_width = label.width()
        target_height = label.height()

        if target_width <= 0 or target_height <= 0:
            return

        image_height, image_width = image.shape[:2]

        scale = min(
            target_width / image_width,
            target_height / image_height
        )

        new_width = max(
            1,
            int(image_width * scale)
        )

        new_height = max(
            1,
            int(image_height * scale)
        )

        resized = cv2.resize(
            image,
            (new_width, new_height),
            interpolation=cv2.INTER_AREA
        )

        if len(resized.shape) == 2:

            rgb = cv2.cvtColor(
                resized,
                cv2.COLOR_GRAY2RGB
            )

        else:

            rgb = cv2.cvtColor(
                resized,
                cv2.COLOR_BGR2RGB
            )

        h, w, channels = rgb.shape

        qimage = QImage(
            rgb.data,
            w,
            h,
            channels * w,
            QImage.Format.Format_RGB888
        ).copy()

        pixmap = QPixmap.fromImage(qimage)

        label.setPixmap(pixmap)

    # ========================================================
    # WINDOW RESIZE
    # ========================================================

    def resizeEvent(self, event):

        super().resizeEvent(event)

        if self.frame is not None:

            self.show_image(
                self.original_view,
                self.frame
            )

        if self.processed_frame is not None:

            self.update_processed_view()

    # ========================================================
    # SAFE SHUTDOWN
    # ========================================================

    def closeEvent(self, event):

        self.stop_camera()

        if self.analysis_thread.isRunning():

            self.analysis_thread.quit()
            self.analysis_thread.wait()

        if self.led_window is not None:

            self.led_window.disconnect_esp32()

        event.accept()
