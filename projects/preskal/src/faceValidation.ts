import {
  defaultWebFaceConfidenceThresholdPercent,
  normalizeFaceValidationSettings,
} from './faceValidationSettings';

export const webFaceConfidenceThreshold = defaultWebFaceConfidenceThresholdPercent / 100;
export const webFaceMinimumWidthRatio = 0.22;
export const webFaceMinimumHeightRatio = 0.3;
export const webFaceTargetCenterXRatio = 0.5;
export const webFaceTargetCenterYRatio = 0.45;
export const webFaceCenterToleranceXRatio = 0.12;
export const webFaceCenterToleranceYRatio = 0.14;

export interface FaceValidationOptions {
  minimumConfidencePercent?: number;
}

export interface FaceDetectionBoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface FaceDetectionCandidate {
  score: number;
  boundingBox: FaceDetectionBoundingBox;
}

export interface FaceValidationInput {
  imageWidth: number;
  imageHeight: number;
  detections: FaceDetectionCandidate[];
}

export interface FaceValidationResult {
  faceDetected: boolean;
  faceCount: number;
  confidencePercent: number;
  boundingBox: FaceDetectionBoundingBox | null;
  widthRatio: number;
  heightRatio: number;
  centerOffsetXRatio: number;
  centerOffsetYRatio: number;
  isSingleFace: boolean;
  isConfidenceEnough: boolean;
  isLargeEnough: boolean;
  isCenteredEnough: boolean;
  passes: boolean;
  failureReason: string | null;
  analysisUnavailable?: boolean;
}

function clamp01(value: number) {
  if (value <= 0) {
    return 0;
  }

  if (value >= 1) {
    return 1;
  }

  return value;
}

function toPercent(value: number) {
  return Math.round(clamp01(value) * 100);
}

function emptyResult(message: string): FaceValidationResult {
  return {
    faceDetected: false,
    faceCount: 0,
    confidencePercent: 0,
    boundingBox: null,
    widthRatio: 0,
    heightRatio: 0,
    centerOffsetXRatio: 1,
    centerOffsetYRatio: 1,
    isSingleFace: false,
    isConfidenceEnough: false,
    isLargeEnough: false,
    isCenteredEnough: false,
    passes: false,
    failureReason: message,
  };
}

export function assessDetectedFace(
  input: FaceValidationInput,
  options: FaceValidationOptions = {},
): FaceValidationResult {
  const minimumConfidencePercent = normalizeFaceValidationSettings({
    minimumConfidencePercent: options.minimumConfidencePercent,
  }).minimumConfidencePercent;
  const minimumConfidenceScore = minimumConfidencePercent / 100;

  if (input.imageWidth <= 0 || input.imageHeight <= 0) {
    return emptyResult('Ukuran gambar selfie tidak valid. Ambil ulang foto Anda.');
  }

  if (input.detections.length === 0) {
    return emptyResult('Wajah belum terdeteksi. Pastikan wajah terlihat jelas pada foto selfie.');
  }

  if (input.detections.length !== 1) {
    return {
      ...emptyResult('Pastikan hanya satu wajah yang terlihat pada foto selfie.'),
      faceDetected: true,
      faceCount: input.detections.length,
    };
  }

  const detection = input.detections[0];
  const widthRatio = detection.boundingBox.width / input.imageWidth;
  const heightRatio = detection.boundingBox.height / input.imageHeight;
  const centerX = detection.boundingBox.x + detection.boundingBox.width / 2;
  const centerY = detection.boundingBox.y + detection.boundingBox.height / 2;
  const centerOffsetXRatio = Math.abs(centerX / input.imageWidth - webFaceTargetCenterXRatio);
  const centerOffsetYRatio = Math.abs(centerY / input.imageHeight - webFaceTargetCenterYRatio);
  const confidencePercent = toPercent(detection.score);

  // LOGIC RELAXATION:
  // User requested to completely bypass face size and center position rules.
  // The confidence requirement still respects the admin-configured value (options.minimumConfidencePercent).
  const isConfidenceEnough = detection.score >= minimumConfidenceScore;
  const isLargeEnough = true; // Bypassed: always treat as large enough
  const isCenteredEnough = true; // Bypassed: always treat as centered enough

  let failureReason: string | null = null;
  if (!isConfidenceEnough) {
    failureReason = `Kepercayaan deteksi wajah baru ${confidencePercent}%. Minimal ${minimumConfidencePercent}% agar selfie dapat diproses.`;
  }

  return {
    faceDetected: true,
    faceCount: 1,
    confidencePercent,
    boundingBox: detection.boundingBox,
    widthRatio,
    heightRatio,
    centerOffsetXRatio,
    centerOffsetYRatio,
    isSingleFace: true,
    isConfidenceEnough,
    isLargeEnough,
    isCenteredEnough,
    passes: isConfidenceEnough,
    failureReason,
  };
}
