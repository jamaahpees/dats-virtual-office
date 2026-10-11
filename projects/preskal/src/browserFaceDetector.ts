import type { FaceDetector } from '@mediapipe/tasks-vision';
import {
  assessDetectedFace,
  type FaceDetectionCandidate,
  type FaceValidationResult,
} from './faceValidation';
import {
  normalizeFaceValidationSettings,
  toFaceConfidenceScore,
  type FaceValidationSettings,
} from './faceValidationSettings';

const visionWasmPath = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.35/wasm';
const faceDetectorModelPath =
  'https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite';

let detectorPromise: Promise<FaceDetector> | null = null;
let detectorMinimumConfidence = -1;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function readNumber(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function toFaceDetectionCandidate(value: unknown): FaceDetectionCandidate | null {
  if (!isRecord(value)) {
    return null;
  }

  const boundingBox = isRecord(value.boundingBox) ? value.boundingBox : null;
  const categories = Array.isArray(value.categories) ? value.categories : [];
  const firstCategory = categories[0];
  const score = isRecord(firstCategory) ? readNumber(firstCategory.score) : null;
  const x = boundingBox ? readNumber(boundingBox.originX) : null;
  const y = boundingBox ? readNumber(boundingBox.originY) : null;
  const width = boundingBox ? readNumber(boundingBox.width) : null;
  const height = boundingBox ? readNumber(boundingBox.height) : null;

  if (score === null || x === null || y === null || width === null || height === null) {
    return null;
  }

  return {
    score,
    boundingBox: {
      x,
      y,
      width,
      height,
    },
  };
}

function readDetections(value: unknown) {
  if (!isRecord(value) || !Array.isArray(value.detections)) {
    return [] as FaceDetectionCandidate[];
  }

  return value.detections
    .map((detection) => toFaceDetectionCandidate(detection))
    .filter((detection): detection is FaceDetectionCandidate => detection !== null);
}

async function getFaceDetector(minimumConfidence: number) {
  if (!detectorPromise || detectorMinimumConfidence != minimumConfidence) {
    detectorMinimumConfidence = minimumConfidence;
    detectorPromise = (async () => {
      const { FaceDetector, FilesetResolver } = await import('@mediapipe/tasks-vision');
      const vision = await FilesetResolver.forVisionTasks(visionWasmPath);
      return FaceDetector.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: faceDetectorModelPath,
          delegate: 'CPU',
        },
        runningMode: 'IMAGE',
        minDetectionConfidence: minimumConfidence,
      });
    })().catch((error) => {
      detectorPromise = null;
      detectorMinimumConfidence = -1;
      throw error;
    });
  }

  return detectorPromise;
}

async function loadImageElement(file: File) {
  const objectUrl = URL.createObjectURL(file);
  const image = new Image();
  image.decoding = 'async';

  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error('Gagal membaca file selfie yang dipilih.'));
    image.src = objectUrl;
  });

  return {
    image,
    cleanup() {
      URL.revokeObjectURL(objectUrl);
    },
  };
}

function unavailableResult(settings: FaceValidationSettings): FaceValidationResult {
  return {
    faceDetected: true,
    faceCount: 0,
    confidencePercent: settings.minimumConfidencePercent,
    boundingBox: null,
    widthRatio: 0,
    heightRatio: 0,
    centerOffsetXRatio: 1,
    centerOffsetYRatio: 1,
    isSingleFace: false,
    isConfidenceEnough: true,
    isLargeEnough: true,
    isCenteredEnough: true,
    passes: true,
    failureReason: null,
    analysisUnavailable: true,
  };
}

export async function analyzeFaceInFile(
  file: File,
  settings?: FaceValidationSettings,
): Promise<FaceValidationResult> {
  const { image, cleanup } = await loadImageElement(file);
  const normalizedSettings = normalizeFaceValidationSettings(settings);

  try {
    let detector: Awaited<ReturnType<typeof getFaceDetector>>;
    try {
      detector = await getFaceDetector(
        toFaceConfidenceScore(normalizedSettings.minimumConfidencePercent),
      );
    } catch (detectorError) {
      if (import.meta.env?.DEV) {
        console.warn('[browserFaceDetector] detector unavailable, allowing submit:', detectorError);
      }
      return unavailableResult(normalizedSettings);
    }
    const detections = readDetections(detector.detect(image));
    return assessDetectedFace({
      imageWidth: image.naturalWidth,
      imageHeight: image.naturalHeight,
      detections,
    }, normalizedSettings);
  } finally {
    cleanup();
  }
}
