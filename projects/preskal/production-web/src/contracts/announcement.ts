export interface Announcement {
  id: string;
  title: string;
  content: string;
  is_active: boolean;
  priority: number;
  created_by_username: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface AnnouncementCreatePayload {
  title: string;
  content: string;
  priority: number;
}

export interface AnnouncementUpdatePayload {
  title?: string;
  content?: string;
  priority?: number;
  is_active?: boolean;
}
