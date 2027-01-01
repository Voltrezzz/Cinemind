import type { FormEvent } from 'react';
import { useEffect, useState } from 'react';
import { isCatalog, isDemo } from './client';
import type { Profile } from './types';
import { Avatar, AvatarPicker } from './AvatarPicker';

export function AccountPanel({profile, configured, busy, error, notice, guestCount, onAuth, onClose, onSignOut}:{
  profile:Profile|null; configured:boolean|null; busy:boolean; error:string; notice:string;
  onAuth:(mode:'login'|'register', data:FormData, form:HTMLFormElement)=>Promise<void>;
  guestCount:number; onClose:()=>void; onSignOut:()=>Promise<void>;
}) {
  const [mode,setMode]=useState<'login'|'register'>('login');
  const [avatar,setAvatar]=useState('');
  const [editing,setEditing]=useState(false);
  useEffect(()=>{if(notice){setAvatar('');setMode('login');}},[notice]);
  const register=!isCatalog||mode==='register';
  function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=event.currentTarget;
    const submitter=(event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement|null;
    void onAuth(isCatalog?mode:submitter?.value==='register'?'register':'login',new FormData(form),form);
  }
  return <section className="account-panel" aria-label="Account">
    <div className="account-heading"><Avatar name={profile?.username} large value={profile?.avatar??(register?avatar:'')}/>
      {register&&!profile&&<button className="edit-picture" type="button" disabled={busy} onClick={()=>setEditing(true)}>{avatar?'Change avatar':'Choose avatar'}</button>}
      {editing&&<AvatarPicker register value={avatar} onSave={async value=>setAvatar(value)} onClose={()=>setEditing(false)}/>}<button type="button" className="account-close" onClick={onClose} aria-label="Close account panel">×</button></div>
    <h2>{profile?'Your profile':isCatalog&&mode==='register'?'Create your account':'Your cinema, your story.'}</h2>
    {profile?<><p>{isDemo?'Your preferences stay in this offline demo browser.':`Signed in as @${profile.username}`}</p>{!isDemo&&<button className="secondary" onClick={onSignOut} disabled={busy}>Sign out</button>}</>:
      <form onSubmit={submit}>
        {register&&<input type="hidden" name="avatar" value={avatar}/> }
        {isCatalog&&<p className="muted">Save your ratings, track watched films and connect with friends on any device.</p>}
        {guestCount>0&&<p className="draft-notice">{guestCount} rating {guestCount===1?'draft':'drafts'} ready to save. Signing in will attach new ratings to this account; existing account ratings are kept.</p>}
        {isCatalog&&<div className="auth-tabs"><button type="button" aria-pressed={mode==='login'} onClick={()=>setMode('login')}>Log in</button><button type="button" aria-pressed={mode==='register'} onClick={()=>setMode('register')}>Register</button></div>}
        {isCatalog&&configured===false&&<p className="notice" role="status">Online accounts are not connected yet. You can still browse the movie catalog.</p>}
        {(!isCatalog||mode==='register')&&<label>Username<input name="username" autoComplete="username" minLength={3} maxLength={32} pattern={isCatalog?'[A-Za-z0-9_]{3,32}':undefined} placeholder={isCatalog?'Your unique handle':undefined} required/></label>}
        {isCatalog&&<label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required/></label>}
        <label>Password<input name="password" type="password" autoComplete={isCatalog&&mode==='register'?'new-password':'current-password'} minLength={isCatalog&&mode==='register'?8:undefined} maxLength={128} required/></label>
        {(!isCatalog||mode==='register')&&<small>New passwords must be at least 8 characters.</small>}
        {isCatalog?<><button className="primary auth-cta" type="submit" disabled={busy||configured!==true}>{busy?'Connecting…':mode==='register'?'Sign up':'Sign in'}</button><button type="button" className="text-button" disabled={busy} onClick={()=>setMode(m=>m==='login'?'register':'login')}>{mode==='login'?'Create account':'Already have an account? Sign in'}</button></>:
          <div className="button-row"><button className="primary" type="submit" value="login" disabled={busy}>Sign in</button><button className="secondary" type="submit" value="register" disabled={busy}>Create account</button></div>}
      </form>}
    {notice&&<p className="notice" role="status">{notice}</p>}
    {error&&<p className="error" role="alert">{error}</p>}
  </section>;
}
