export const defaultWebFaceConfidenceThresholdPercent = 60;
export const minWebFaceConfidenceThresholdPercent = 1;
export const maxWebFaceConfidenceThresholdPercent = 100;

export interface FaceValidationSettings {
  minimumConfidencePercent: number;
}

export function normalizeFaceValidationSettings(
  value?: Partial<FaceValidationSettings> | null,
): FaceValidationSettings {
  const rawValue = Math.round(value?.minimumConfidencePercent ?? defaultWebFaceConfidenceThresholdPercent);

  return {
    minimumConfidencePercent: Math.min(
      maxWebFaceConfidenceThresholdPercent,
      Math.max(minWebFaceConfidenceThresholdPercent, rawValue),
    ),
  };
}

export function toFaceConfidenceScore(minimumConfidencePercent: number) {
  return normalizeFaceValidationSettings({ minimumConfidencePercent }).minimumConfidencePercent / 100;
}
