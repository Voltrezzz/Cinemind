import type { FormEvent } from 'react';
import { useState } from 'react';
import { isCatalog, isDemo } from './client';
import type { Profile } from './types';

export function AccountPanel({profile, configured, busy, error, notice, onAuth, onClose, onSignOut}:{
  profile:Profile|null; configured:boolean|null; busy:boolean; error:string; notice:string;
  onAuth:(mode:'login'|'register', data:FormData, form:HTMLFormElement)=>Promise<void>;
  onClose:()=>void; onSignOut:()=>Promise<void>;
}) {
  const [mode,setMode]=useState<'login'|'register'>('login');
  function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=event.currentTarget;
    const submitter=(event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement|null;
    void onAuth(isCatalog?mode:submitter?.value==='register'?'register':'login',new FormData(form),form);
  }
  return <section className="account-panel" aria-label="Account">
    <div className="account-heading"><h2>{profile?'Your profile':isCatalog&&mode==='register'?'Create your account':'Sign in to Cinemind'}</h2><button type="button" className="text-button" onClick={onClose} aria-label="Close account panel">Close</button></div>
    {profile?<><p>{isDemo?'Your preferences stay in this offline demo browser.':`Signed in as @${profile.username}`}</p>{!isDemo&&<button className="secondary" onClick={onSignOut} disabled={busy}>Sign out</button>}</>:
      <form onSubmit={submit}>
        {isCatalog&&<p className="muted">Save your ratings, track watched films and connect with friends on any device.</p>}
        {isCatalog&&configured===false&&<p className="notice" role="status">Online accounts are not connected yet. You can still browse the movie catalog.</p>}
        {(!isCatalog||mode==='register')&&<label>Username<input name="username" autoComplete="username" minLength={3} maxLength={32} pattern={isCatalog?'[A-Za-z0-9_]{3,32}':undefined} placeholder={isCatalog?'Your unique handle':undefined} required/></label>}
        {isCatalog&&<label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required/></label>}
        <label>Password<input name="password" type="password" autoComplete={isCatalog&&mode==='register'?'new-password':'current-password'} minLength={isCatalog&&mode==='register'?12:undefined} maxLength={128} required/></label>
        {(!isCatalog||mode==='register')&&<small>New passwords must be at least 12 characters.</small>}
        {isCatalog?<><button className="primary" type="submit" disabled={busy||configured!==true}>{mode==='register'?'Sign up':'Sign in'}</button><button type="button" className="text-button" disabled={busy} onClick={()=>setMode(m=>m==='login'?'register':'login')}>{mode==='login'?'Create account':'Already have an account? Sign in'}</button></>:
          <div className="button-row"><button className="primary" type="submit" value="login" disabled={busy}>Sign in</button><button className="secondary" type="submit" value="register" disabled={busy}>Create account</button></div>}
      </form>}
    {notice&&<p className="notice" role="status">{notice}</p>}
    {error&&<p className="error" role="alert">{error}</p>}
  </section>;
}
