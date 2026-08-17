"""
Groot Camera System
Runs on: Mac

The Mac captures camera frames.
The Windows Groot server performs face recognition.

The Mac does NOT need:
    face_recognition
    dlib

It only needs:
    OpenCV
"""

from __future__ import annotations

import base64
import time
from typing import Optional

import cv2


class Camera:

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
    ):
        self.camera_index = camera_index
        self.width = width
        self.height = height

        self.cap: Optional[cv2.VideoCapture] = None

    # =========================================================
    # START CAMERA
    # =========================================================

    def start(self) -> bool:
        """
        Start the Mac camera.
        """

        if self.cap is not None:
            return True

        print("[camera] Starting camera...")

        self.cap = cv2.VideoCapture(
            self.camera_index
        )

        if not self.cap.isOpened():

            print(
                "[camera] ERROR: "
                "Could not open camera."
            )

            self.cap = None

            return False

        self.cap.set(
            cv2.CAP_PROP_FRAME_WIDTH,
            self.width,
        )

        self.cap.set(
            cv2.CAP_PROP_FRAME_HEIGHT,
            self.height,
        )

        # Warm up camera
        for _ in range(5):
            self.cap.read()

        print(
            "[camera] Camera started."
        )

        return True

    # =========================================================
    # CAPTURE FRAME
    # =========================================================

    def capture_frame(self):
        """
        Capture one frame.

        Returns:
            OpenCV BGR frame
            None if capture fails
        """

        if self.cap is None:

            if not self.start():
                return None

        success, frame = (
            self.cap.read()
        )

        if not success:

            print(
                "[camera] Failed to capture frame."
            )

            return None

        return frame

    # =========================================================
    # JPEG
    # =========================================================

    @staticmethod
    def frame_to_base64(
        frame,
        quality: int = 80,
    ) -> Optional[str]:
        """
        Convert OpenCV frame to Base64 JPEG.
        """

        if frame is None:
            return None

        encode_params = [
            cv2.IMWRITE_JPEG_QUALITY,
            quality,
        ]

        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            encode_params,
        )

        if not success:

            print(
                "[camera] JPEG encoding failed."
            )

            return None

        return base64.b64encode(
            encoded.tobytes()
        ).decode("utf-8")

    # =========================================================
    # CAPTURE JPEG
    # =========================================================

    def capture_base64(
        self,
        quality: int = 80,
    ) -> Optional[str]:
        """
        Capture one frame and convert it
        directly to Base64 JPEG.
        """

        frame = self.capture_frame()

        if frame is None:
            return None

        return self.frame_to_base64(
            frame,
            quality=quality,
        )

    # =========================================================
    # CLOSE
    # =========================================================

    def stop(self):
        """
        Release camera.
        """

        if self.cap is not None:

            try:
                self.cap.release()

            except Exception:
                pass

            self.cap = None

        print(
            "[camera] Camera stopped."
        )

    # =========================================================
    # CONTEXT MANAGER
    # =========================================================

    def __enter__(self):
        self.start()
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):
        self.stop()


# =============================================================
# CAMERA TEST
# =============================================================

def camera_test():

    camera = Camera()

    if not camera.start():
        return

    print()
    print(
        "Camera test started."
    )
    print(
        "Press SPACE to capture."
    )
    print(
        "Press Q to quit."
    )

    try:

        while True:

            frame = camera.capture_frame()

            if frame is None:
                break

            cv2.imshow(
                "Groot Camera",
                frame,
            )

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break

            if key == ord(" "):

                image_b64 = (
                    camera.frame_to_base64(
                        frame
                    )
                )

                if image_b64:

                    print(
                        "[camera] "
                        f"Captured image: "
                        f"{len(image_b64)} bytes"
                    )

    finally:

        camera.stop()

        cv2.destroyAllWindows()


if __name__ == "__main__":
    camera_test()