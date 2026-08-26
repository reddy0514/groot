"""
Groot - Advanced Face Recognizer

Runs on:
    Windows laptop / server

Responsibilities:
    - Face enrollment
    - Face recognition
    - Image validation
    - Image quality checking
    - Duplicate detection
    - Multiple samples per person
    - Confidence scoring
    - Database persistence
    - Database backup
    - Person management

The Mac client only needs to capture an image and send
it as Base64 JPEG data.

The Windows server performs the actual face recognition.
"""

import base64
import os
import pickle
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import face_recognition
import numpy as np

from config import (
    BACKUP_DIR,
    DUPLICATE_TOLERANCE,
    ENCODINGS_PATH,
    FACE_TOLERANCE,
    MAX_BRIGHTNESS,
    MAX_SAMPLES_PER_PERSON,
    MIN_BLUR_SCORE,
    MIN_BRIGHTNESS,
    MIN_FACE_HEIGHT,
    MIN_FACE_WIDTH,
    MIN_IMAGE_HEIGHT,
    MIN_IMAGE_WIDTH,
    RECOGNITION_CACHE_SECONDS,
)


class FaceRecognizer:

    def __init__(
        self,
        encodings_path: Path = ENCODINGS_PATH,
        tolerance: float = FACE_TOLERANCE,
    ):
        self.encodings_path = Path(encodings_path)
        self.tolerance = tolerance

        self.known_encodings: List[np.ndarray] = []
        self.known_names: List[str] = []

        self._lock = threading.RLock()

        # Cache
        self._last_recognition = None
        self._last_recognition_time = 0.0

        self.encodings_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._load()

    # ========================================================
    # DATABASE
    # ========================================================

    def _load(self):
        """
        Load known face encodings from disk.
        """

        if not self.encodings_path.exists():
            print("[face] No face database found.")
            print("[face] Waiting for enrollment.")
            return

        try:
            with open(
                self.encodings_path,
                "rb",
            ) as file:

                data = pickle.load(file)

            encodings = data.get(
                "encodings",
                [],
            )

            names = data.get(
                "names",
                [],
            )

            if len(encodings) != len(names):
                print(
                    "[face] ERROR: "
                    "Database is inconsistent."
                )
                return

            self.known_encodings = encodings
            self.known_names = names

            people = sorted(
                set(names)
            )

            print(
                f"[face] Loaded "
                f"{len(names)} samples "
                f"for {len(people)} people."
            )

            if people:
                print(
                    f"[face] People: {people}"
                )

        except Exception as exc:
            print(
                f"[face] Failed to load database: "
                f"{exc}"
            )

    def _save(self):
        """
        Atomically save database.

        Prevents corruption if the program crashes
        during writing.
        """

        self.encodings_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        data = {
            "version": 2,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "encodings": self.known_encodings,
            "names": self.known_names,
        }

        fd, temp_path = tempfile.mkstemp(
            prefix="known_faces_",
            suffix=".tmp",
            dir=str(
                self.encodings_path.parent
            ),
        )

        try:

            with os.fdopen(
                fd,
                "wb",
            ) as file:

                pickle.dump(
                    data,
                    file,
                    protocol=pickle.HIGHEST_PROTOCOL,
                )

            Path(temp_path).replace(
                self.encodings_path
            )

        except Exception:

            try:
                os.close(fd)
            except Exception:
                pass

            raise

        finally:

            temp_file = Path(temp_path)

            if temp_file.exists():
                try:
                    temp_file.unlink()
                except Exception:
                    pass

    def _backup(self):
        """
        Create a backup before modifying the database.
        """

        if not self.encodings_path.exists():
            return

        try:

            BACKUP_DIR.mkdir(
                parents=True,
                exist_ok=True,
            )

            timestamp = datetime.now().strftime(
                "%Y%m%d_%H%M%S"
            )

            backup_path = (
                BACKUP_DIR
                / f"known_faces_{timestamp}.pkl"
            )

            backup_path.write_bytes(
                self.encodings_path.read_bytes()
            )

            print(
                f"[face] Backup created: "
                f"{backup_path.name}"
            )

        except Exception as exc:

            print(
                f"[face] Backup failed: {exc}"
            )

    # ========================================================
    # IMAGE DECODING
    # ========================================================

    @staticmethod
    def _decode_image(
        image_b64: str,
    ) -> Optional[np.ndarray]:
        """
        Base64 JPEG -> OpenCV BGR image.
        """

        try:

            if not image_b64:
                return None

            # Supports:
            # data:image/jpeg;base64,...
            if "," in image_b64:

                image_b64 = image_b64.split(
                    ",",
                    1,
                )[1]

            image_b64 = image_b64.strip()

            image_bytes = base64.b64decode(
                image_b64,
                validate=True,
            )

            if not image_bytes:
                return None

            array = np.frombuffer(
                image_bytes,
                dtype=np.uint8,
            )

            image = cv2.imdecode(
                array,
                cv2.IMREAD_COLOR,
            )

            return image

        except Exception as exc:

            print(
                f"[face] Image decode failed: "
                f"{exc}"
            )

            return None

    # ========================================================
    # IMAGE QUALITY
    # ========================================================

    @staticmethod
    def _image_quality(
        frame: np.ndarray,
    ) -> Dict[str, Any]:
        """
        Calculate image quality metrics.
        """

        height, width = frame.shape[:2]

        gray = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2GRAY,
        )

        blur_score = float(
            cv2.Laplacian(
                gray,
                cv2.CV_64F,
            ).var()
        )

        brightness = float(
            np.mean(gray)
        )

        valid_size = (
            width >= MIN_IMAGE_WIDTH
            and height >= MIN_IMAGE_HEIGHT
        )

        valid_blur = (
            blur_score >= MIN_BLUR_SCORE
        )

        valid_brightness = (
            MIN_BRIGHTNESS
            <= brightness
            <= MAX_BRIGHTNESS
        )

        valid = (
            valid_size
            and valid_blur
            and valid_brightness
        )

        reason = "ok"

        if not valid_size:
            reason = "image_too_small"

        # Check brightness before blur: a very dark (or
        # blown-out) frame naturally produces near-zero
        # Laplacian variance regardless of actual focus, so
        # checking blur first was mislabeling bad lighting
        # as "image_too_blurry".
        elif not valid_brightness:
            reason = "bad_lighting"

        elif not valid_blur:
            reason = "image_too_blurry"

        return {
            "valid": valid,
            "reason": reason,
            "width": width,
            "height": height,
            "blur_score": round(
                blur_score,
                2,
            ),
            "brightness": round(
                brightness,
                2,
            ),
        }

    # ========================================================
    # FACE DETECTION
    # ========================================================

    @staticmethod
    def _find_faces(
        frame: np.ndarray,
    ):
        """
        Detect faces and generate encodings.
        """

        rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB,
        )

        locations = face_recognition.face_locations(
            rgb,
            model="hog",
        )

        encodings = face_recognition.face_encodings(
            rgb,
            locations,
        )

        return locations, encodings

    @staticmethod
    def _face_area(
        location,
    ) -> int:

        top, right, bottom, left = location

        width = right - left
        height = bottom - top

        return max(
            0,
            width * height,
        )

    @staticmethod
    def _face_dimensions(
        location,
    ):

        top, right, bottom, left = location

        return (
            right - left,
            bottom - top,
        )

    # ========================================================
    # PERSON HELPERS
    # ========================================================

    def _count_for(
        self,
        name: str,
    ) -> int:

        return sum(
            1
            for current_name in self.known_names
            if current_name == name
        )

    @staticmethod
    def _validate_name(
        name: str,
    ) -> str:

        if not isinstance(
            name,
            str,
        ):
            raise ValueError(
                "Name must be a string."
            )

        name = name.strip()

        if not name:
            raise ValueError(
                "Name cannot be empty."
            )

        if len(name) > 50:
            raise ValueError(
                "Name is too long."
            )

        allowed = (
            "abcdefghijklmnopqrstuvwxyz"
            "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            "0123456789"
            " -_'"
        )

        if any(
            char not in allowed
            for char in name
        ):
            raise ValueError(
                "Name contains unsupported characters."
            )

        return name

    # Words used elsewhere as status/sentinel values
    # (e.g. in identify()'s result dict and in main.py's
    # security branching). Enrolling a real person under one
    # of these makes a recognized match indistinguishable
    # from "not recognized" -- see enroll().
    _RESERVED_NAMES = {
        "unknown",
        "no_face",
        "error",
        "no_known_faces",
        "camera_error",
        "invalid_image",
        "encoding_failed",
    }

    # ========================================================
    # CONFIDENCE
    # ========================================================

    @staticmethod
    def _distance_to_score(
        distance: float,
    ) -> float:
        """
        Convert face distance to a similarity score.

        This is NOT a calibrated probability.
        """

        score = 1.0 - (
            distance / 0.8
        )

        return max(
            0.0,
            min(
                1.0,
                score,
            ),
        )

    # ========================================================
    # ENROLL
    # ========================================================

    def enroll(
        self,
        name: str,
        image_b64: str,
    ) -> Dict[str, Any]:
        """
        Enroll one face sample.
        """

        name = self._validate_name(
            name
        )

        if name.lower() in self._RESERVED_NAMES:

            raise ValueError(
                f"'{name}' is a reserved word and "
                "cannot be used as a person's name."
            )

        frame = self._decode_image(
            image_b64
        )

        if frame is None:

            return {
                "success": False,
                "status": "invalid_image",
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        quality = self._image_quality(
            frame
        )

        if not quality["valid"]:

            return {
                "success": False,
                "status": "poor_quality",
                "reason": quality["reason"],
                "quality": quality,
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        locations, encodings = (
            self._find_faces(frame)
        )

        if not locations:

            return {
                "success": False,
                "status": "no_face",
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        # Enrollment requires exactly one face.
        if len(locations) > 1:

            return {
                "success": False,
                "status": "multiple_faces",
                "faces_detected": len(
                    locations
                ),
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        location = locations[0]

        face_width, face_height = (
            self._face_dimensions(
                location
            )
        )

        if (
            face_width < MIN_FACE_WIDTH
            or face_height < MIN_FACE_HEIGHT
        ):

            return {
                "success": False,
                "status": "face_too_small",
                "face_width": face_width,
                "face_height": face_height,
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        if not encodings:

            return {
                "success": False,
                "status": "encoding_failed",
                "name": name,
                "samples": self._count_for(
                    name
                ),
            }

        new_encoding = encodings[0]

        with self._lock:

            current_count = self._count_for(
                name
            )

            if (
                current_count
                >= MAX_SAMPLES_PER_PERSON
            ):

                return {
                    "success": False,
                    "status": "sample_limit_reached",
                    "name": name,
                    "samples": current_count,
                }

            # ----------------------------------------------
            # Duplicate detection
            # ----------------------------------------------

            if self.known_encodings:

                distances = (
                    face_recognition.face_distance(
                        self.known_encodings,
                        new_encoding,
                    )
                )

                closest_idx = int(
                    np.argmin(
                        distances
                    )
                )

                closest_distance = float(
                    distances[
                        closest_idx
                    ]
                )

                closest_name = (
                    self.known_names[
                        closest_idx
                    ]
                )

                if (
                    closest_distance
                    <= DUPLICATE_TOLERANCE
                ):

                    return {
                        "success": False,
                        "status": "duplicate_face",
                        "existing_name": (
                            closest_name
                        ),
                        "distance": round(
                            closest_distance,
                            4,
                        ),
                        "name": name,
                        "samples": current_count,
                    }

            # ----------------------------------------------
            # Save
            # ----------------------------------------------

            self._backup()

            self.known_encodings.append(
                new_encoding
            )

            self.known_names.append(
                name
            )

            self._save()

            new_count = self._count_for(
                name
            )

        print(
            f"[face] Enrolled '{name}' "
            f"sample #{new_count}"
        )

        return {
            "success": True,
            "status": "enrolled",
            "name": name,
            "samples": new_count,
            "quality": quality,
        }

    # ========================================================
    # IDENTIFICATION
    # ========================================================

    def identify(
        self,
        image_b64: str,
    ) -> Dict[str, Any]:
        """
        Identify the largest face.
        """

        if not self.known_encodings:

            return {
                "success": False,
                "status": "no_known_faces",
                "name": "unknown",
                "confidence": 0.0,
            }

        # ----------------------------------------------
        # Cache
        # ----------------------------------------------

        now = time.time()

        if (
            self._last_recognition is not None
            and (
                now
                - self._last_recognition_time
            )
            < RECOGNITION_CACHE_SECONDS
        ):

            return self._last_recognition

        frame = self._decode_image(
            image_b64
        )

        if frame is None:

            return {
                "success": False,
                "status": "invalid_image",
                "name": "unknown",
                "confidence": 0.0,
            }

        locations, encodings = (
            self._find_faces(frame)
        )

        if not locations:

            result = {
                "success": True,
                "status": "no_face",
                "name": "no_face",
                "confidence": 0.0,
            }

            self._update_cache(
                result
            )

            return result

        if not encodings:

            result = {
                "success": False,
                "status": "encoding_failed",
                "name": "unknown",
                "confidence": 0.0,
            }

            self._update_cache(
                result
            )

            return result

        # ----------------------------------------------
        # Select largest face
        # ----------------------------------------------

        areas = [
            self._face_area(location)
            for location in locations
        ]

        largest_idx = int(
            np.argmax(areas)
        )

        target_encoding = encodings[
            largest_idx
        ]

        # ----------------------------------------------
        # Compare
        # ----------------------------------------------

        with self._lock:

            distances = (
                face_recognition.face_distance(
                    self.known_encodings,
                    target_encoding,
                )
            )

            distances = np.asarray(
                distances
            )

            sorted_indices = np.argsort(
                distances
            )

            best_idx = int(
                sorted_indices[0]
            )

            best_distance = float(
                distances[best_idx]
            )

            best_name = self.known_names[
                best_idx
            ]

            # ------------------------------------------------
            # Margin must be computed against the closest
            # match belonging to a DIFFERENT person, not just
            # the 2nd-nearest sample overall. With multiple
            # samples enrolled for the same person, the
            # 2nd-nearest sample is very often another photo
            # of that same person -- comparing best_name to
            # itself makes the margin shrink for no reason
            # and causes correct matches to be rejected.
            # ------------------------------------------------

            second_distance = None

            for idx in sorted_indices[1:]:

                candidate_name = self.known_names[
                    int(idx)
                ]

                if candidate_name != best_name:

                    second_distance = float(
                        distances[int(idx)]
                    )

                    break

        score = self._distance_to_score(
            best_distance
        )

        if second_distance is not None:

            margin = (
                second_distance
                - best_distance
            )

        else:

            margin = 1.0

        recognized = (
            best_distance
            <= self.tolerance
            and margin >= 0.03
        )

        if recognized:

            result = {
                "success": True,
                "status": "recognized",
                "name": best_name,
                "confidence": round(
                    score,
                    3,
                ),
                "distance": round(
                    best_distance,
                    4,
                ),
                "margin": round(
                    margin,
                    4,
                ),
            }

        else:

            result = {
                "success": True,
                "status": "unknown",
                "name": "unknown",
                "confidence": round(
                    score,
                    3,
                ),
                "distance": round(
                    best_distance,
                    4,
                ),
                "margin": round(
                    margin,
                    4,
                ),
            }

        self._update_cache(
            result
        )

        return result

    def _update_cache(
        self,
        result: Dict[str, Any],
    ):

        self._last_recognition = result

        self._last_recognition_time = (
            time.time()
        )

    # ========================================================
    # PEOPLE MANAGEMENT
    # ========================================================

    def list_people(
        self,
    ) -> List[Dict[str, Any]]:
        """
        List enrolled people.
        """

        with self._lock:

            people = {}

            for name in self.known_names:

                people[name] = (
                    people.get(
                        name,
                        0,
                    )
                    + 1
                )

            return [
                {
                    "name": name,
                    "samples": count,
                }
                for name, count in sorted(
                    people.items()
                )
            ]

    def remove_person(
        self,
        name: str,
    ) -> bool:
        """
        Remove all samples belonging
        to a person.
        """

        name = self._validate_name(
            name
        )

        with self._lock:

            if name not in self.known_names:
                return False

            self._backup()

            new_encodings = []
            new_names = []

            for (
                encoding,
                existing_name,
            ) in zip(
                self.known_encodings,
                self.known_names,
            ):

                if existing_name != name:

                    new_encodings.append(
                        encoding
                    )

                    new_names.append(
                        existing_name
                    )

            self.known_encodings = (
                new_encodings
            )

            self.known_names = (
                new_names
            )

            self._save()

        print(
            f"[face] Removed person: "
            f"{name}"
        )

        return True

    def clear_database(
        self,
    ):
        """
        Delete all enrolled faces.
        """

        with self._lock:

            self._backup()

            self.known_encodings = []
            self.known_names = []

            self._save()

        print(
            "[face] Database cleared."
        )

    # ========================================================
    # STATUS
    # ========================================================

    def status(
        self,
    ) -> Dict[str, Any]:

        with self._lock:

            people = sorted(
                set(
                    self.known_names
                )
            )

            return {
                "database": str(
                    self.encodings_path
                ),
                "people_count": len(
                    people
                ),
                "sample_count": len(
                    self.known_names
                ),
                "people": people,
                "tolerance": self.tolerance,
                "max_samples_per_person": (
                    MAX_SAMPLES_PER_PERSON
                ),
            }