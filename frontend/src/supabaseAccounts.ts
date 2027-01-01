import { createClient } from '@supabase/supabase-js';
import type { SupabaseClient } from '@supabase/supabase-js';
import type { CommunityRatings, Friend, FriendAction, FriendRating, Preference, Profile } from './types';
import type { GuestRatings } from './guestRatings';

export type PreferenceRow = Preference & { movie_id: number };
type SocialRow = { username: string; movie_id: number; updated_at: number };
export type SocialRows = { friends: Friend[]; activity: (SocialRow & { seen: boolean; rating: number | null })[]; suggestions: SocialRow[] };
type PublicConfig = { url: string; publishableKey: string };

let connection: Promise<SupabaseClient | null> | undefined;

// Only project URLs and publishable keys belong in a static website.
function validateConfig(value: unknown): PublicConfig {
  const config = value as Partial<PublicConfig> | null;
  if (!config || typeof config.url !== 'string' || !/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(config.url)
      || typeof config.publishableKey !== 'string' || !/^sb_publishable_[A-Za-z0-9_-]+$/.test(config.publishableKey)) {
    throw new Error('Cinemind account service configuration is invalid.');
  }
  return config as PublicConfig;
}

async function connect(): Promise<SupabaseClient | null> {
  const response = await fetch(new URL('supabase-config.json', document.baseURI), { cache: 'no-store', signal: AbortSignal.timeout(8000) });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error('Could not connect to the account service. Try again.');
  const config = validateConfig(await response.json());
  return createClient(config.url, config.publishableKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, storageKey: 'cinemind-supabase-session' },
  });
}

function available() {
  return connection ??= connect().catch(error => { connection = undefined; throw error; });
}

async function required() {
  const db = await available();
  if (!db) throw new Error('Online accounts are not configured yet. You can still browse movies.');
  return db;
}

async function rpc<T>(name: string, args: Record<string, unknown> = {}, signal?: AbortSignal): Promise<T> {
  const db = await required();
  let request = db.rpc(name, args);
  if (signal) request = request.abortSignal(signal);
  const { data, error } = await request;
  if (error) throw new Error(error.message);
  return data as T;
}

// Photos never enter auth metadata or access tokens. While email confirmation
// is pending, keep one cropped draft for the new user ID on this device.
const pendingKey='cinemind-pending-avatar';
async function accountAvatar(db:SupabaseClient,id:string,initial:unknown){
  const fallback=typeof initial==='string'&&initial.startsWith('icon:')?initial:'';
  let saved:string|null;
  try{saved=await rpc<string|null>('cinemind_avatar');}catch{return fallback;}
  try{
    const raw=localStorage.getItem(pendingKey);
    if(!raw)return saved??fallback;
    const draft=JSON.parse(raw);
    if(draft.expires<Date.now())localStorage.removeItem(pendingKey);
    else if(draft.id===id){
      if(saved==null){
        // RLS checks the explicit ID as well, even if another tab switches users.
        const {error}=await db.from('cinemind_avatars').insert({user_id:id,avatar:draft.avatar});
        if(error)return fallback;
        saved=draft.avatar;
      }
      localStorage.removeItem(pendingKey);
    }
  }catch{/* a blocked browser store must not prevent sign-in */}
  return saved??fallback;
}

export const supabaseAccounts = {
  async configured() { return Boolean(await available()); },
  async profile(): Promise<Profile | null> {
    const db = await available();
    if (!db) return null;
    const { data, error } = await db.auth.getSession();
    if (error) throw new Error(error.message);
    if (!data.session) return null;
    // The backend resolves the caller from the verified JWT, never from a
    // client-supplied username or user ID.
    const user=data.session.user;
    const [profile,avatar]=await Promise.all([rpc<Profile>('cinemind_me'),
      accountAvatar(db,user.id,user.user_metadata?.cinemind_icon)]);
    return {...profile,avatar};
  },
  async auth(mode: 'login' | 'register', username: string, password: string, email: string, avatar: string): Promise<Profile | null> {
    const db = await required();
    const address = email.trim();
    if (mode === 'register') {
      const handle = username.trim().toLowerCase();
      if (!/^[a-z0-9_]{3,32}$/.test(handle)) throw new Error('Use 3–32 letters, digits or underscores for your username.');
      if (Array.from(password).length < 8) throw new Error('Choose a password with at least 8 characters.');
      const { data, error } = await db.auth.signUp({
        email: address, password,
        options: { data: { username: handle,cinemind_icon:avatar.startsWith('icon:')?avatar:'' }, emailRedirectTo: new URL('.', window.location.href).href },
      });
      if (error) throw new Error(error.message.includes('Database error') ? 'Could not create account. Try a different username.' : error.message);
      if(data.user&&avatar.startsWith('data:')){
        try{
          localStorage.setItem(pendingKey,JSON.stringify({id:data.user.id,avatar,expires:Date.now()+86400000}));
        }catch{/* after confirmation the photo can still be added in Profile */}
      }
      if (!data.session) return null; // email confirmation is required
    } else {
      const { error } = await db.auth.signInWithPassword({ email: address, password });
      if (error) throw new Error(error.message);
    }
    return supabaseAccounts.profile();
  },
  async saveAvatar(avatar:string) {
    await rpc<void>('cinemind_save_avatar',{p_avatar:avatar});
  },
  async signOut() {
    const db = await required();
    const { error } = await db.auth.signOut({ scope: 'local' });
    if (error) throw new Error(error.message);
  },
  // The SDK callback must not await further Auth API calls. The app receives
  // session identity changes on a later tick and discards stale account data.
  subscribe(onChange: (identity: string|null) => void) {
    let stopped = false;
    let unsubscribe: (() => void) | undefined;
    let identity: string | null | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    void available().then(db => {
      if (!db || stopped) return;
      const { data } = db.auth.onAuthStateChange((event, session) => {
        const next = session?.user?.id ?? null;
        if (event === 'INITIAL_SESSION') { identity = next; return; }
        if (identity === next) return;
        identity = next;
        clearTimeout(timer);
        timer = setTimeout(() => { if (!stopped) onChange(next); }, 0);
      });
      unsubscribe = () => data.subscription.unsubscribe();
    }).catch(() => {});
    return () => { stopped = true; clearTimeout(timer); unsubscribe?.(); };
  },
  preferences() { return rpc<PreferenceRow[]>('cinemind_preferences'); },
  claimRatings(ratings:GuestRatings) {return rpc<{imported:number;preserved:number}>('cinemind_claim_guest_ratings',{p_ratings:ratings});},
  friendRatings(movie_id:number,signal?:AbortSignal){return rpc<FriendRating[]>('cinemind_friend_ratings',{p_movie_id:movie_id},signal);},
  async save(movie_id: number, pref: Preference) {
    await rpc('cinemind_save_preference', { p_movie_id: movie_id, p_rating: pref.rating, p_watchlisted: pref.watchlisted, p_seen: !!pref.seen });
  },
  community(movie_id: number, signal?: AbortSignal) { return rpc<CommunityRatings>('cinemind_community', { p_movie_id: movie_id }, signal); },
  social() { return rpc<SocialRows>('cinemind_social'); },
  async friend(username: string, action: FriendAction) {
    await rpc('cinemind_friend', { p_username: username, p_action: action });
  },
  async suggestFilm(username: string, movie_id: number) {
    await rpc('cinemind_suggest_film', { p_username: username, p_movie_id: movie_id });
  },
};
