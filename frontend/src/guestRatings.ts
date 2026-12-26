// Guest drafts are intentionally isolated from account sessions and never public.
const key='cinemind-guest-rating-drafts-v1';
export type GuestRatings=Record<number,number>;
export function readGuestRatings():GuestRatings {
  try { const raw=JSON.parse(sessionStorage.getItem(key)??'{}');
    return Object.fromEntries(Object.entries(raw).filter(([id,r])=>/^[1-9][0-9]{0,9}$/.test(id)&&Number(id)<=2147483647&&typeof r==='number'&&r>=.5&&r<=5&&Number.isInteger(r*2)).slice(0,100)) as GuestRatings;
  } catch { return {}; }
}
export function storeGuestRatings(ratings:GuestRatings){try{sessionStorage.setItem(key,JSON.stringify(ratings));}catch{/* In-memory draft still works. */}}
