import {useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {MovieIcon, icons} from './MovieIcon';

export function Avatar({name,value='',large=false}:{name?:string;value?:string;large?:boolean}) {
  const icon=value.startsWith('icon:')?value.slice(5):'';
  const photo=value.length<=65536&&/^data:image\/(webp|jpeg);base64,[a-zA-Z0-9+/]+={0,2}$/.test(value);
  return <span className={'avatar '+(large?'avatar-large ':'')+(name||value?'':'avatar-guest')} aria-hidden="true">
    {Object.hasOwn(icons,icon)?<MovieIcon id={icon as keyof typeof icons}/>:photo?<img alt="" src={value}/>:
      name?name.slice(0,2).toUpperCase():<span className="avatar-silhouette"/>}
  </span>;
}

function crop(image:HTMLImageElement, zoom:number, x:number, y:number){
  const canvas=document.createElement('canvas');
  canvas.width=canvas.height=256;
  const ctx=canvas.getContext('2d');
  if(!ctx)throw new Error('Image editing unavailable in this browser.');
  const w=image.naturalWidth, h=image.naturalHeight, side=Math.min(w,h)/zoom;
  ctx.fillStyle='#191922';ctx.fillRect(0,0,256,256);ctx.imageSmoothingQuality='high';
  ctx.drawImage(image,(w-side)*x/100,(h-side)*y/100,side,side,0,0,256,256);
  for(const quality of [.88,.72,.5,.32]){
    let data=canvas.toDataURL('image/webp',quality);
    if(!data.startsWith('data:image/webp;'))data=canvas.toDataURL('image/jpeg',quality);
    if(data.length<=65536)return data;
  }
  throw new Error('Try a smaller photo.');
}

export function AvatarPicker({name,value='',onSave,onClose,register=false}:{
  name?:string;value?:string;onSave:(value:string)=>Promise<void>;onClose:()=>void;register?:boolean;
}){
  const dialog=useRef<HTMLDialogElement>(null);
  const file=useRef<HTMLInputElement>(null);
  const [draft,setDraft]=useState(value);
  const [photo,setPhoto]=useState<HTMLImageElement>();
  const [position,setPosition]=useState([1,50,50]);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  useEffect(()=>{const el=dialog.current!;el.showModal();return ()=>el.close();},[]);
  function adjust(image:HTMLImageElement,next:number[]){
    try{setDraft(crop(image,next[0],next[1],next[2]));setPosition(next);setError('');setPhoto(image);}
    catch(e){setError((e as Error).message);}
  }
  async function read(input:File){
    if(input.size>5*1024*1024||!['image/jpeg','image/png','image/webp'].includes(input.type)){
      setError('Choose a JPG, PNG or WebP photo up to 5 MB.');return;
    }
    setBusy(true);
    const url=URL.createObjectURL(input);
    try{
      const image=new Image();image.src=url;await image.decode();
      if(!image.naturalWidth||image.naturalWidth*image.naturalHeight>32000000)throw new Error();
      adjust(image,[1,50,50]);
    }catch{setError('Could not open that image. Try a smaller JPG, PNG or WebP.');}
    finally{URL.revokeObjectURL(url);setBusy(false);}
  }
  function choose(next:string){setPhoto(undefined);setDraft(next);setError('');}
  async function save(){
    setBusy(true);
    try{await onSave(draft);onClose();}
    catch{setError('Could not save your avatar. Please try again.');setBusy(false);}
  }
  return createPortal(<dialog ref={dialog} className="avatar-dialog" aria-labelledby="avatar-title" onCancel={e=>{e.preventDefault();if(!busy)onClose();}}>
    <div className="avatar-heading"><h2 id="avatar-title">Choose your avatar</h2><button disabled={busy} onClick={onClose} aria-label="Close avatar picker">×</button></div>
    <div className="avatar-preview">
      <Avatar name={name} value={draft} large/>
      <div><button className="secondary" disabled={busy} onClick={()=>file.current?.click()}>Upload photo</button>
        <input ref={file} type="file" hidden accept="image/png,image/jpeg,image/webp" aria-label="Upload profile photo" onChange={e=>{
          const input=e.target.files?.[0];if(input)void read(input);e.target.value='';
        }}/>
        <small>JPG, PNG or WebP · Up to 5 MB</small>
        {draft&&<button disabled={busy} className="text-button" onClick={()=>choose('')}>Remove picture</button>}</div>
    </div>
    {photo&&<div className="crop-controls">{['Zoom','Horizontal','Vertical'].map((label,i)=>
      <label key={label}>{label}<input type="range" min={i?0:1} max={i?100:3} step={i?1:.05} value={position[i]} disabled={busy}
        onChange={e=>adjust(photo,position.map((v,index)=>index===i?Number(e.target.value):v))}/></label>)}</div>}
    {register&&draft.startsWith('data:')&&<p className="muted">Your cropped photo stays on this browser until you confirm your email and sign in here.</p>}
    <h3>Movie icons</h3>
    <div className="icon-gallery">{Object.entries(icons).map(([id,label])=>
      <button key={id} disabled={busy} aria-pressed={draft==='icon:'+id} onClick={()=>choose('icon:'+id)}>
        <Avatar value={'icon:'+id}/>{label}
      </button>)}</div>
    {error&&<p className="error" role="alert">{error}</p>}
    <div className="avatar-save"><button className="secondary" disabled={busy} onClick={onClose}>Cancel</button>
      <button className="primary" disabled={busy||!!error} onClick={save}>{register?'Use avatar':'Save avatar'}</button></div>
  </dialog>,document.body);
}
