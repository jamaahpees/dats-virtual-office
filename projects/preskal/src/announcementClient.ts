import { buildAdminSessionRpcParams, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { Announcement, AnnouncementCreatePayload, AnnouncementUpdatePayload } from './contracts/announcement';

export interface AnnouncementClientDependencies {
  config: RuntimeConfig;
  session: AuthSessionSnapshot;
  fetchImpl?: typeof fetch;
}

function getSupabaseUrl(config: RuntimeConfig): string {
  return config.supabase.url;
}

function getSupabaseKey(config: RuntimeConfig): string {
  return config.supabase.publishableKey;
}

/**
 * Get active announcements for regular users
 */
export async function getActiveAnnouncements(deps: AnnouncementClientDependencies): Promise<Announcement[]> {
  const { config, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_get_active_announcements`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({}),
  });

  if (!response.ok) {
    throw new Error(`Gagal memuat pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Get announcement by ID
 */
export async function getAnnouncementById(
  deps: AnnouncementClientDependencies,
  announcementId: string
): Promise<Announcement | null> {
  const { config, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_get_announcement_by_id`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({
      p_announcement_id: announcementId,
    }),
  });

  if (!response.ok) {
    throw new Error(`Gagal memuat detail pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Get all announcements (active + inactive) for user history view
 * Filtered by RLS to show only active announcements
 */
export async function getAllAnnouncementsForUser(deps: AnnouncementClientDependencies): Promise<Announcement[]> {
  const { config, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(
    `${supabaseUrl}/rest/v1/announcements?select=*&order=priority.desc,created_at.desc`,
    {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'apikey': supabaseKey,
      },
    }
  );

  if (!response.ok) {
    throw new Error(`Gagal memuat riwayat pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Admin: Get all announcements (active + inactive)
 * Uses session token authentication
 */
export async function adminGetAllAnnouncements(deps: AnnouncementClientDependencies): Promise<Announcement[]> {
  const { config, session, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_admin_get_all_announcements`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({
      ...buildAdminSessionRpcParams(session),
    }),
  });

  if (!response.ok) {
    throw new Error(`Gagal memuat daftar pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Admin: Create new announcement
 */
export async function adminCreateAnnouncement(
  deps: AnnouncementClientDependencies,
  payload: AnnouncementCreatePayload
): Promise<Announcement> {
  const { config, session, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_admin_create_announcement`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({
      ...buildAdminSessionRpcParams(session),
      p_title: payload.title,
      p_content: payload.content,
      p_priority: payload.priority,
    }),
  });

  if (!response.ok) {
    throw new Error(`Gagal membuat pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Admin: Update announcement
 */
export async function adminUpdateAnnouncement(
  deps: AnnouncementClientDependencies,
  announcementId: string,
  payload: AnnouncementUpdatePayload
): Promise<Announcement> {
  const { config, session, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_admin_update_announcement`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({
      ...buildAdminSessionRpcParams(session),
      p_announcement_id: announcementId,
      p_title: payload.title,
      p_content: payload.content,
      p_priority: payload.priority,
      p_is_active: payload.is_active,
    }),
  });

  if (!response.ok) {
    throw new Error(`Gagal mengupdate pengumuman: ${response.statusText}`);
  }

  return await response.json();
}

/**
 * Admin: Delete announcement
 */
export async function adminDeleteAnnouncement(
  deps: AnnouncementClientDependencies,
  announcementId: string
): Promise<boolean> {
  const { config, session, fetchImpl = fetch } = deps;
  const supabaseUrl = getSupabaseUrl(config);
  const supabaseKey = getSupabaseKey(config);

  const response = await fetchImpl(`${supabaseUrl}/rest/v1/rpc/pn_admin_delete_announcement`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Content-Profile': 'preskal_new',
      'apikey': supabaseKey,
    },
    body: JSON.stringify({
      ...buildAdminSessionRpcParams(session),
      p_announcement_id: announcementId,
    }),
  });

  if (!response.ok) {
    throw new Error(`Gagal menghapus pengumuman: ${response.statusText}`);
  }

  return await response.json();
}
