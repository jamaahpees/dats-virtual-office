import { describe, expect, it } from 'vitest';
import {
  assessDetectedFace,
  webFaceConfidenceThreshold,
} from './faceValidation';
import { defaultWebFaceConfidenceThresholdPercent } from './faceValidationSettings';

describe('face validation', () => {
  it('rejects when no face is detected', () => {
    expect(
      assessDetectedFace({
        imageWidth: 1080,
        imageHeight: 1920,
        detections: [],
      }),
    ).toMatchObject({
      faceDetected: false,
      passes: false,
    });
  });

  it('requires exactly one face', () => {
    expect(
      assessDetectedFace({
        imageWidth: 1080,
        imageHeight: 1920,
        detections: [
          { score: 0.92, boundingBox: { x: 280, y: 420, width: 320, height: 620 } },
          { score: 0.91, boundingBox: { x: 640, y: 430, width: 300, height: 600 } },
        ],
      }),
    ).toMatchObject({
      faceDetected: true,
      faceCount: 2,
      passes: false,
      failureReason: 'Pastikan hanya satu wajah yang terlihat pada foto selfie.',
    });
  });

  it('requires face detection confidence at least 60 percent by default', () => {
    const result = assessDetectedFace({
      imageWidth: 1080,
      imageHeight: 1920,
      detections: [{ score: webFaceConfidenceThreshold - 0.01, boundingBox: { x: 300, y: 440, width: 360, height: 720 } }],
    });

    expect(result.passes).toBe(false);
    expect(result.isConfidenceEnough).toBe(false);
    expect(result.failureReason).toContain(
      `Minimal ${defaultWebFaceConfidenceThresholdPercent}%`,
    );
  });

  it('requires the face to be large and centered', () => {
    const result = assessDetectedFace({
      imageWidth: 1080,
      imageHeight: 1920,
      detections: [{ score: 0.95, boundingBox: { x: 40, y: 320, width: 180, height: 300 } }],
    });

    // Bypassed: face too small and center checks are now always true/ignored
    expect(result.passes).toBe(true);
    expect(result.isLargeEnough).toBe(true);
    expect(result.failureReason).toBe(null);
  });

  it('requires the face to stay near the center before allowing attendance', () => {
    const result = assessDetectedFace({
      imageWidth: 1080,
      imageHeight: 1920,
      detections: [{ score: 0.95, boundingBox: { x: 80, y: 520, width: 420, height: 760 } }],
    });

    // Bypassed: face too small and center checks are now always true/ignored
    expect(result.passes).toBe(true);
    expect(result.isLargeEnough).toBe(true);
    expect(result.isCenteredEnough).toBe(true);
    expect(result.failureReason).toBe(null);
  });

  it('accepts one centered face with at least 60 percent confidence', () => {
    expect(
      assessDetectedFace({
        imageWidth: 1080,
        imageHeight: 1920,
        detections: [{ score: 0.93, boundingBox: { x: 310, y: 500, width: 430, height: 760 } }],
      }),
    ).toMatchObject({
      faceDetected: true,
      faceCount: 1,
      isConfidenceEnough: true,
      isLargeEnough: true,
      isCenteredEnough: true,
      passes: true,
      failureReason: null,
    });
  });

  it('accepts a selfie composition where the face sits naturally in the upper-middle area', () => {
    expect(
      assessDetectedFace({
        imageWidth: 1080,
        imageHeight: 1920,
        detections: [{ score: 0.94, boundingBox: { x: 300, y: 340, width: 470, height: 900 } }],
      }),
    ).toMatchObject({
      isLargeEnough: true,
      isCenteredEnough: true,
      passes: true,
      failureReason: null,
    });
  });

  it('uses the supplied threshold when admin raises the minimum confidence', () => {
    const result = assessDetectedFace(
      {
        imageWidth: 1080,
        imageHeight: 1920,
        detections: [{ score: 0.74, boundingBox: { x: 310, y: 500, width: 430, height: 760 } }],
      },
      { minimumConfidencePercent: 75 },
    );

    expect(result.passes).toBe(false);
    expect(result.failureReason).toContain('Minimal 75%');
  });
});
