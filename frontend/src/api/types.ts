export type Paginated<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
};

export type VoiceJob = {
  id: number;
  coach_id: number;
  bucket: string;
  object_key: string;
  status: string;
  last_error: string | null;
  created_at: string;
};

export type CatalogOption = {
  value: string;
  label: string;
};

export type CatalogResponse = {
  payment_tiers: CatalogOption[];
  leagues: CatalogOption[];
  sports: CatalogOption[];
  event_types: CatalogOption[];
};

export type AuthMe = {
  person_id: number | null;
  email: string | null;
  name: string | null;
  auth_subject: string | null;
  is_platform_admin: boolean;
  coach_id: number | null;
  athlete_id: number | null;
};

/** Athlete without coach profile (not platform admin). Coach+athlete keeps coach UX. */
export function isPlayerOnlyAuth(me: AuthMe | null): boolean {
  if (!me?.person_id) return false;
  return me.athlete_id != null && me.coach_id == null && !me.is_platform_admin;
}

export function pageQuery(page: number, pageSize = 20): string {
  const p = Math.max(1, Math.floor(page));
  const ps = Math.min(100, Math.max(1, Math.floor(pageSize)));
  return `?page=${p}&page_size=${ps}`;
}

export type InviteRead = {
  id: number;
  token: string;
  email: string;
  kind: string;
  display_name: string | null;
  team_id: number | null;
  invited_by_person_id: number | null;
  expires_at: string;
  consumed_at: string | null;
};

export type CoachMe = {
  id: number;
  person_id: number;
  name: string;
  email: string;
  auth_subject: string | null;
  notes: string | null;
  payment_tier: string | null;
  subscription_id: string | null;
  team_ids: number[];
};

export type Team = {
  id: number;
  name: string;
  league: string | null;
  sport: string | null;
};

export type EventRow = {
  id: number;
  team_id: number;
  team_name: string;
  event_type: "practice" | "competition";
  starts_at: string;
  location: string;
  description: string | null;
  opposing_team: string | null;
  created_by_coach_id: number;
  created_at: string;
  idempotency_key: string | null;
};

export type Athlete = {
  id: number;
  person_id: number;
  name: string;
  email: string;
  position: string | null;
  team_ids: number[];
};
