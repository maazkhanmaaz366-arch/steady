import { useEffect, useRef, useState } from 'react';
import { Activity, Check, ChevronDown, Clock3, Eye, Leaf, Mic, Pause, Play, RotateCcw, Send, ShieldCheck, Sparkles, Trash2, UserRound, X } from 'lucide-react';
import { create } from 'zustand';
import { useSteadyVoice, VoiceControls } from './voice';
import { FloatingBot, type EmotionType } from './FloatingBot';
import './mind.css';
import './chat.css';

type Mind={emotion:{name:string;strength:number};appraisal:{matters:boolean;can_handle:boolean};needs:{autonomy:number;competence:number;relatedness:number};goal:{text:string;minutes:number;status:string};student:{stress:number;stuck_minutes:number;topic:string};why:string;principle:string;move:string};
type Msg={role:'assistant'|'user';text:string;time:string;principle?:string;why?:string;source?:string};
type Preferences={preferred_name:string;course:string;response_style:'warm'|'concise'|'direct';explanation_style:'hints_first'|'examples_first';focus_minutes:15|25|45};
type Store={messages:Msg[];mind:Mind;add:(m:Msg)=>void;updateLast:(m:Partial<Msg>)=>void;setMind:(m:Mind)=>void;reset:()=>void};
const initial:Mind={emotion:{name:'hope',strength:42},appraisal:{matters:true,can_handle:true},needs:{autonomy:58,competence:46,relatedness:62},goal:{text:'Choose one small next step',minutes:10,status:'ready'},student:{stress:30,stuck_minutes:0,topic:'study'},why:'A small choice makes the next step feel manageable.',principle:'Self-Determination Theory · autonomy',move:'offer_choices'};
const greeting=():Msg=>({role:'assistant',text:'Welcome back. What would you like to focus on in this session?',time:time(),principle:'Self-Directed Planning'});
const useStore=create<Store>(set=>({messages:[greeting()],mind:initial,add:m=>set(s=>({messages:[...s.messages,m]})),updateLast:m=>set(s=>({messages:s.messages.map((item,index)=>index===s.messages.length-1?{...item,...m}:item)})),setMind:mind=>set({mind}),reset:()=>set({messages:[greeting()],mind:initial})}));
const starters=['Break into 10m chunks','Feeling overwhelmed','Quiz me now'];
const API_URL=(import.meta.env.VITE_API_URL||'http://127.0.0.1:8010').replace(/\/$/,'');
const durations=[15,25,45] as const;
const preferenceKey='steady.study.preferences';
const rememberKey='steady.memory.enabled';
function loadPreferences():Preferences{const fallback:Preferences={preferred_name:'',course:'',response_style:'warm',explanation_style:'hints_first',focus_minutes:25};try{const stored=JSON.parse(localStorage.getItem(preferenceKey)||'{}');return {...fallback,...stored}}catch{return fallback}}
function browserSessionId(){try{let id=localStorage.getItem('steady.session.id');if(!id){id=typeof crypto.randomUUID==='function'?crypto.randomUUID():`steady-${Date.now()}-${Math.random().toString(36).slice(2)}`;localStorage.setItem('steady.session.id',id)}return id}catch{return `steady-${Date.now()}-${Math.random().toString(36).slice(2)}`}}
function memoryPreference(){try{return localStorage.getItem(rememberKey)!=='false'}catch{return true}}
function isCrisisMessage(text:string){return /\b(kill myself|end my life|suicid\w*|self[- ]?harm|hurt myself|want to die|don't want to live|do not want to live)\b/i.test(text)}
function displaySource(source?:string){if(source==='openrouter'||source==='gemini'||source==='groq')return 'AI';if(source==='unavailable')return 'AI unavailable';if(source==='safety')return 'safety support';if(source==='offline')return 'connection unavailable';if(source==='rules')return 'rules fallback';return source||''}

export default function App(){
  const {messages,mind,add,updateLast,setMind,reset}=useStore();
  const [input,setInput]=useState('');
  const [busy,setBusy]=useState(false);
  const [mode,setMode]=useState<'live'|'demo'>('live');
  const [sessionId]=useState(browserSessionId);
  const [preferences,setPreferences]=useState<Preferences>(loadPreferences);
  const [rememberContext,setRememberContext]=useState(memoryPreference);
  const [memorySummary,setMemorySummary]=useState('');
  const [memoryMessages,setMemoryMessages]=useState(0);
  const [preferencesSaved,setPreferencesSaved]=useState(false);
  const [sessionMinutes,setSessionMinutes]=useState<15|25|45>(()=>loadPreferences().focus_minutes);
  const [remaining,setRemaining]=useState(()=>loadPreferences().focus_minutes*60);
  const [running,setRunning]=useState(false);
  const [mindOpen,setMindOpen]=useState(false);
  const [recording,setRecording]=useState(false);
  const [audioTalking,setAudioTalking]=useState(false);
  const [mouthOpen,setMouthOpen]=useState(0);
  const deadline=useRef(0);
  const pane=useRef<HTMLDivElement>(null);
  const voice=useSteadyVoice();
  const recorder=useRef<MediaRecorder|null>(null);
  const recorderChunks=useRef<Blob[]>([]);
  const audioContext=useRef<AudioContext|null>(null);
  const audioChain=useRef<Promise<void>>(Promise.resolve());
  const lastUserAt=useRef(Date.now());
  const checkinSent=useRef(false);
  const percent=Math.round((1-remaining/(sessionMinutes*60))*100);
  const tone=mind.emotion.name==='concern'?'Reassuring':mind.emotion.name==='joy'?'Celebrating':mind.emotion.name==='calm'?'Calm':'Encouraging';
  const expression:EmotionType=(['calm','concern','hope','joy'] as string[]).includes(mind.emotion.name)?mind.emotion.name as EmotionType:'hope';
  const appraisal=mind.appraisal.matters?(mind.appraisal.can_handle?'Benign challenge':'Meaningful, needs support'):'Low stakes';
  const latestAssistant=messages.reduce((latest,message,index)=>message.role==='assistant'?index:latest,-1);

  useEffect(()=>{const el=pane.current;if(el)el.scrollTo({top:el.scrollHeight,behavior:'smooth'});},[messages,busy]);
  useEffect(()=>{if(!voice.enabled&&audioContext.current){void audioContext.current.close().catch(()=>{});audioContext.current=null;setAudioTalking(false);setMouthOpen(0)}},[voice.enabled]);
  useEffect(()=>{try{localStorage.setItem(preferenceKey,JSON.stringify(preferences))}catch{}},[preferences]);
  useEffect(()=>{try{localStorage.setItem(rememberKey,String(rememberContext))}catch{}},[rememberContext]);
  useEffect(()=>{fetch(`${API_URL}/memory/${encodeURIComponent(sessionId)}`).then(response=>response.ok?response.json():null).then(data=>{if(data){setMemorySummary(data.summary||'');setMemoryMessages(data.recent_messages||0)}}).catch(()=>{})},[sessionId]);
  useEffect(()=>{if(!running)return;const id=window.setInterval(()=>{const left=Math.max(0,Math.ceil((deadline.current-Date.now())/1000));setRemaining(left);if(left===0){setRunning(false);if(!checkinSent.current){checkinSent.current=true;window.setTimeout(()=>{if(Date.now()-lastUserAt.current>=10*60_000)void proactiveCheckin();},0);}}},250);return()=>window.clearInterval(id);},[running]);

  async function send(value=input){
    const text=value.trim();if(!text||busy)return;lastUserAt.current=Date.now();checkinSent.current=false;
    // Create and resume the playback context during the user's click/Enter gesture.
    // Creating it only after the streamed response arrives can be blocked by autoplay policy.
    if(voice.enabled&&typeof AudioContext!=='undefined'){
      try{const context=audioContext.current||(audioContext.current=new AudioContext());if(context.state==='suspended')void context.resume().catch(error=>console.warn('Kokoro audio context could not resume',error));}catch(error){console.warn('Kokoro audio context could not be created',error)}
    }
    setInput('');add({role:'user',text,time:time()});setBusy(true);
    let reply='',next:Mind=mind,source='unavailable',audioReceived=false;
    try{
      if(mode==='live'){
        const response=await fetch(`${API_URL}/chat/stream`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,session_id:sessionId,remember_context:rememberContext,voice_enabled:voice.enabled,preferences,history:messages.slice(-6).map(m=>({role:m.role,content:m.text.slice(0,1200)}))})});
        if(!response.ok||!response.body)throw new Error('API unavailable');
        add({role:'assistant',text:'',time:time(),source:'AI'});const reader=response.body.getReader();const decoder=new TextDecoder();let buffer='';
        while(true){
          const {value,done}=await reader.read();if(done)break;
          buffer+=decoder.decode(value,{stream:true});const frames=buffer.split(/\r?\n\r?\n/);buffer=frames.pop()||'';
          for(const frame of frames){
            const type=frame.match(/^event:\s*(\w+)/m)?.[1];const data=frame.match(/^data:\s*(.*)$/m)?.[1];if(!data)continue;
            const payload=JSON.parse(data);
            if(type==='meta'){next=payload.mind;source=payload.reply_source||'unavailable';setMind(next)}
            else if(type==='mind'){next=payload.mind;setMind(next)}
            else if(type==='reset'){reply='';updateLast({text:''});}
            else if(type==='error'){reply=payload.message||'The reasoning model is unavailable. Check its configuration, then try again.';source='unavailable';updateLast({text:reply,source,why:'No model reply was returned.',principle:'AI service status'});}
            else if(type==='text'){
              reply+=(reply?' ':'')+payload.text;updateLast({text:reply,source,why:next.why,principle:next.principle});
            }
            else if(type==='audio_unavailable'){
              // Keep the transcript visible without switching to device speech.
            }
            else if(type==='audio'){
              audioReceived=true;
              if(!voice.enabled){const sentence=payload.text||'';reply+=(reply?' ':'')+sentence;updateLast({text:reply,source,why:next.why,principle:next.principle});}
              else{
                audioChain.current=audioChain.current.then(async()=>{await playAudio(payload.audio,()=>{const sentence=payload.text||'';if(sentence){reply+=(reply?' ':'')+sentence;updateLast({text:reply,source,why:next.why,principle:next.principle});}});});}
            }
          }
        }
        await audioChain.current;
        // Some streamed turns can arrive as text-only (for example, when a
        // sentence TTS task fails). Retry the complete reply through the same
        // backend Kokoro engine so the failure is visible and recoverable.
        if(voice.enabled&&reply&&source!=='unavailable'&&!audioReceived){
          try{
            const response=await fetch(`${API_URL}/tts`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:reply,emotion:next.emotion?.name||'calm'})});
            if(!response.ok){const detail=await response.text();throw new Error(`Kokoro retry failed (${response.status}): ${detail}`)}
            const payload=await response.json();
            await playAudio(payload.audio);
          }catch(error){console.warn('Kokoro voice retry failed; check backend /tts response',error)}
        }
      }else{[reply,next]=script(text,mind);source='demo';}
    }catch{if(mode==='demo'||isCrisisMessage(text)){[reply,next]=script(text,mind);source=mode==='demo'?'demo':'safety';}else{reply='I couldn’t reach the reasoning model. Check that the API is running, then try again.';source='unavailable';}}
    if(source==='demo'){const oldStrength=mind.emotion.strength;const target=Math.max(oldStrength-25,Math.min(oldStrength+25,next.emotion.strength));next={...next,emotion:{...next.emotion,strength:Math.round(oldStrength*.85+target*.15)}};}
    setMind(next);const currentMessages=useStore.getState().messages;if(mode==='live'&&currentMessages[currentMessages.length-1]?.role==='assistant'){if(!reply){reply='The reasoning model returned no reply. Please try again.';source='unavailable';}updateLast({text:reply,why:next.why,principle:next.principle,source});}else add({role:'assistant',text:reply,time:time(),why:next.why,principle:next.principle,source});if(mode==='live'&&reply&&source!=='unavailable'&&rememberContext){setMemoryMessages(count=>Math.min(6,count+2));setMemorySummary(`Study area: ${next.student.topic}. Current next step: ${next.goal.text}`)}setBusy(false);
  }
  async function playAudio(encoded:string,onPlaybackStart?:()=>void):Promise<boolean>{try{const context=audioContext.current||(audioContext.current=new AudioContext());if(context.state==='suspended')await context.resume();const bytes=Uint8Array.from(atob(encoded),char=>char.charCodeAt(0));const decoded=await context.decodeAudioData(bytes.buffer);const source=context.createBufferSource();const analyser=context.createAnalyser();analyser.fftSize=256;source.buffer=decoded;source.connect(analyser);analyser.connect(context.destination);const bins=new Uint8Array(analyser.frequencyBinCount);setAudioTalking(true);let frame=0,lastUpdate=0;const animate=(now:number)=>{analyser.getByteFrequencyData(bins);const volume=bins.reduce((sum,value)=>sum+value,0)/bins.length;setAudioTalking(volume>5);if(now-lastUpdate>40){setMouthOpen(Math.min(1,volume/55));lastUpdate=now}frame=requestAnimationFrame(animate)};animate(0);await new Promise<void>(resolve=>{source.onended=()=>{cancelAnimationFrame(frame);setAudioTalking(false);setMouthOpen(0);resolve()};requestAnimationFrame(()=>{onPlaybackStart?.();source.start()})});return true}catch(error){console.warn('Kokoro audio playback failed',error);onPlaybackStart?.();setAudioTalking(false);setMouthOpen(0);return false}}
  function startOrPause(){
    if(running){setRunning(false);return;}
    const seconds=remaining>0?remaining:sessionMinutes*60;
    setRemaining(seconds);deadline.current=Date.now()+seconds*1000;checkinSent.current=false;setRunning(true);
  }
  function chooseDuration(minutes:15|25|45){setRunning(false);setSessionMinutes(minutes);setRemaining(minutes*60);}
  function savePreferences(){setPreferencesSaved(false);const saved=rememberContext?fetch(`${API_URL}/memory/${encodeURIComponent(sessionId)}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(preferences)}).catch(()=>{}):Promise.resolve();saved.finally(()=>{setPreferencesSaved(true);window.setTimeout(()=>setPreferencesSaved(false),1800)});if(preferences.focus_minutes!==sessionMinutes)chooseDuration(preferences.focus_minutes)}
  function clearMemory(){fetch(`${API_URL}/memory/${encodeURIComponent(sessionId)}`,{method:'DELETE'}).catch(()=>{});sessionsReset();setMemoryMessages(0);setMemorySummary('')}
  function sessionsReset(){setRunning(false);setRemaining(sessionMinutes*60);reset()}
  function toggleMemory(enabled:boolean){setRememberContext(enabled);if(!enabled){fetch(`${API_URL}/memory/${encodeURIComponent(sessionId)}`,{method:'DELETE'}).catch(()=>{});setMemoryMessages(0);setMemorySummary('')}}
  async function mic(){if(recording){recorder.current?.stop();setRecording(false);return;}try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});const media=new MediaRecorder(stream);recorder.current=media;recorderChunks.current=[];media.ondataavailable=event=>{if(event.data.size)recorderChunks.current.push(event.data)};media.onstop=async()=>{stream.getTracks().forEach(track=>track.stop());const audio=new Blob(recorderChunks.current,{type:media.mimeType||'audio/webm'});const form=new FormData();form.append('file',audio,'steady-input.webm');try{const response=await fetch(`${API_URL}/transcribe`,{method:'POST',body:form});if(!response.ok)throw new Error('transcription unavailable');const data=await response.json();if(data.text)setInput(data.text);}catch{setInput(current=>current||'Voice transcription is not configured yet. You can type your message instead.')}};media.start();setRecording(true);}catch{setInput(current=>current||'Microphone access was unavailable. You can type your message instead.')}}
  async function proactiveCheckin(){try{const response=await fetch(`${API_URL}/checkin?session_id=${encodeURIComponent(sessionId)}&goal=${encodeURIComponent(mind.goal.text)}&remember_context=${rememberContext}`,{method:'POST'});if(!response.ok)throw new Error('check-in unavailable');const data=await response.json();setMind(data.mind);add({role:'assistant',text:data.reply,time:time(),why:data.mind.why,principle:data.mind.principle,source:data.reply_source||'openrouter'});}catch{add({role:'assistant',text:'The reasoning model is unavailable. Check its provider access, then try again.',time:time(),why:'No model response was returned.',principle:'AI service status',source:'unavailable'});}}

  return <main className="steady-shell">
    <header className="session-header">
      <div className="identity"><i className="status-dot"/><strong>Steady AI</strong><span className="tone-pill"><i/>{tone}<b>· Warm &amp; supportive</b></span>
        <button className="mode-switch" onClick={()=>setMode(mode==='live'?'demo':'live')} title="Switch live and demo mode"><Activity/>{mode==='live'?'Live AI':'Demo mode'}<ChevronDown/></button>
      </div>
      <div className="header-tools"><span className="time-pill"><Clock3/>{formatTime(remaining)} <small>({percent}%)</small></span><VoiceControls voice={voice}/></div>
    </header>

    <section className="chat-stage" aria-label="Study conversation">
      <div className="chat-scroll" ref={pane} role="log" aria-live="polite" aria-relevant="additions text">
        {messages.map((message,index)=><div className={'chat-row '+message.role} key={`${message.time}-${index}`}>
          {message.role==='assistant'&&index===latestAssistant&&<FloatingBot emotion={expression} isSpeaking={audioTalking} mouthOpen={mouthOpen}/>}
          <div className="chat-message">
            {message.role==='assistant'&&<div className="message-meta"><b>Steady</b><span>{message.time}</span>{message.source&&<span className="source-label">· {displaySource(message.source)}</span>}</div>}
            <div className={'chat-bubble '+message.role}>{message.text}</div>
            {message.role==='assistant'&&<div className="message-note"><span>{message.time}</span><i>·</i><b>{friendlyPrinciple(message.principle||mind.principle)}</b></div>}
            {message.role==='user'&&<div className="user-time">{message.time}</div>}
          </div>
        </div>)}
        {busy&&<div className="chat-row"><div className="typing-dots" role="status" aria-label="Steady is replying"><i/><i/><i/></div></div>}
      </div>
      <div className="composer-area">
        {messages.length<=1&&<div className="quick-prompts">{starters.map(prompt=><button key={prompt} onClick={()=>send(prompt)}>{prompt}</button>)}</div>}
        <div className="message-composer">
          <input aria-label="Message Steady" value={input} onChange={event=>setInput(event.target.value)} onKeyDown={event=>event.key==='Enter'&&send()} placeholder="Tell Steady how you’re feeling or adjust your study pace…"/>
          <button className={'mic-button '+(recording?'recording':'')} onClick={mic} title={recording?'Stop recording':'Record voice message'} aria-label={recording?'Stop recording':'Record voice message'}><Mic/></button>
          <button className="send-button" disabled={!input.trim()||busy} onClick={()=>send()} aria-label="Send message"><Send/></button>
        </div>
      </div>
    </section>

    <section className="session-dock" aria-label="Focus timer">
      <div className="dock-goal"><Sparkles/><span>{running?'Focus block in progress':'Ready when you are'}</span><b>{mind.goal.text}</b></div>
      <div className="timer-controls">
        <div className="duration-choices" aria-label="Session length">{durations.map(minutes=><button key={minutes} className={sessionMinutes===minutes?'selected':''} aria-pressed={sessionMinutes===minutes} onClick={()=>chooseDuration(minutes)}>{minutes}m</button>)}</div>
        <button className="timer-action" onClick={startOrPause}>{running?<><Pause/> Pause</>:<><Play/> Start</>}</button>
        <button className="timer-reset" onClick={()=>{setRunning(false);setRemaining(sessionMinutes*60);checkinSent.current=false}}><RotateCcw/> Reset</button>
        <button className={'inspect-button '+(mindOpen?'active':'')} onClick={()=>setMindOpen(value=>!value)} aria-expanded={mindOpen}><Eye/> Inspect Mind</button>
      </div>
      <footer className="session-footer"><span><ShieldCheck/> AI companion · your messages guide each reply</span><span>{running?'Session in progress':'Choose a pace that works for you'}</span></footer>
    </section>

    <div className={'mind-backdrop '+(mindOpen?'shown':'')} onClick={()=>setMindOpen(false)} aria-hidden={!mindOpen}/>
    <aside className={'mind-drawer '+(mindOpen?'open':'')} aria-label="Mind and motivation details" aria-hidden={!mindOpen}>
      <div className="drawer-heading"><div><span>STEADY'S APPROACH</span><h2>Inspect Mind</h2></div><button onClick={()=>setMindOpen(false)} aria-label="Close mind drawer"><X/></button></div>
      <div className="appraisal-row"><span>Appraisal:</span><strong>{appraisal}</strong><i>·</i><strong>{mind.needs.autonomy>=65?'High choice agency':'Self-directed pace'}</strong><span className="principle-chip">{friendlyPrinciple(mind.principle)}</span></div>
      <div className="need-bars"><Need name="Autonomy" value={mind.needs.autonomy}/><Need name="Competence" value={mind.needs.competence}/><Need name="Relatedness" value={mind.needs.relatedness}/></div>
      <div className="goal-line"><Sparkles/><span>Current goal</span><b>{mind.goal.text}</b></div>
      <p className="drawer-note">These indicators explain how Steady is supporting choice, confidence, connection, and a manageable next step. They are not a diagnosis or a rating of you.</p>
      <section className="personalization-section" aria-label="Study preferences and memory">
        <div className="personalization-title"><UserRound/><div><b>Your study settings</b><span>Personalize how Steady helps</span></div></div>
        <label className="preference-field">Name to use <small>Optional; a nickname is fine</small><input maxLength={40} value={preferences.preferred_name} onChange={event=>setPreferences({...preferences,preferred_name:event.target.value})} placeholder="What should Steady call you?"/></label>
        <label className="preference-field">Course or focus <small>Optional</small><input maxLength={80} value={preferences.course} onChange={event=>setPreferences({...preferences,course:event.target.value})} placeholder="e.g. Data Structures"/></label>
        <div className="preference-grid">
          <label className="preference-field">Reply style<select value={preferences.response_style} onChange={event=>setPreferences({...preferences,response_style:event.target.value as Preferences['response_style']})}><option value="warm">Warm and patient</option><option value="concise">Concise</option><option value="direct">Direct</option></select></label>
          <label className="preference-field">Help style<select value={preferences.explanation_style} onChange={event=>setPreferences({...preferences,explanation_style:event.target.value as Preferences['explanation_style']})}><option value="hints_first">Hints first</option><option value="examples_first">Examples first</option></select></label>
        </div>
        <label className="preference-field">Default focus block<select value={preferences.focus_minutes} onChange={event=>setPreferences({...preferences,focus_minutes:Number(event.target.value) as Preferences['focus_minutes']})}><option value={15}>15 minutes</option><option value={25}>25 minutes</option><option value={45}>45 minutes</option></select></label>
        <label className="remember-toggle"><input type="checkbox" checked={rememberContext} onChange={event=>toggleMemory(event.target.checked)}/><span><b>Remember my study context</b><small>Keep the last 6 messages and a short note about your course and next step.</small></span></label>
        <div className="memory-summary"><span>{rememberContext?'Saved study context':'Memory is off'} · {memoryMessages} of 6 recent messages</span>{memorySummary&&rememberContext&&<p>{memorySummary}</p>}</div>
        <p className="memory-privacy">Memory stays in this app’s local SQLite database. When Live AI is on, the recent context and preferences are sent with your message to the configured model provider. Avoid putting private or identifying details here.</p>
        <div className="preference-actions"><button onClick={savePreferences}><Check/>{preferencesSaved?'Saved':'Save settings'}</button><button onClick={clearMemory}><Trash2/> Clear chat memory</button></div>
      </section>
    </aside>
  </main>;
}

function Need({name,value}:{name:string;value:number}){return <div className="need-meter"><div><span>{name}</span><b>{value}%</b></div><div className="meter-track"><i style={{width:`${value}%`}}/></div></div>}
function friendlyPrinciple(value:string){const text=value.toLowerCase();if(text.includes('goal')||text.includes('planning'))return 'Self-Directed Planning';if(text.includes('autonomy')||text.includes('choice'))return 'Choice-led Learning';if(text.includes('competence')||text.includes('hint'))return 'Hint-first Learning';if(text.includes('relatedness')||text.includes('peer'))return 'Supportive Connection';if(text.includes('appraisal')||text.includes('lazarus')||text.includes('concern'))return 'Supportive Pacing';return 'Steady Study Support';}
function formatTime(seconds:number){const minutes=Math.floor(seconds/60);const rest=seconds%60;return `${String(minutes).padStart(2,'0')}:${String(rest).padStart(2,'0')}`;}
function time(){return new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});}

function script(text:string,old:Mind):[string,Mind]{const t=text.toLowerCase();if(/\b(kill myself|end my life|suicid\w*|self[- ]?harm|hurt myself|want to die|don't want to live|do not want to live)\b/i.test(t))return ["I’m really sorry this feels so hard. I’m an AI and can’t keep you safe on my own. Please tell a trusted adult or someone nearby right now, and contact local emergency services if you may be in immediate danger. Can you reach someone now?",{...old,emotion:{name:'concern',strength:95},appraisal:{matters:true,can_handle:false},student:{...old.student,stress:100},move:'connect_to_real_person',why:'Your safety matters; support from a trusted person is the next step.',principle:'Safety · connect with real-world support'}];if(/can't solve|cannot solve|cant solve/.test(t)&&old.move==='suggest_break')return ['I hear how stuck you feel. We do not have to solve the whole bug right now. What is the exact first error line you see? I will help you understand that clue first.',{...old,emotion:{name:'concern',strength:72},appraisal:{matters:true,can_handle:true},needs:{...old.needs,competence:Math.min(95,old.needs.competence+5)},goal:{text:'Read the first error line together',minutes:5,status:'ready'},move:'offer_hint',why:'The whole bug feels too big, so we can focus on one clue and build competence.',principle:'Self-Determination Theory · competence through a hint ladder'}];if(/overwhelm|give up|stuck/.test(t))return ['That sounds like a lot to carry right now. You don’t have to solve everything at once—would you rather take a short reset or look at just the first step?',{...old,emotion:{name:'concern',strength:72},appraisal:{matters:true,can_handle:true},student:{...old.student,stress:78},needs:{...old.needs,relatedness:Math.min(90,old.needs.relatedness+8)},goal:{text:'Take a short reset, then choose one step',minutes:5,status:'ready'},why:'The strain sounds high, so a smaller choice protects wellbeing.',principle:'Lazarus · concern with support',move:'suggest_break'}];if(/fixed|solved/.test(t))return ['You stuck with it and found a way through—that’s real progress. Want to notice what helped, then choose what comes next?',{...old,emotion:{name:'joy',strength:Math.min(88,old.emotion.strength+18)},appraisal:{matters:true,can_handle:true},student:{...old.student,stress:18},needs:{...old.needs,competence:Math.min(92,old.needs.competence+12)},why:'You made progress, so competence rises and concern can ease.',principle:'Self-Determination Theory · competence',move:'celebrate_progress'}];return ['Thanks for telling me. We can make this feel a little more manageable. What part would you like to look at first?',{...old,emotion:{name:'hope',strength:47},why:'Offering a choice supports autonomy and a reachable next step.',principle:'Self-Determination Theory · autonomy',move:'offer_choices'}]}
