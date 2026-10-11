/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_N8N_ATTENDANCE_WEBHOOK_URL: string;
  readonly VITE_N8N_LOGIN_WEBHOOK_URL: string;
  readonly VITE_N8N_LOGIN_BASIC_AUTH_USERNAME: string;
  readonly VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD: string;
  readonly VITE_SUPABASE_URL: string;
  readonly VITE_SUPABASE_PUBLISHABLE_KEY: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
