type RuntimeEnv = Record<string, string | undefined>;

type RequiredRuntimeField =
  | 'VITE_N8N_ATTENDANCE_WEBHOOK_URL'
  | 'VITE_N8N_LOGIN_WEBHOOK_URL'
  | 'VITE_N8N_LOGIN_BASIC_AUTH_USERNAME'
  | 'VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD'
  | 'VITE_SUPABASE_URL'
  | 'VITE_SUPABASE_PUBLISHABLE_KEY';

type OptionalRuntimeField =
  | 'VITE_N8N_ATTENDANCE_BASIC_AUTH_USERNAME'
  | 'VITE_N8N_ATTENDANCE_BASIC_AUTH_PASSWORD'
  | 'VITE_TURNSTILE_SITE_KEY'
  | 'VITE_N8N_RECOVERY_REQUEST_WEBHOOK_URL'
  | 'VITE_N8N_RECOVERY_VERIFY_WEBHOOK_URL';

export type RuntimeConfig = {
  n8n: {
    attendanceWebhookUrl: string;
    attendanceBasicAuthUsername: string;
    attendanceBasicAuthPassword: string;
    loginWebhookUrl: string;
    loginBasicAuthUsername: string;
    loginBasicAuthPassword: string;
  };
  supabase: {
    url: string;
    publishableKey: string;
  };
  turnstileSiteKey?: string;
  recoveryCodeRequestWebhookUrl?: string;
  recoveryCodeVerifyWebhookUrl?: string;
};

function readRequiredEnv(env: RuntimeEnv, key: RequiredRuntimeField) {
  const value = env[key]?.trim();

  if (!value) {
    throw new Error(
      `Missing required web runtime configuration: ${key}. Copy web/.env.example and provide the missing value.`,
    );
  }

  return value;
}

function readOptionalEnv(env: RuntimeEnv, key: OptionalRuntimeField) {
  const value = env[key]?.trim();
  return value && value.length > 0 ? value : undefined;
}

export function loadRuntimeConfig(env: RuntimeEnv): RuntimeConfig {
  const loginBasicAuthUsername = readRequiredEnv(env, 'VITE_N8N_LOGIN_BASIC_AUTH_USERNAME');
  const loginBasicAuthPassword = readRequiredEnv(env, 'VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD');

  return {
    n8n: {
      attendanceWebhookUrl: readRequiredEnv(env, 'VITE_N8N_ATTENDANCE_WEBHOOK_URL'),
      attendanceBasicAuthUsername:
        readOptionalEnv(env, 'VITE_N8N_ATTENDANCE_BASIC_AUTH_USERNAME') ?? loginBasicAuthUsername,
      attendanceBasicAuthPassword:
        readOptionalEnv(env, 'VITE_N8N_ATTENDANCE_BASIC_AUTH_PASSWORD') ?? loginBasicAuthPassword,
      loginWebhookUrl: readRequiredEnv(env, 'VITE_N8N_LOGIN_WEBHOOK_URL'),
      loginBasicAuthUsername,
      loginBasicAuthPassword,
    },
    supabase: {
      url: readRequiredEnv(env, 'VITE_SUPABASE_URL'),
      publishableKey: readRequiredEnv(env, 'VITE_SUPABASE_PUBLISHABLE_KEY'),
    },
    turnstileSiteKey: readOptionalEnv(env, 'VITE_TURNSTILE_SITE_KEY'),
    recoveryCodeRequestWebhookUrl: readOptionalEnv(env, 'VITE_N8N_RECOVERY_REQUEST_WEBHOOK_URL'),
    recoveryCodeVerifyWebhookUrl: readOptionalEnv(env, 'VITE_N8N_RECOVERY_VERIFY_WEBHOOK_URL'),
  };
}

export function resolveRuntimeConfig(env: RuntimeEnv = import.meta.env): RuntimeConfig {
  return loadRuntimeConfig(env);
}

export function getPublicRuntimeSummary(config: RuntimeConfig) {
  return {
    attendanceWebhookUrl: config.n8n.attendanceWebhookUrl,
    loginWebhookUrl: config.n8n.loginWebhookUrl,
    supabaseUrl: config.supabase.url,
  };
}
