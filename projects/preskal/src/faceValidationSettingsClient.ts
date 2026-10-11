import { buildAdminSessionRpcParams, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import { readNumber, readRecord } from './contracts/common';
import {
  normalizeFaceValidationSettings,
  type FaceValidationSettings,
} from './faceValidationSettings';

interface PublicFaceValidationSettingsDependencies {
  config: RuntimeConfig;
  fetchImpl?: typeof fetch;
}

interface AdminFaceValidationSettingsDependencies
  extends PublicFaceValidationSettingsDependencies {
  session: AuthSessionSnapshot;
}

async function parseRpcResponse(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

type RpcError = Error & {
  status?: number;
  code?: string;
};

function createRpcError(response: Response, body: unknown, rpcName: string): RpcError {
  const message =
    body && typeof body === 'object' && 'message' in body && typeof body.message === 'string'
      ? body.message.trim()
      : '';
  const code =
    body && typeof body === 'object' && 'code' in body && typeof body.code === 'string'
      ? body.code.trim()
      : undefined;

  const error = new Error(message || `RPC ${rpcName} gagal dijalankan.`) as RpcError;
  error.status = response.status;
  error.code = code;
  return error;
}

async function callRpc<T>(
  dependencies: PublicFaceValidationSettingsDependencies,
  rpcName: string,
  params: object = {},
): Promise<T> {
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);
  const response = await fetcher(`${dependencies.config.supabase.url}/rest/v1/rpc/${rpcName}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      apikey: dependencies.config.supabase.publishableKey,
      Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
    },
    body: JSON.stringify(params),
  });

  if (!response.ok) {
    const body = await parseRpcResponse(response);
    throw createRpcError(response, body, rpcName);
  }

  return (await parseRpcResponse(response)) as T;
}

function isMissingFaceValidationSettingsRpc(error: unknown) {
  if (!(error instanceof Error)) {
    return false;
  }

  const rpcError = error as RpcError;
  return (
    (rpcError.status === 404 || rpcError.code === 'PGRST202') &&
    error.message.toLowerCase().includes('pn_get_face_validation_settings')
  );
}

function parseFaceValidationSettingsResponse(response: unknown): FaceValidationSettings {
  const data = readRecord(response, 'Face validation settings response');
  return normalizeFaceValidationSettings({
    minimumConfidencePercent: readNumber(
      data.minimum_quality_score_percent,
      'minimum_quality_score_percent',
      ['minimum_quality_score_percent'],
    ),
  });
}

export async function fetchFaceValidationSettings(
  dependencies: PublicFaceValidationSettingsDependencies,
): Promise<FaceValidationSettings> {
  try {
    const response = await callRpc<unknown>(dependencies, 'pn_get_face_validation_settings');
    return parseFaceValidationSettingsResponse(response);
  } catch (error) {
    if (isMissingFaceValidationSettingsRpc(error)) {
      return normalizeFaceValidationSettings();
    }

    throw error;
  }
}

export async function updateFaceValidationSettings(
  dependencies: AdminFaceValidationSettingsDependencies,
  minimumConfidencePercent: number,
): Promise<FaceValidationSettings> {
  const normalized = normalizeFaceValidationSettings({ minimumConfidencePercent });
  const response = await callRpc<unknown>(
      dependencies,
      'pn_admin_update_face_validation_settings',
      {
        ...buildAdminSessionRpcParams(dependencies.session),
        p_minimum_quality_score_percent: normalized.minimumConfidencePercent,
      },
  );

  return parseFaceValidationSettingsResponse(response);
}
