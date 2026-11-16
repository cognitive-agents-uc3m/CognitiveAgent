import io
import threading
from pathlib import Path
class RemoteVision:
    def __init__(self, model_dir):
        self.model_dir = Path(model_dir)
        self.lock = threading.Lock()
        self.pose = self.hands = None
    def detect(self, jpeg):
        import mediapipe as mp
        import numpy as np
        from PIL import Image
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        with Image.open(io.BytesIO(jpeg)) as original:
            if original.width * original.height > 1280 * 960:
                raise ValueError('Imagen demasiado grande')
            image = original.convert('RGB')
        with self.lock:
            if self.pose is None:
                self.pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                    base_options=python.BaseOptions(model_asset_path=str(self.model_dir/'pose_landmarker_lite.task')),
                    running_mode=vision.RunningMode.IMAGE, num_poses=1))
            if self.hands is None:
                self.hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                    base_options=python.BaseOptions(model_asset_path=str(self.model_dir/'hand_landmarker.task')),
                    running_mode=vision.RunningMode.IMAGE, num_hands=2))
            frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.array(image))
            pose, hands = self.pose.detect(frame), self.hands.detect(frame)
        def pack(points):
            return [dict(x=float(p.x), y=float(p.y), z=float(p.z),
                         visibility=float(p.visibility if getattr(p,'visibility',None) is not None else 1)) for p in points]
        mapped = {}
        for points, categories in zip(hands.hand_landmarks, hands.handedness):
            mapped['Right' if categories[0].category_name == 'Left' else 'Left'] = pack(points)
        return dict(width=image.width, height=image.height,
                    pose=pack(pose.pose_landmarks[0]) if pose.pose_landmarks else None, hands=mapped)
    def close(self):
        with self.lock:
            if self.pose: self.pose.close()
            if self.hands: self.hands.close()
            self.pose = self.hands = None
