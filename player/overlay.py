import base64,json,time,queue,tkinter as tk,subprocess,os,sys,threading,urllib.request
from pathlib import Path
STATE=Path('/var/lib/caracal/player-control-v2.json')
ENV=dict(os.environ,DISPLAY=':0',XAUTHORITY='/home/caracal/.Xauthority')
def total_ram_mb():
 try:
  for line in open('/proc/meminfo'):
   if line.startswith('MemTotal:'):return int(line.split()[1])//1024
 except (OSError,ValueError):pass
 return 0
# fewer frames on small boards (Raspberry Pi with 1-2 GB): the countdown still moves smoothly
FPS=int(os.getenv('CARACAL_OVERLAY_FPS') or (30 if 0<total_ram_mb()<=2048 else 50))
FRAME_MS=max(10,round(1000/FPS))
# notifications drawn as one picture (rounded, translucent, gradients, pictures); without Pillow the plain Tk look
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
try:import notify_render
except Exception as error:
 notify_render=None;print('notification overlay: Pillow not available, notifications use the plain look:',error,flush=True)
root=tk.Tk(className='CaracalOverlay')
root.withdraw();root.overrideredirect(True);root.attributes('-topmost',True);root.attributes('-alpha',0.92)
root.configure(bg='#080d14');root.title('CARACAL Progress')
canvas=tk.Canvas(root,highlightthickness=0,borderwidth=0,bg='#111827')
canvas.pack(fill='both',expand=True)
# the countdown bar is two rectangles that only move (no redrawing of the whole canvas every frame)
bar_track=canvas.create_rectangle(0,0,0,0,fill='#111827',outline='')
bar_fill=canvas.create_rectangle(0,0,0,0,fill='#e85d3f',outline='')
bar_geometry='';bar_color='#e85d3f';bar_fill_width=-1
last_raise=0
last_remaining=None
last_duration=None
last_state_update=0.0
smoothed_progress=0.0
last_frame=time.monotonic()

last_lift=0.0
def raise_window():
 global last_raise,last_lift
 if root.state()!='normal':root.deiconify()
 if time.monotonic()-last_lift>.25:root.lift();root.attributes('-topmost',True);last_lift=time.monotonic()
 if time.time()-last_raise>1:
  try:
   subprocess.run(['wmctrl','-i','-r',str(root.winfo_id()),'-b','add,above,sticky,skip_taskbar'],env=ENV,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  except Exception:pass
  last_raise=time.time()

# On-screen notifications. The app owns the queue; GET /api/notify/overlay says what to show right now,
# so this only animates one notification at a time.
CARACAL_BASE=os.getenv('CARACAL_BASE','http://127.0.0.1:8080').rstrip('/')
NOTIFY_URL=CARACAL_BASE+'/api/notify/overlay'
# the app's local endpoints want the key from its data directory (only processes of this device can read it)
LOCAL_KEY_FILE=os.getenv('CARACAL_LOCAL_KEY_FILE',os.path.join(os.getenv('CARACAL_DATA','/var/lib/caracal'),'local.key'))
def local_get(url,timeout):
 try:key=Path(LOCAL_KEY_FILE).read_text().strip()
 except OSError:key=''
 return urllib.request.urlopen(urllib.request.Request(url,headers={'X-Caracal-Local':key}),timeout=timeout)
LEVELS={'info':('ℹ','#3b82f6'),'success':('✓','#22c55e'),'warning':('⚠','#f59e0b'),'critical':('✖','#ef4444')}
TOAST_BG='#111926';TOAST_FG='#f8fafc';TOAST_MUTED='#94a3b8';ANIM=0.25
# The look set in the admin UI (Notifications → Look); the app sends it with every poll. These defaults are used
# with an older app that sends none, and the same as the app's own defaults.
STYLE={'bg':TOAST_BG,'title':TOAST_FG,'text':'#cbd5e1','muted':TOAST_MUTED,'fill':'stripe','stripe':100,'font':'DejaVu Sans','bold':True,
 'opacity':96,'width':0,'align':'left','icon':True,'source':True,'waiting':True,'progress':True,'animation':'slide','speed':250,
 'levels':{k:{'icon':v[0],'color':v[1]} for k,v in LEVELS.items()}}
toast_style=STYLE
PICTURE_KEYS=('image','image_pos','image_size')
def style_of(data,cur=None):
 # the look, and the picture choice of the notification itself (where, how big or none) when it has one
 st=data.get('style') if isinstance(data.get('style'),dict) else {}
 look=(cur or {}).get('look') if isinstance((cur or {}).get('look'),dict) else {}
 out={**STYLE,**{k:v for k,v in st.items() if k!='levels'},**{k:v for k,v in look.items() if k in PICTURE_KEYS}}
 out['levels']={k:{**STYLE['levels'][k],**((st.get('levels') or {}).get(k) or {})} for k in STYLE['levels']}
 return out
def on_color(hex_color):
 # text on a coloured background: white or near black, whichever reads better
 try:n=int(hex_color[1:7],16)
 except ValueError:return '#ffffff'
 return '#111111' if ((n>>16)*299+((n>>8)&255)*587+(n&255)*114)/1000>160 else '#ffffff'
def mix(a,b,t):
 try:x=int(a[1:7],16);y=int(b[1:7],16)
 except ValueError:return a
 return '#%02x%02x%02x'%tuple(int(((x>>s)&255)*(1-t)+((y>>s)&255)*t) for s in (16,8,0))
notify_data={}

# Notification sounds: a short chime per level, generated here (no sound files), played with ALSA aplay
# (or paplay / pw-play). The app decides whether a notification has a sound; volume and device come with it.
import array,math,shutil,struct,sys,tempfile,wave
SOUND_DIR=Path(tempfile.gettempdir())/'caracal-sounds'
# (frequency Hz, start s, length s) notes per level
CHIMES={'info':[(880,0,.18),(1175,.14,.32)],'success':[(660,0,.14),(880,.11,.14),(1320,.22,.36)],
 'warning':[(740,0,.16),(740,.26,.22)],'critical':[(988,0,.12),(988,.17,.12),(988,.34,.12),(988,.62,.12),(988,.79,.12),(988,.96,.16)]}
def sound_file(level,volume):
 path=SOUND_DIR/f'{level}-{volume}-s48.wav'
 if path.exists():return path
 # stereo 48 kHz: the Raspberry Pi HDMI output (vc4-hdmi) does not take mono 44.1 kHz on every ALSA device
 SOUND_DIR.mkdir(parents=True,exist_ok=True);rate=48000;notes=CHIMES.get(level,CHIMES['info'])
 length=int(rate*(max(start+dur for _,start,dur in notes)+.05));samples=[0.0]*length
 for freq,start,dur in notes:
  first=int(start*rate);count=int(dur*rate)
  for i in range(count):
   if first+i>=length:break
   t=i/rate;env=min(1.0,t/.008)*math.exp(-t*(9 if level in ('info','success') else 4))
   samples[first+i]+=env*(math.sin(2*math.pi*freq*t)+.25*math.sin(4*math.pi*freq*t))
 peak=max(1e-6,max(abs(x) for x in samples));gain=.85*(volume/100)**2*32767/peak   # squared: closer to perceived loudness
 tmp=path.with_suffix('.tmp')
 with wave.open(str(tmp),'wb') as out:
  out.setnchannels(2);out.setsampwidth(2);out.setframerate(rate)
  out.writeframes(b''.join(struct.pack('<hh',int(x*gain),int(x*gain)) for x in samples))
 tmp.replace(path);return path
sound_device_found=None   # ALSA device that worked when none is set in the settings
def alsa_candidates():
 # without a configured device: the default first, then the HDMI and other hardware outputs aplay -L lists
 out=['']
 try:
  listed=subprocess.run(['aplay','-L'],env=ENV,capture_output=True,text=True,timeout=10).stdout.splitlines()
  names=[x.strip() for x in listed if x and not x[0].isspace()]
  out+=[x for x in names if x.startswith('hdmi:')]+[x for x in names if x.startswith(('plughw:','sysdefault:'))]
 except Exception:pass
 return list(dict.fromkeys(out))
def play_limit(path):
 # how long a player may run: the length of the file and a few seconds to open and close the output
 try:
  with wave.open(str(path)) as w:return w.getnframes()/w.getframerate()+4
 except Exception:return 20
def aplay(path,device,tries=1):
 # True = played; tries: an output that is still busy (with the sound before) gets another chance after a moment
 name='-D '+device if device else '(default device)'
 for left in range(tries-1,-1,-1):
  try:r=subprocess.run(['aplay','-q']+(['-D',device] if device else [])+[str(path)],env=ENV,capture_output=True,text=True,timeout=play_limit(path))
  except subprocess.TimeoutExpired:
   # it had time for the whole file and only did not end: heard, so not again on another output
   print('notification sound: aplay',name,'did not end, stopped',flush=True);return True
  if not r.returncode:return True
  print(f"notification sound: aplay {name} failed: {(r.stderr or '').strip()[:300]}",flush=True)
  if not left or 'busy' not in (r.stderr or '').lower():return False
  time.sleep(.5)
def custom_sound_file(level,key,volume):
 # an uploaded MP3: downloaded once, converted to stereo 48 kHz WAV (at most 15 s) and scaled to the volume;
 # None when it cannot be converted, then the generated chime plays instead
 path=SOUND_DIR/f'custom-{level}-{key}-{volume}.wav'
 if path.exists():return path
 SOUND_DIR.mkdir(parents=True,exist_ok=True)
 mp3=SOUND_DIR/f'custom-{level}-{key}.mp3';raw=SOUND_DIR/f'custom-{level}-{key}.raw.wav'
 try:
  if not mp3.exists():
   with local_get(f'{CARACAL_BASE}/api/notify/sounds/{level}/overlay',20) as response:data=response.read(6*1024**2)
   tmp=mp3.with_suffix('.part');tmp.write_bytes(data);tmp.replace(mp3)
  if not raw.exists():
   for cmd in (['mpg123','-q','-r','48000','--stereo','-n','600','-w',str(raw),str(mp3)],
               ['ffmpeg','-v','error','-y','-i',str(mp3),'-t','15','-ac','2','-ar','48000','-sample_fmt','s16',str(raw)]):
    if shutil.which(cmd[0]):
     r=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
     if r.returncode==0 and raw.exists():break
     print('notification sound:',cmd[0],'could not convert the MP3:',(r.stderr or '').strip()[:300],flush=True)
     raw.unlink(missing_ok=True)
   if not shutil.which('mpg123') and not shutil.which('ffmpeg'):
    print('notification sound: install mpg123 to play uploaded MP3 sounds',flush=True)
  if not raw.exists():return None
  with wave.open(str(raw)) as w:params=w.getparams();frames=w.readframes(min(w.getnframes(),w.getframerate()*15))
  if params.sampwidth!=2:return None
  samples=array.array('h',frames)
  if sys.byteorder=='big':samples.byteswap()
  gain=(volume/100)**2   # the same curve as the generated chimes
  samples=array.array('h',(max(-32768,min(32767,int(x*gain))) for x in samples))
  if sys.byteorder=='big':samples.byteswap()
  tmp=path.with_suffix('.tmp')
  with wave.open(str(tmp),'wb') as out:
   out.setnchannels(params.nchannels);out.setsampwidth(2);out.setframerate(params.framerate);out.writeframes(samples.tobytes())
  tmp.replace(path)
  # older conversions of this level (other volume or a replaced file) are not needed any more
  for old in SOUND_DIR.glob(f'custom-{level}-*'):
   if old not in (path,mp3,raw):old.unlink(missing_ok=True)
  return path
 except Exception as error:
  print('notification sound: uploaded sound not usable, playing the default chime:',error,flush=True)
  return None
def play_file(path,device):
 # through the configured ALSA device, or the first one that works
 global sound_device_found
 if os.name=='nt':
  import winsound;winsound.PlaySound(str(path),winsound.SND_FILENAME);return
 if shutil.which('aplay'):
  if device:
   aplay(path,device,5);return
  if sound_device_found is not None and aplay(path,sound_device_found,5):return
  for candidate in alsa_candidates():
   if candidate!=sound_device_found and aplay(path,candidate):
    if candidate:print('notification sound: playing through',candidate,'(set it in the notification settings to skip the search)',flush=True)
    sound_device_found=candidate;return
  print('notification sound: no ALSA output worked; check that /dev/snd is available (aplay -l) and the TV is not muted',flush=True)
  return
 for player in (['paplay'],['pw-play']):
  if shutil.which(player[0]):
   r=subprocess.run(player+[str(path)],env=ENV,capture_output=True,text=True,timeout=play_limit(path))
   if r.returncode:print('notification sound:',player[0],'failed:',(r.stderr or '').strip()[:300],flush=True)
   return
 print('notification sound: no aplay, paplay or pw-play found',flush=True)
def speech_file(notification_id,volume,part=0):
 # a part of the notification read aloud: the app makes a WAV, here it gets the volume and the format every HDMI output
 # takes (stereo 48 kHz, like the chimes); None = there are no more parts
 try:
  with local_get(f'{CARACAL_BASE}/api/notify/speech/{notification_id}/overlay?part={part}',75) as response:raw=response.read(20*1024**2)
 except urllib.error.HTTPError as error:
  if part and error.code==404:return None
  raise
 import io
 with wave.open(io.BytesIO(raw)) as w:rate,channels,width=w.getframerate(),w.getnchannels(),w.getsampwidth();frames=w.readframes(w.getnframes())
 if width!=2:raise ValueError('unexpected sample format')
 samples=array.array('h',frames)
 if sys.byteorder=='big':samples.byteswap()
 mono=samples[::channels];n=len(mono)
 if not n:raise ValueError('empty speech')
 peak=max(1,max(mono),-min(mono));gain=.9*(volume/100)**2*32767/peak;total=int(n*48000/rate);out=array.array('h',bytes(total*4))
 for i in range(total):
  x=i*rate/48000;a=int(x);b=mono[a+1] if a+1<n else mono[a];v=int((mono[a]+(b-mono[a])*(x-a))*gain)
  out[2*i]=out[2*i+1]=max(-32768,min(32767,v))
 if sys.byteorder=='big':out.byteswap()
 SOUND_DIR.mkdir(parents=True,exist_ok=True);path=SOUND_DIR/f'speech-{part%2}.wav';tmp=path.with_suffix('.tmp')
 with wave.open(str(tmp),'wb') as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(48000);f.writeframes(out.tobytes())
 tmp.replace(path);return path
sound_lock=threading.Lock()   # one after another: the sentence of the previous notification is not cut
def play_sound(level,volume,device,custom=None,chime=True,speak=None):
 # the chime of the level and then, when it should be read aloud, the notification itself (speak = its id)
 def run():
  try:
   volume_pct=max(0,min(100,int(volume)))
   print('notification sound:',level,f'{volume_pct} %',device or 'automatic output',('uploaded sound' if custom else 'chime') if chime else '','speech' if speak else '',flush=True)
   if volume_pct==0:return
   parts=queue.Queue(1)   # the next part is made while one plays; two files take turns
   played=threading.Semaphore(1)
   def prepare():
    try:
     for part in range(100):
      played.acquire();ready=speech_file(speak,volume_pct,part)
      if not ready:break
      parts.put(ready)
    except Exception as error:print('notification speech:',error,flush=True)
    parts.put(None)
   voice=threading.Thread(target=prepare,daemon=True) if speak else None
   with sound_lock:
    if voice:voice.start()   # made while the chime plays
    if chime:
     # whatever happens to the sound, the notification is still read
     try:play_file((custom_sound_file(level,custom,volume_pct) if custom else None) or sound_file(level,volume_pct),device)
     except Exception as error:print('notification sound error',error,flush=True)
    while voice:
     ready=parts.get(timeout=160)
     if not ready:break
     played.release();play_file(ready,device)
  except Exception as error:print('notification sound error',error,flush=True)
 threading.Thread(target=run,daemon=True).start()

def local_post(url,body,content_type,timeout):
 try:key=Path(LOCAL_KEY_FILE).read_text().strip()
 except OSError:key=''
 request=urllib.request.Request(url,data=body,method='POST',headers={'X-Caracal-Local':key,'Content-Type':content_type})
 return urllib.request.urlopen(request,timeout=timeout)

# A picture of the screen when the admin UI or Fleet asks for one (the app passes the request id with the poll):
# what the TV really shows, page, countdown bar and notifications included.
screenshot_done=None
def take_screenshot(request_id):
 global screenshot_done
 screenshot_done=request_id
 try:
  data=notify_render.screenshot() if notify_render else None
  url=f'{CARACAL_BASE}/api/screenshot/upload?id={urllib.request.quote(str(request_id))}'
  if data:
   with local_post(url,data,'image/jpeg',20):pass
  else:
   error='Pillow is missing (install python3-pil)' if not notify_render else 'the screen could not be read (X display)'
   with local_post(url+'&error='+urllib.request.quote(error),b'','application/octet-stream',10):pass
 except Exception as error:print('screenshot error',error,flush=True)

# The picture uploaded in the notification look; downloaded once per version.
notify_picture=None;notify_picture_key=None
def fetch_picture(key):
 global notify_picture,notify_picture_key
 notify_picture_key=key
 if not key or not notify_render:notify_picture=None;return
 try:
  import io
  with local_get(f'{CARACAL_BASE}/api/notify/image/overlay',10) as response:raw=response.read(6*1024**2)
  img=notify_render.Image.open(io.BytesIO(raw));img.load()
  img.thumbnail((900,900))
  notify_picture=img.convert('RGBA')
 except Exception as error:
  notify_picture=None;print('notification picture not usable:',error,flush=True)

# Black screen watch: once a minute a small picture of the screen; a screen that is completely black is reported to
# the app (which restarts the player when a website stays black, and tells CARACAL Fleet).
BLACK_EVERY=60;black_checked=0.0
def check_black():
 global black_checked
 black_checked=time.monotonic()
 if not notify_render:return
 try:
  from PIL import ImageGrab
  lo,hi=ImageGrab.grab().convert('L').resize((96,54)).getextrema()
 except Exception:return
 try:
  with local_post(f'{CARACAL_BASE}/api/display/health',json.dumps({'black':hi<=24}).encode(),'application/json',5):pass
 except Exception as error:print('display health',error,flush=True)

def poll_notifications():
 global notify_data
 while True:
  if time.monotonic()-black_checked>=BLACK_EVERY:check_black()
  try:
   with local_get(NOTIFY_URL,3) as response:data=json.loads(response.read().decode('utf-8'))
   data['received']=time.monotonic()
  except Exception:data={}
  if data.get('image','')!=notify_picture_key and data:fetch_picture(data.get('image') or '')
  notify_data=data
  if data.get('screenshot') and data.get('screenshot')!=screenshot_done:take_screenshot(data['screenshot'])
  time.sleep(1)
toast=tk.Toplevel(root,bg=TOAST_BG);toast.withdraw();toast.overrideredirect(True);toast.attributes('-topmost',True);toast.title('CARACAL Notification')
stripe=tk.Frame(toast,width=10,bg=LEVELS['info'][1]);stripe.pack(side='left',fill='y')
body=tk.Frame(toast,bg=TOAST_BG);body.pack(side='left',fill='both',expand=True)
head=tk.Frame(body,bg=TOAST_BG);head.pack(fill='x')
toast_source=tk.Label(head,bg=TOAST_BG,anchor='w');toast_source.pack(side='left')
toast_waiting=tk.Label(head,bg=TOAST_BG,fg=TOAST_MUTED,anchor='e');toast_waiting.pack(side='right')
toast_title=tk.Label(body,bg=TOAST_BG,fg=TOAST_FG,anchor='w',justify='left');toast_title.pack(fill='x')
toast_message=tk.Label(body,bg=TOAST_BG,fg='#cbd5e1',anchor='w',justify='left')
toast_bar=tk.Canvas(body,height=4,bg='#1f2937',highlightthickness=0,borderwidth=0);toast_bar.pack(side='bottom',fill='x')
toast_bar_fill=toast_bar.create_rectangle(0,0,0,4,fill=LEVELS['info'][1],outline='')
toast_shown=None;toast_phase='hidden';toast_phase_start=0.0;toast_content=None;toast_geometry='';toast_raise=0.0;toast_width=400

def toast_build(cur,data):
 # (re)fill the notification window; sizes follow the screen height and the scale set in the admin UI,
 # colours, shape, font, width and what is shown follow the look (style)
 global toast_content,toast_width,toast_style
 st=toast_style=style_of(data,cur)
 sw=root.winfo_screenwidth();sh=root.winfo_screenheight();scale=max(.5,min(3,float(data.get('scale') or 100)/100))
 k=lambda key:max(.3,min(3,float(st.get(key) or 100)/100))
 title_px=max(14,int(sh/38*scale*k('title_size')));text_px=max(11,int(sh/54*scale*k('text_size')));small_px=max(10,int(sh/72*scale));pad=max(10,int(sh/70*scale*k('padding')))
 width=int(st.get('width') or 0)
 toast_width=int(sw*width/100) if width else int(min(sw*.9,max(320,sw*(.42 if data.get('position') in ('top','bottom','center') else .32)*scale)))
 lv=st['levels'].get(cur.get('level')) or st['levels']['info'];color=lv['color'];waiting=int(data.get('waiting') or 0)
 solid=st['fill']=='solid';border=st['fill']=='border'
 bg=color if solid else st['bg'];fg=on_color(color) if solid else st['title'];fg2=on_color(color) if solid else st['text'];fgm=on_color(color) if solid else st['muted']
 font=st['font'] if st['font'] in ('DejaVu Sans','DejaVu Serif','DejaVu Sans Mono') else 'DejaVu Sans';anchor,justify=('center','center') if st['align']=='center' else ('w','left')
 for widget in (body,head,toast_source,toast_waiting,toast_title,toast_message):widget.config(bg=bg)
 # border: the window shows the level colour around the body
 bw=max(2,int(pad*.3*max(st['stripe'],30)/100)) if border else 0
 toast.config(bg=color if border else bg);body.pack_configure(padx=bw,pady=bw)
 stripe_w=int(max(6,pad*.6)*st['stripe']/100) if st['fill']=='stripe' else 0
 if stripe_w:stripe.config(bg=color,width=stripe_w);stripe.pack(side='left',fill='y',before=body)
 else:stripe.pack_forget()
 if st['icon'] or st['source'] or st['waiting']:
  head.pack(fill='x',before=toast_title,padx=pad,pady=(pad,int(pad*.3)))
  label=(f"{lv['icon']}  " if st['icon'] and lv['icon'] else '')+((cur.get('source') or 'CARACAL') if st['source'] else '')
  toast_source.config(text=label.strip(),fg=fg if solid else color,font=(font,-small_px,'bold'))
  toast_source.pack_configure(side='left',expand=st['align']=='center')
  toast_waiting.config(text=f'+{waiting}' if waiting and st['waiting'] else '',fg=fgm,font=(font,-small_px,'bold'))
 else:head.pack_forget()
 has_head=st['icon'] or st['source'] or st['waiting']
 toast_title.config(text=cur.get('title') or cur.get('message') or '',fg=fg,font=(font,-title_px,'bold' if st['bold'] else 'normal'),wraplength=toast_width-pad*3,anchor=anchor,justify=justify)
 toast_title.pack_configure(padx=pad,pady=(0 if has_head else pad,pad if not cur.get('title') or not cur.get('message') else int(pad*.4)))
 if cur.get('title') and cur.get('message'):
  toast_message.config(text=cur['message'],fg=fg2,font=(font,-text_px),wraplength=toast_width-pad*3,anchor=anchor,justify=justify);toast_message.pack(fill='x',padx=pad,pady=(0,pad),after=toast_title)
 else:toast_message.pack_forget()
 if st['progress']:
  toast_bar.config(height=max(3,int(pad*.35)),bg='#000000' if solid else mix(st['bg'],st['muted'],.25));toast_bar.itemconfig(toast_bar_fill,fill=fg if solid else color);toast_bar.pack(side='bottom',fill='x')
 else:toast_bar.pack_forget()
 toast_content=content_key(cur,data)

def toast_place(position,progress,bar_height):
 # progress 0..1 of the slide/fade animation; bottom positions stay above the countdown bar
 global toast_geometry
 sw=root.winfo_screenwidth();sh=root.winfo_screenheight();w=toast_width;h=toast.winfo_reqheight()
 banner=int(toast_style.get('width') or 0)>=100;m=0 if banner else int(min(sw,sh)*.035*float(toast_style.get('margin') or 100)/100)
 x=sw-w-m if position.endswith('right') else m if position.endswith('left') else (sw-w)//2
 y=m if position.startswith('top') else sh-h-m-bar_height if position.startswith('bottom') else (sh-h)//2
 offset=0 if toast_style.get('animation')!='slide' else int((1-progress)*max(30,w*.15))
 if position.endswith('right'):x+=offset
 elif position.endswith('left'):x-=offset
 elif position.startswith('top'):y-=offset
 elif position.startswith('bottom'):y+=offset
 geometry=f'{w}x{h}+{x}+{y}'
 if geometry!=toast_geometry:
  # apply now: a mapped override-redirect window is otherwise only moved when Tk next runs idle tasks,
  # which nothing else does while the countdown bar is off, so the toast stayed at the animation start
  toast.geometry(geometry);toast.update_idletasks();toast_geometry=geometry
 try:toast.attributes('-alpha',max(.5,min(1.0,float(toast_style.get('opacity') or 96)/100))*max(0.0,min(1.0,progress)))
 except Exception:pass

# The picture look: the notification is drawn by notify_render into a picture of the screen area it covers
# (taken just before it appears), so it can be rounded, translucent, blurred or have a shadow without a compositor.
# Animations are pictures blended between the screen and the notification, made when first needed.
itoast=tk.Toplevel(root,bg='#000000');itoast.withdraw();itoast.overrideredirect(True);itoast.attributes('-topmost',True);itoast.title('CARACAL Notification')
icanvas=tk.Canvas(itoast,highlightthickness=0,borderwidth=0,bg='#000000');icanvas.pack(fill='both',expand=True)
icanvas_image=icanvas.create_image(0,0,anchor='nw');icanvas_bar=icanvas.create_rectangle(0,0,0,0,outline='',width=0)
img_toast=None   # {'box','background','picture','frames','bar','bar_color','anim','last'} of the shown notification
toast_mode='tk';toast_hidden_at=0.0;picture_failed=False

def photo(img):
 return tk.PhotoImage(data=base64.b64encode(notify_render.png(img)).decode('ascii'))

def img_build(cur,data,background=None):
 # returns False when the screen cannot be read: the plain Tk look is used instead
 global img_toast,toast_style,toast_content,picture_failed
 st=toast_style=style_of(data,cur)
 sw=root.winfo_screenwidth();sh=root.winfo_screenheight()
 bar_height=int(data.get('bar_height_px') or 0)
 picture=notify_picture if st.get('image') else None
 g=notify_render.layout(cur,{**data,'bar_height':bar_height},st,sw,sh,picture)
 box=notify_render.window_box(g,sw,sh)
 if background is None or background.size!=(box[2]-box[0],box[3]-box[1]):
  background=notify_render.grab(box)
  if background is None:
   if not picture_failed:print('notification overlay: the screen cannot be read, notifications use the plain look',flush=True)
   picture_failed=True;return False
 rendered,bar,color,track=notify_render.render(cur,data,st,g,box,background,picture)
 w,h=box[2]-box[0],box[3]-box[1]
 itoast.geometry(f'{w}x{h}+{box[0]}+{box[1]}');icanvas.config(width=w,height=h)
 final=photo(rendered)
 icanvas.itemconfig(icanvas_image,image=final)
 if bar:icanvas.itemconfig(icanvas_bar,fill=color)
 edge='right' if (data.get('position') or 'top-right').endswith('right') else 'left' if (data.get('position') or '').endswith('left') else 'top' if (data.get('position') or 'top').startswith('top') else 'bottom' if (data.get('position') or '').startswith('bottom') else ''
 img_toast={'box':box,'background':background,'rendered':rendered,'final':final,'frames':{},'bar':bar,'edge':edge,'shown':None,
  'shift':max(30,int(g['w']*.15)) if edge in ('left','right') else max(20,int(g['h']*.3))}
 toast_content=content_key(cur,data)
 return True

def img_frame(t):
 # the picture at animation point t (0 hidden .. 1 shown), cached in steps of 1/12
 step=max(0,min(12,round(t*12)))
 if step==12:return img_toast['final']
 if step not in img_toast['frames']:
  bg=img_toast['background'];out=img_toast['rendered'];a=step/12
  if toast_style.get('animation')=='slide':
   d=int((1-a)*img_toast['shift']);dx,dy={'right':(d,0),'left':(-d,0),'top':(0,-d),'bottom':(0,d)}.get(img_toast['edge'],(0,0))
   moved=bg.copy();moved.paste(out,(dx,dy));out=moved
  img_toast['frames'][step]=photo(notify_render.Image.blend(bg,out,a))
 return img_toast['frames'][step]

def img_place(progress,remaining,duration):
 frame=img_frame(progress)
 if img_toast['shown'] is not frame:icanvas.itemconfig(icanvas_image,image=frame);img_toast['shown']=frame
 bar=img_toast['bar']
 if bar and progress>=1 and duration:
  x0,y0,x1,y1=bar;icanvas.coords(icanvas_bar,x0,y0,x0+int((x1-x0)*max(0.0,min(1.0,remaining/duration))),y1)
 else:icanvas.coords(icanvas_bar,0,0,0,0)

def content_key(cur,data):
 return (cur.get('id'),cur.get('title'),cur.get('message'),cur.get('level'),cur.get('source'),int(data.get('waiting') or 0),data.get('scale'),data.get('position'),json.dumps(data.get('style'),sort_keys=True),data.get('image'),json.dumps(cur.get('look'),sort_keys=True))

def notify_tick(now,bar_height):
 global toast_shown,toast_phase,toast_phase_start,toast_raise,toast_mode,toast_hidden_at
 data=notify_data;cur=data.get('current') if data.get('enabled') else None
 remaining=0.0
 if cur:
  remaining=float(cur.get('remaining') or 0)-(now-float(data.get('received') or now))
  if remaining<=0:cur=None   # hide on time; the next poll brings the next notification
 want=cur.get('id') if cur else None
 anim=0.0 if toast_style.get('animation')=='none' else max(.1,min(1.5,float(toast_style.get('speed') or 250)/1000))
 if toast_shown is not None and want!=toast_shown:
  if toast_phase!='out':toast_phase='out';toast_phase_start=now
  if now-toast_phase_start>=anim:toast.withdraw();itoast.withdraw();toast_shown=None;toast_phase='hidden';toast_content_reset();toast_hidden_at=now
 if toast_shown is None and cur:
  # the picture look reads the screen: give the page under a notification that has just gone time to repaint
  if notify_render and not picture_failed and now-toast_hidden_at<.25:return
  toast_mode='tk'
  if notify_render and not picture_failed:
   try:
    if img_build(cur,{**data,'bar_height_px':bar_height}):toast_mode='img'
   except Exception as error:print('notification picture error, using the plain look:',error,flush=True)
  if toast_mode=='img':
   img_place(0,0,0);itoast.deiconify()
  else:
   toast_build(cur,data);toast.update_idletasks();toast_place(data.get('position') or 'top-right',0,bar_height);toast.deiconify()
  toast_shown=want;toast_phase='in';toast_phase_start=now
  # only for a notification that has just appeared, not when the overlay restarts in the middle of one
  if (cur.get('sound') or cur.get('speak')) and remaining>=float(cur.get('duration') or 0)-3:play_sound(cur.get('level') or 'info',data.get('volume',70),data.get('sound_device') or '',(data.get('sounds') or {}).get(cur.get('level') or 'info'),bool(cur.get('sound')),cur.get('id') if cur.get('speak') else None)
 elif cur and toast_shown==want and toast_content!=content_key(cur,data):
  # the sender updated it (same key) or the queue length changed; the picture look keeps the screen it read
  if toast_mode=='img':
   try:img_build(cur,{**data,'bar_height_px':bar_height},img_toast['background'])
   except Exception as error:print('notification picture error',error,flush=True)
  else:toast_build(cur,data);toast.update_idletasks()
 if toast_shown is None:return
 t=1.0 if not anim else min(1.0,(now-toast_phase_start)/anim)
 progress=1-(1-t)**3 if toast_phase=='in' else 1-t*t if toast_phase=='out' else 1.0
 if toast_phase=='in' and t>=1:toast_phase='shown'
 window=itoast if toast_mode=='img' else toast
 if toast_mode=='img':img_place(progress,remaining,max(1.0,float(cur.get('duration') or 1)) if cur else 0)
 else:
  toast_place(data.get('position') or 'top-right',progress,bar_height)
  if cur:
   width=toast_bar.winfo_width();toast_bar.coords(toast_bar_fill,0,0,int(width*max(0.0,min(1.0,remaining/max(1.0,float(cur.get('duration') or 1))))),20)
 if toast_phase!='shown' or time.time()-toast_raise>.25:window.lift();window.attributes('-topmost',True)
 if time.time()-toast_raise>1:
  try:subprocess.run(['wmctrl','-i','-r',str(window.winfo_id()),'-b','add,above,sticky,skip_taskbar'],env=ENV,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  except Exception:pass
  toast_raise=time.time()
def toast_content_reset():
 global toast_content,toast_geometry,img_toast
 toast_content=None;toast_geometry='';img_toast=None
threading.Thread(target=poll_notifications,daemon=True).start()

state_cache={};state_read=0.0
def read_state():
 # the player rewrites this file once a second; reading it a few times a second is enough
 global state_cache,state_read
 now=time.monotonic()
 if now-state_read>=.2:
  state_read=now
  try:state_cache=json.loads(STATE.read_text(encoding='utf-8'))
  except Exception:state_cache={}
 return state_cache

def tick():
 global last_remaining,last_duration,last_state_update,smoothed_progress,last_frame,bar_geometry,bar_color,bar_fill_width
 now=time.monotonic();dt=max(0.001,min(0.1,now-last_frame));last_frame=now
 d=read_state();enabled=bool(d.get('overlay_enabled',True));online=time.time()-float(d.get('updated') or 0)<8
 try:height=max(2,min(160,int(d.get('overlay_size',8))))
 except Exception:height=8
 # during a cast the countdown bar steps aside (the app holds back all but critical notifications)
 casting=bool(notify_data.get('cast'))
 if not enabled or not online or casting:
  if root.state()!='withdrawn':root.withdraw()
  last_remaining=None;last_duration=None;last_state_update=now
 else:
  width=root.winfo_screenwidth();y=root.winfo_screenheight()-height
  geometry=f'{width}x{height}+0+{y}'
  if geometry!=bar_geometry:
   root.geometry(geometry);root.update_idletasks();canvas.config(width=width,height=height);canvas.coords(bar_track,0,0,width,height);bar_geometry=geometry;bar_fill_width=-1
  frozen=bool(d.get('frozen'));collection=bool(d.get('collection_frozen'))
  color='#7c3aed' if collection else '#e85d3f'
  if color!=bar_color:canvas.itemconfig(bar_fill,fill=color);bar_color=color
  if frozen or collection:
   smoothed_progress=1.0;fill=width
  else:
   try:duration=max(1.0,float(d.get('duration') or 1));remaining=max(0.0,float(d.get('remaining') or 0))
   except Exception:duration=1.0;remaining=0.0
   # Heartbeat changes only once per second. Remember its arrival time and interpolate continuously between heartbeats.
   if remaining!=last_remaining or duration!=last_duration:
    if last_remaining is None or duration!=last_duration or remaining>last_remaining+1.5:
     smoothed_progress=max(0.0,min(1.0,1.0-remaining/duration))
    last_remaining=remaining;last_duration=duration;last_state_update=now
   elapsed=max(0.0,now-last_state_update)
   target=max(0.0,min(1.0,1.0-(max(0.0,remaining-elapsed)/duration)))
   # Short exponential easing hides timing jitter without visibly lagging behind the real countdown.
   smoothing=min(1.0,dt*14.0)
   smoothed_progress += (target-smoothed_progress)*smoothing
   if smoothed_progress>0.999 or remaining<=0:smoothed_progress=1.0
   fill=max(2,int(width*smoothed_progress))
  if fill!=bar_fill_width:canvas.coords(bar_fill,0,0,fill,height);bar_fill_width=fill
  raise_window()
 try:notify_tick(now,height if enabled and online and not casting else 0)
 except Exception as error:print('notification overlay error',error,flush=True)
 root.after(FRAME_MS,tick)
root.after(FRAME_MS,tick);root.mainloop()
