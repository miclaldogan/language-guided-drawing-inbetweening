"""Run MediaPipe face and pose landmark models over a recording.

Optional stage: needs the ``landmarks`` extra and the two model files (``face_landmarker.task``
and a ``pose_landmarker_*.task``), which are downloaded separately and kept out of Git. The
models run on the full-resolution source, not on the 512x320 frames, because blendshape
quality depends on how many pixels the face covers.

Output is one :class:`~.signals.Observation` per sampled timestamp, aligned with the frame
index written by :mod:`.frames`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import cv2

from .signals import POSE_POINTS, Observation

_POSE_INDEX = {"left_shoulder": 11, "right_shoulder": 12, "left_wrist": 15, "right_wrist": 16}
assert set(_POSE_INDEX) == set(POSE_POINTS)


class LandmarkExtractor:
    def __init__(self, face_model: Path, pose_model: Path) -> None:
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except ImportError as exc:  # pragma: no cover - depends on the optional extra
            raise RuntimeError(
                "landmark extraction needs the 'landmarks' extra: pip install -e '.[landmarks]'"
            ) from exc
        self._mp = mp
        self._vision = vision
        self._base = mp_python.BaseOptions
        self._face_model, self._pose_model = str(face_model), str(pose_model)

    def _open(self):
        vision = self._vision
        face = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(
                base_options=self._base(model_asset_path=self._face_model),
                running_mode=vision.RunningMode.VIDEO,
                num_faces=1,
                output_face_blendshapes=True,
                output_facial_transformation_matrixes=True,
            )
        )
        pose = vision.PoseLandmarker.create_from_options(
            vision.PoseLandmarkerOptions(
                base_options=self._base(model_asset_path=self._pose_model),
                running_mode=vision.RunningMode.VIDEO,
                num_poses=1,
            )
        )
        return face, pose

    def observe(self, bgr, timestamp_ms: int, face, pose) -> Observation:
        mp = self._mp
        image = mp.Image(
            image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        )
        faces = face.detect_for_video(image, timestamp_ms)
        bodies = pose.detect_for_video(image, timestamp_ms)

        blendshapes = head_matrix = points = None
        if faces.face_blendshapes:
            blendshapes = {c.category_name: float(c.score) for c in faces.face_blendshapes[0]}
        if faces.facial_transformation_matrixes:
            head_matrix = [
                [float(v) for v in row] for row in faces.facial_transformation_matrixes[0]
            ]
        if bodies.pose_landmarks:
            marks = bodies.pose_landmarks[0]
            points = {
                name: (float(marks[i].x), float(marks[i].y), float(marks[i].visibility))
                for name, i in _POSE_INDEX.items()
            }
        return Observation(blendshapes=blendshapes, head_matrix=head_matrix, pose=points)

    def run(self, video: Path, timestamps_s: Sequence[float]) -> list[Observation]:
        """One observation per requested timestamp: the first decoded frame at or after it."""
        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise RuntimeError(f"cannot open {video}")
        face, pose = self._open()
        observations: list[Observation] = []
        try:
            wanted = iter(timestamps_s)
            target = next(wanted, None)
            last_ms = -1
            while target is not None:
                ok, frame = capture.read()
                if not ok:
                    break
                stamp_ms = capture.get(cv2.CAP_PROP_POS_MSEC)
                while target is not None and stamp_ms >= target * 1000.0 - 0.5:
                    # MediaPipe's video mode requires strictly increasing timestamps.
                    last_ms = max(last_ms + 1, int(round(target * 1000.0)))
                    observations.append(self.observe(frame, last_ms, face, pose))
                    target = next(wanted, None)
        finally:
            capture.release()
            face.close()
            pose.close()
        # A stream that ends early leaves the tail undetected rather than shifting the alignment.
        observations += [Observation()] * (len(timestamps_s) - len(observations))
        return observations


def save_observations(path: Path, observations: Sequence[Observation]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        for obs in observations:
            handle.write(json.dumps(obs.to_json(), separators=(",", ":")) + "\n")
    tmp.replace(path)


def load_observations(path: Path) -> list[Observation]:
    with open(path, encoding="utf-8") as handle:
        return [Observation.from_json(json.loads(line)) for line in handle if line.strip()]
