import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { FaceValidationResult } from './faceValidation';

const filesetResolver = vi.fn();
const faceDetectorCtor = vi.fn();

vi.mock('@mediapipe/tasks-vision', () => ({
  FilesetResolver: { forVisionTasks: (...args: unknown[]) => filesetResolver(...args) },
  FaceDetector: { createFromOptions: (...args: unknown[]) => faceDetectorCtor(...args) },
}));

import { analyzeFaceInFile } from './browserFaceDetector';
import { defaultWebFaceConfidenceThresholdPercent } from './faceValidationSettings';

function makeJpegFile(name = 'selfie.jpg'): File {
  return new File(['jpeg-bytes'], name, { type: 'image/jpeg' });
}

beforeEach(() => {
  filesetResolver.mockReset();
  faceDetectorCtor.mockReset();

  class FakeImage {
    decoding = 'async';
    naturalWidth = 1080;
    naturalHeight = 1920;
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    set src(_value: string) {
      queueMicrotask(() => this.onload?.());
    }
  }

  vi.stubGlobal('Image', FakeImage);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('browserFaceDetector', () => {
  it('returns a passing result when the detector detects a single confident face', async () => {
    filesetResolver.mockResolvedValue({});
    faceDetectorCtor.mockResolvedValue({
      detect: () => ({
        detections: [
          {
            categories: [{ score: 0.93 }],
            boundingBox: { originX: 310, originY: 500, width: 430, height: 760 },
          },
        ],
      }),
    });

    const result = await analyzeFaceInFile(makeJpegFile());

    expect(result.passes).toBe(true);
    expect(result.faceDetected).toBe(true);
    expect(result.analysisUnavailable).toBeFalsy();
    expect(result.confidencePercent).toBe(93);
  });

  it('blocks submission when the detector finds no face', async () => {
    filesetResolver.mockResolvedValue({});
    faceDetectorCtor.mockResolvedValue({
      detect: () => ({ detections: [] }),
    });

    const result: FaceValidationResult = await analyzeFaceInFile(makeJpegFile(), {
      minimumConfidencePercent: 65,
    });

    expect(result.faceDetected).toBe(false);
    expect(result.passes).toBe(false);
    expect(result.analysisUnavailable).toBeFalsy();
  });

  it('returns analysisUnavailable when the MediaPipe WASM fails to load (iOS Safari)', async () => {
    filesetResolver.mockRejectedValue(new Error('Failed to fetch wasm CDN'));
    faceDetectorCtor.mockImplementation(() => {
      throw new Error('should not reach here');
    });

    const result: FaceValidationResult = await analyzeFaceInFile(makeJpegFile(), {
      minimumConfidencePercent: 70,
    });

    expect(result.analysisUnavailable).toBe(true);
    expect(result.passes).toBe(true);
    expect(result.failureReason).toBeNull();
    expect(result.confidencePercent).toBe(70);
  });

  it('does not set analysisUnavailable when detector runs but finds no face', async () => {
    filesetResolver.mockResolvedValue({});
    faceDetectorCtor.mockResolvedValue({
      detect: () => ({ detections: [] }),
    });

    const result: FaceValidationResult = await analyzeFaceInFile(makeJpegFile(), {
      minimumConfidencePercent: 75,
    });

    expect(result.analysisUnavailable).toBeUndefined();
    expect(result.passes).toBe(false);
  });
});
