"""
Groot - Continuous Camera System
Runs on: Mac

The Mac captures camera frames.
Windows performs face detection and recognition.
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
    # START
    # =========================================================

    def start(self) -> bool:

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

        # Warm up
        for _ in range(10):
            self.cap.read()

        print("[camera] Camera started.")

        return True

    # =========================================================
    # CAPTURE
    # =========================================================

    def capture_frame(self):

        if self.cap is None:

            if not self.start():
                return None

        success, frame = self.cap.read()

        if not success:
            return None

        return frame

    # =========================================================
    # BASE64
    # =========================================================

    @staticmethod
    def frame_to_base64(
        frame,
        quality: int = 80,
    ) -> Optional[str]:

        if frame is None:
            return None

        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            [
                cv2.IMWRITE_JPEG_QUALITY,
                quality,
            ],
        )

        if not success:
            return None

        return base64.b64encode(
            encoded.tobytes()
        ).decode("utf-8")

    # =========================================================
    # CAPTURE BASE64
    # =========================================================

    def capture_base64(
        self,
        quality: int = 80,
    ) -> Optional[str]:

        frame = self.capture_frame()

        if frame is None:
            return None

        return self.frame_to_base64(
            frame,
            quality,
        )

    # =========================================================
    # CONTINUOUS FRAME GENERATOR
    # =========================================================

    def frames(
        self,
        interval: float = 0.1,
        quality: int = 75,
    ):
        """
        Continuously capture frames.

        interval:
            Time between yielded frames.

        Example:
            0.1 = approximately 10 FPS.
        """

        if self.cap is None:
            self.start()

        while self.cap is not None:

            frame = self.capture_frame()

            if frame is not None:

                image_b64 = (
                    self.frame_to_base64(
                        frame,
                        quality,
                    )
                )

                if image_b64:
                    yield image_b64

            time.sleep(interval)

    # =========================================================
    # STOP
    # =========================================================

    def stop(self):

        if self.cap is not None:

            try:
                self.cap.release()
            except Exception:
                pass

            self.cap = None

        print("[camera] Camera stopped.")


if __name__ == "__main__":

    camera = Camera()

    if not camera.start():
        raise SystemExit(1)

    print()
    print("Camera test running.")
    print("Press Q to quit.")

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

    finally:

        camera.stop()
        cv2.destroyAllWindows()