import ctypes,os,re,subprocess,threading,time,requests
from playwright.sync_api import sync_playwright
BASE=os.getenv('CARACAL_BASE','http://127.0.0.1:8080');PROFILE=os.getenv('CARACAL_PROFILE','/var/lib/caracal/chromium')
# the app's local endpoints want the key from its data directory (only processes of this device can read it)
LOCAL_KEY_FILE=os.getenv('CARACAL_LOCAL_KEY_FILE',os.path.join(os.getenv('CARACAL_DATA','/var/lib/caracal'),'local.key'))
_local_key=None
def local_headers():
 global _local_key
 if not _local_key:
  try:_local_key=open(LOCAL_KEY_FILE).read().strip()
  except OSError:return {}
 return {'X-Caracal-Local':_local_key}
def player_cookie():
 import hashlib,hmac
 return hmac.new(local_headers().get('X-Caracal-Local','').encode(),b'player browser',hashlib.sha256).hexdigest()
# one kept-alive connection to the app instead of a new one for every request (several a second)
session=requests.Session()
def get(path,default=None):
 global _local_key
 try:
  r=session.get(BASE+path,timeout=8,headers=local_headers())
  if r.status_code==403:_local_key=None   # the key was created again (fresh data directory)
  r.raise_for_status();return r.json()
 except Exception as e:print('GET',path,e,flush=True);return default
def post(path,data):
 try:session.post(BASE+path,json=data,timeout=5,headers=local_headers())
 except Exception as e:print('POST',path,e,flush=True)
def meminfo():
 out={}
 try:
  for line in open('/proc/meminfo'):
   key,value=line.split(':',1);out[key]=int(value.split()[0])//1024
 except (OSError,ValueError):pass
 return out
# Small boards (Raspberry Pi 4 with 1 GB): Chromium in its low-end mode with fewer renderer processes, and a
# browser restart between two items when memory runs out (long-running dashboards slowly take more).
TOTAL_MB=meminfo().get('MemTotal',0)
LOW_MEMORY=os.getenv('CARACAL_LOW_MEMORY','auto').lower() in ('1','true','yes') or (os.getenv('CARACAL_LOW_MEMORY','auto').lower()=='auto' and 0<TOTAL_MB<=1536)
MAIN_BLANK='data:text/html,<title>caracal-main</title><meta name="color-scheme" content="dark"><body style="margin:0;background:#000">'
def chromium_args(w,h,rect=None):
 # rect: the main area of a layout with zones. An app window: an ordinary one would show the tabs and the address bar
 # there (only the full screen hides them)
 place=['--app='+MAIN_BLANK,f'--window-position={rect[0]},{rect[1]}',f'--window-size={rect[2]},{rect[3]}'] if rect else ['--kiosk','--start-fullscreen','--start-maximized','--window-position=0,0',f'--window-size={w},{h}']
 args=place+['--force-device-scale-factor=1','--disable-blink-features=AutomationControlled','--no-first-run','--no-default-browser-check','--noerrdialogs','--disable-infobars','--disable-session-crashed-bubble','--autoplay-policy=no-user-gesture-required','--password-store=basic','--use-mock-keychain','--disable-dev-shm-usage','--no-sandbox',
  # no bar with a warning about --no-sandbox over the page of a window that is not full screen
  '--test-type',
  # nothing a signage screen needs: background downloads, updates of components, sync, extensions, translation
  '--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--disable-default-apps','--disable-breakpad',f'--disk-cache-size={32 if LOW_MEMORY else 64}000000',
  # a page longer than the screen still scrolls (where it starts, see SCROLL_JS), only its scroll bar is not drawn
  '--hide-scrollbars']
 features=['Translate','TranslateUI','MediaRouter','OptimizationHints','AutofillServerCommunication','CalculateNativeWinOcclusion']
 if LOW_MEMORY:
  args+=['--enable-low-end-device-mode','--renderer-process-limit=2','--process-per-site']
  features+=['site-per-process','IsolateOrigins','BackForwardCache']
 args.append('--disable-features='+','.join(features))
 return args+[x for x in os.getenv('CARACAL_CHROMIUM_FLAGS','').split() if x.startswith('--')]
def memory_low():
 m=meminfo();total=m.get('MemTotal',0);available=m.get('MemAvailable',total)
 return bool(total) and available<max(80,total*.08)
def display_size():
 try:
  out=subprocess.check_output(['xrandr','--current'],text=True);m=re.search(r' connected(?: primary)? (\d+)x(\d+)\+',out)
  if m:return int(m.group(1)),int(m.group(2))
 except Exception:pass
 return 1920,1080
# Fullscreen is requested from Chromium itself over DevTools (the session is opened in run()). Playwright must not
# emulate a viewport: it then resizes the window to the viewport and current Chromium versions leave fullscreen
# for that, which showed the page in an ordinary window on Docker nodes (Debian Chromium).
CDP=None
MAIN=None   # (x, y, w, h) of the main area when the screen has zones
def fullscreen(check_only=False):
 # check_only (the periodic check): the window manager is only called when Chromium is not fullscreen
 if cells['shown']:return   # a multi view: the cells are above the main window, which stays as it is
 if MAIN:return place_main(check_only)
 if CDP is not None:
  try:
   if window_state(CDP,'fullscreen'):print('Chromium window switched to fullscreen',flush=True)
   elif check_only:return
  except Exception as e:print('fullscreen',e,flush=True)
 # the window manager is told as well (EWMH); wmctrl changes at most two properties per call
 env=dict(os.environ,DISPLAY=':0',XAUTHORITY='/home/caracal/.Xauthority')
 try:
  skip=set(cell_windows()+zone_windows())
  for wid in subprocess.check_output(['xdotool','search','--onlyvisible','--class','chromium'],text=True,env=env,stderr=subprocess.DEVNULL).split():
   if wid in skip:continue   # the cells of a multi view keep their places
   subprocess.run(['wmctrl','-i','-r',wid,'-b','remove,above,hidden'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);subprocess.run(['wmctrl','-i','-r',wid,'-b','add,fullscreen'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 except Exception:pass



# Zones (a side panel, a bar at the bottom) next to the playlist: each zone is an app window of the player's browser
# showing a widget of the node; the player's own window takes the rest of the screen.
XENV=lambda:dict(os.environ,DISPLAY=os.getenv('DISPLAY',':0'))
zones={'open':{},'specs':[]}   # open: name -> (page, cdp, rect)
def layout_rects(lay,w,h):
 side,tick=lay.get('side'),lay.get('ticker')
 th=int(h*tick['height']/100) if tick else 0
 sw=int(w*side['width']/100) if side else 0
 left=bool(side) and side.get('position')=='left'
 out=[]
 if side:out.append(('side',(0 if left else w-sw,0,sw,h-th),side['widget']))
 if tick:out.append(('ticker',(0,h-th,w,th),tick['widget']))
 return (sw if left else 0,0,w-sw,h-th),out
# a window that closes in the middle of a request must not end the player, which is what Xlib does by default
_x_errors=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p)(lambda d,e:0)
def no_frame(wid):
 # Motif hints without decorations. Written through Xlib: Openbox reads only a property of the type _MOTIF_WM_HINTS,
 # which xprop cannot set
 x=ctypes.CDLL('libX11.so.6');x.XSetErrorHandler(_x_errors);x.XOpenDisplay.restype=ctypes.c_void_p;x.XInternAtom.restype=ctypes.c_ulong
 d=ctypes.c_void_p(x.XOpenDisplay(XENV()['DISPLAY'].encode()))
 if not d:return
 atom=ctypes.c_ulong(x.XInternAtom(d,b'_MOTIF_WM_HINTS',0))
 x.XChangeProperty(d,ctypes.c_ulong(int(wid)),atom,atom,32,0,(ctypes.c_ulong*5)(2,0,0,0,0),5);x.XCloseDisplay(d)
def undecorate(wid,rect):
 # no frame, at its place and above the player
 env=XENV()
 try:no_frame(wid)
 except Exception as e:print('frame',e,flush=True)
 for cmd in (['wmctrl','-i','-r',wid,'-b','remove,fullscreen,maximized_vert,maximized_horz'],
             ['wmctrl','-i','-r',wid,'-e','0,%d,%d,%d,%d'%rect]):
  subprocess.run(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def windows(cls):
 try:return subprocess.check_output(['xdotool','search','--onlyvisible','--class',cls],text=True,env=XENV(),stderr=subprocess.DEVNULL).split()
 except Exception:return []
def place_main(check_only=False):
 if CDP is not None:
  try:
   if not window_state(CDP,'normal',MAIN) and check_only:return
  except Exception as e:print('layout',e,flush=True)
 for wid in main_windows():undecorate(wid,MAIN)
def plan_zones(lay,w,h):
 # before the browser starts: where the main window goes and which zones are around it
 global MAIN
 zones.update(open={},specs=[]);MAIN=None
 if lay:MAIN,zones['specs']=layout_rects(lay,w,h)
def zone_windows(name='[a-z]+'):
 return named_windows('caracal-zone-%s_'%name)
def open_zone(ctx,name,rect,widget):
 page,cdp=open_app_window(ctx,'caracal-zone-'+name)
 zones['open'][name]=(page,cdp,rect)
 for _ in range(30):
  if zone_windows(name):break
  time.sleep(.1)
 place_zone(name)
 url=BASE+'/widgets?'+widget
 try:go(page,url,'off',cdp,dark_bg=widget_dark(url))
 except Exception as e:print('zone',name,'did not load:',str(e)[:200],flush=True)
def place_zone(name,force=True):
 _p,cdp,rect=zones['open'][name];moved=False
 try:moved=window_state(cdp,'normal',rect)
 except Exception as e:print('zone',name,e,flush=True)
 for wid in zone_windows(name):
  if moved or force:undecorate(wid,rect)
  wm(wid,'-b','add,above')
def open_zones(ctx):
 for name,rect,widget in zones['specs']:
  try:open_zone(ctx,name,rect,widget)
  except Exception as e:print('zone',name,e,flush=True)
def in_place(wid,rect):
 try:out=subprocess.check_output(['xdotool','getwindowgeometry','--shell',wid],text=True,env=XENV(),stderr=subprocess.DEVNULL)
 except Exception:return False
 g=dict(x.split('=',1) for x in out.split() if '=' in x)
 return all(abs(int(g.get(k,-99))-v)<=4 for k,v in zip(('X','Y','WIDTH','HEIGHT'),rect))
def settle_zones(wait=8.0):
 # the window manager opens every window of the browser full screen; the shutter opens only when each zone has drawn its
 # widget and stands at its place (otherwise the bar with the running text covered the screen for a moment)
 end=time.time()+wait
 for page,_c,_r in list(zones['open'].values()):painted(page,2.0)
 while time.time()<end:
  late=[n for n,(_p,_c,rect) in zones['open'].items() if not any(in_place(w,rect) for w in zone_windows(n))]
  if not late:break
  for n in late:place_zone(n)
  time.sleep(.3)
def stop_zones():
 for page,_c,_r in zones['open'].values():
  try:page.close()
  except Exception:pass
 zones['open'].clear()
def watch_zones(ctx):
 for name,rect,widget in zones['specs']:
  try:
   if name not in zones['open'] or zones['open'][name][0].is_closed():open_zone(ctx,name,rect,widget)   # a zone that closed comes back
   else:place_zone(name,force=False)
  except Exception as e:print('zone',name,e,flush=True)

# A page that does not load (no network, the site is down): a quiet card instead of a broken page, the playlist goes on.
LANG='en'   # of the device's own texts on the screen, from the app
TEXTS={'login':('HTTP přihlášení selhalo: špatné jméno nebo heslo v profilu','The HTTP sign-in failed: wrong user name or password in the profile'),
 'empty':('Playlist je prázdný','The playlist is empty'),'no_stream':('Kamera nemá žádný stream','The camera has no stream'),
 'no_mpv':('Pro kamery chybí přehrávač mpv','The mpv player for cameras is missing')}
def text(key):return TEXTS[key][0 if LANG=='cs' else 1]
OFFLINE_PAGE='''<body style="margin:0;height:100vh;display:grid;place-items:center;background:#10131a;color:#f4f6fa;font-family:DejaVu Sans,sans-serif">
<div style="text-align:center"><div id="t" style="font-size:22vh;font-weight:700;font-variant-numeric:tabular-nums"></div>
<div style="font-size:3.4vh;color:#9aa3b5;margin-top:3vh">%s</div></div>
<script>const t=()=>document.getElementById('t').textContent=new Date().toLocaleTimeString('%s',{hour:'2-digit',minute:'2-digit'});t();setInterval(t,1000)</script></body>'''
def offline(page,a,error):
 import html
 print('Item',a.get('name'),'did not load:',str(error)[:200],flush=True)
 try:set_page(page,OFFLINE_PAGE%(html.escape(str(a.get('name') or '')),'cs-CZ' if LANG=='cs' else 'en-GB'))
 except Exception:pass

# CARACAL_COOKIE_ACCEPT_V2
COOKIE_ACCEPT_EXACT={
 'accept','accept all','accept all cookies','allow','allow all','allow all cookies','agree','i agree','consent','ok','got it','continue',
 'přijmout','přijmout vše','přijmout všechny','přijmout všechny cookies','přijmout všechny soubory cookie','povolit vše','povolit všechny','souhlasím','souhlasit se vším','akceptovat vše','rozumím','pokračovat',
 'alle akzeptieren','alles akzeptieren','alle zulassen','tout accepter','accepter tout','aceptar todo','aceptar todas','accetta tutto','accetta tutti','alles accepteren','accepteer alles','zaakceptuj wszystko','zgadzam się'
}
COOKIE_POSITIVE=('accept all','allow all','přijmout vše','přijmout všechny','povolit vše','povolit všechny','souhlasit se vším','alle akzeptieren','alles akzeptieren','tout accepter','aceptar todo','accetta tutto','alles accepteren','zaakceptuj wszystko')
COOKIE_NEGATIVE=('reject','decline','deny','necessary','essential','settings','manage','preferences','odmítnout','zamítnout','nezbytné','nastavení','spravovat','vybrat','upravit')
COOKIE_SELECTORS=['#onetrust-accept-btn-handler','#didomi-notice-agree-button','#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll','[data-testid="uc-accept-all-button"]','.fc-cta-consent','.qc-cmp2-summary-buttons button[mode="primary"]','.cmpboxbtnyes','.cc-allow','.js-cookie-consent-agree','button[id*="accept-all" i]','button[class*="accept-all" i]','button[data-action*="accept" i]']
# After a page has loaded the player still looks for a cookie banner and sets the scroll position, for up to 8 s each. A
# command that comes meanwhile (an emergency message, "show now", "next") ends the waiting: it must not come late.
command={'seen':None,'asked':0.0,'new':False}
def interrupted():
 if not command['new'] and command['seen'] is not None and time.time()-command['asked']>=.4:
  command['asked']=time.time();cmd=get('/api/v6/player/command') or {}
  command['new']=int(cmd.get('command_id') or 0)>command['seen'] or bool(cmd.get('cast')) or cmd.get('screen')=='off'
 return command['new']
def _cookie_norm(value):
 return re.sub(r'\s+',' ',str(value or '').strip().lower())
def _cookie_visible_candidates(frame):
 try:return frame.locator('button, [role="button"], input[type="button"], input[type="submit"], a').all()
 except Exception:return []
def _cookie_click_shadow(frame):
 try:
  return bool(frame.evaluate(r"""({exact,positive,negative})=>{const norm=s=>(s||'').toLowerCase().replace(/\s+/g,' ').trim();const scan=root=>{for(const el of root.querySelectorAll('*')){if(el.shadowRoot){const x=scan(el.shadowRoot);if(x)return x}const role=el.getAttribute&&el.getAttribute('role');const tag=(el.tagName||'').toLowerCase();if(!(tag==='button'||tag==='a'||tag==='input'||role==='button'))continue;const t=norm(el.innerText||el.value||el.getAttribute('aria-label')||el.title);if(!t||negative.some(x=>t.includes(x)))continue;if(exact.includes(t)||positive.some(x=>t.includes(x))){const r=el.getBoundingClientRect();if(r.width>0&&r.height>0){el.click();return true}}}return false};return scan(document)}""",{'exact':list(COOKIE_ACCEPT_EXACT),'positive':list(COOKIE_POSITIVE),'negative':list(COOKIE_NEGATIVE)}))
 except Exception:return False
def auto_accept_all_cookies(page,wait=8.0):
 deadline=time.time()+wait
 while time.time()<deadline:
  if interrupted():return False
  for frame in list(page.frames):
   for selector in COOKIE_SELECTORS:
    try:
     el=frame.locator(selector).first
     if el.count() and el.is_visible(timeout=100):el.click(timeout=1000,force=True);print('Cookie banner accepted:',selector,flush=True);page.wait_for_timeout(300);return True
    except Exception:pass
   for el in _cookie_visible_candidates(frame):
    try:
     if not el.is_visible(timeout=80):continue
     text=_cookie_norm(el.inner_text(timeout=100) or el.get_attribute('value') or el.get_attribute('aria-label') or el.get_attribute('title'))
     if not text or any(x in text for x in COOKIE_NEGATIVE):continue
     if text in COOKIE_ACCEPT_EXACT or any(x in text for x in COOKIE_POSITIVE):
      el.click(timeout=1000,force=True);print('Cookie banner accepted:',text,flush=True);page.wait_for_timeout(300);return True
    except Exception:pass
   if _cookie_click_shadow(frame):print('Cookie banner accepted in shadow DOM',flush=True);page.wait_for_timeout(300);return True
  page.wait_for_timeout(350)
 print('Cookie banner: no accept-all button found',flush=True)
 return False


# CARACAL_HTTP_AUTH_V1
# HTTP Basic/Digest log-in (the browser's own user name / password pop-up). The credentials go into the address
# (https://user:password@server/...): Chromium answers the server's challenge itself, no pop-up appears, and it keeps
# them for the further requests of that server. They are used only for the server of the profile.
from urllib.parse import quote as _quote,urlsplit as _urlsplit,urlunsplit as _urlunsplit
def _origin(url):
 p=_urlsplit(url);return (p.scheme.lower(),(p.hostname or '').lower(),p.port or (443 if p.scheme.lower()=='https' else 80))
def _with_credentials(url,user,password):
 p=_urlsplit(url);host=p.netloc.rsplit('@',1)[-1]
 return _urlunsplit((p.scheme,f"{_quote(user or '',safe='')}:{_quote(password or '',safe='')}@{host}",p.path,p.query,p.fragment))
def show_http_auth(page,a,pr):
 # the playlist item's own address when it is on the profile's server, otherwise the profile's address
 url=a['source'] if _origin(a['source'])==_origin(pr['target_url']) else pr['target_url']
 secret=_with_credentials(url,pr['username'],pr['password'])
 try:
  # 1) the address with the credentials only logs Chromium in ('commit' = the server accepted them);
  # 2) the page itself is then opened without them: a page whose address contains credentials cannot make
  #    requests to relative addresses (fetch fails), which breaks dashboards. Chromium reuses the log-in.
  page.goto(secret,wait_until='commit',timeout=45000)
  page.goto(url,wait_until='domcontentloaded',timeout=45000)
 except Exception as e:
  message=str(e).replace(secret,url)   # never log the password
  if 'ERR_INVALID_AUTH_CREDENTIALS' not in message:raise RuntimeError(message) from None
  # wrong user name or password: an explanation on the screen instead of restarting the player over and over
  print('HTTP login',pr.get('name'),'failed: wrong user name or password for',url,flush=True)
  # Chromium loads its own error page right after the failure: wait for it, then replace it with ours
  error_page='data:text/html;charset=utf-8,'+_quote('<body style="margin:0;background:#0b1018;color:#f8fafc;display:grid;place-items:center;height:100vh;font:28px DejaVu Sans,sans-serif;text-align:center"><div>CARACAL<br><small style="color:#94a3b8">'+text('login')+'</small></div></body>')
  try:page.wait_for_url(lambda u:u.startswith('chrome-error:'),timeout=3000)
  except Exception:pass
  for _ in range(3):
   try:page.goto(error_page,timeout=10000);break
   except Exception:page.wait_for_timeout(500)

# Dark mode of websites (item 'dark' from the playlist): 'dark' asks the page for its own dark look
# (prefers-color-scheme), 'force' also darkens pages without one (Chromium's automatic dark mode). Applied only when
# it changes; a new browser starts without it.
dark_applied={}   # page -> the mode it has now
def apply_dark(page,mode,cdp=None):
 cdp=cdp if cdp is not None else CDP
 mode=mode if mode in ('dark','force') else 'off'
 if mode==dark_applied.get(page):return
 try:page.emulate_media(color_scheme='dark' if mode!='off' else 'light')
 except Exception as e:print('dark mode',e,flush=True)
 try:
  if cdp is not None:cdp.send('Emulation.setAutoDarkModeOverride',{'enabled':True} if mode=='force' else {})
 except Exception as e:print('automatic dark mode',e,flush=True)
 dark_applied[page]=mode

# Between two items the picture on the screen stays as it was until the next one is really drawn. The curtain is a window
# over everything without a background: X then leaves the pixels that are there, so it costs no memory and nothing has
# to be copied. Without it Chromium shows its empty white page between two websites, a flash that lights up a dark room.
CURTAIN_MAX=25   # s; a page that takes longer is shown as it is
class XAttributes(ctypes.Structure):
 _fields_=[('background_pixmap',ctypes.c_ulong),('background_pixel',ctypes.c_ulong),('border_pixmap',ctypes.c_ulong),('border_pixel',ctypes.c_ulong),
  ('bit_gravity',ctypes.c_int),('win_gravity',ctypes.c_int),('backing_store',ctypes.c_int),('backing_planes',ctypes.c_ulong),('backing_pixel',ctypes.c_ulong),
  ('save_under',ctypes.c_int),('event_mask',ctypes.c_long),('do_not_propagate_mask',ctypes.c_long),('override_redirect',ctypes.c_int),
  ('colormap',ctypes.c_ulong),('cursor',ctypes.c_ulong)]
class Curtain:
 def __init__(self):self.x=self.display=self.window=self.timer=None;self.lock=threading.RLock()
 def _open(self):
  x=ctypes.cdll.LoadLibrary('libX11.so.6');x.XOpenDisplay.restype=ctypes.c_void_p;x.XDefaultRootWindow.restype=ctypes.c_ulong;x.XCreateWindow.restype=ctypes.c_ulong
  x.XDefaultRootWindow.argtypes=x.XDefaultVisual.argtypes=[ctypes.c_void_p]
  x.XCreateWindow.argtypes=[ctypes.c_void_p,ctypes.c_ulong]+[ctypes.c_int]*2+[ctypes.c_uint]*3+[ctypes.c_int,ctypes.c_uint,ctypes.c_void_p,ctypes.c_ulong,ctypes.c_void_p]
  for f in ('XMapRaised','XUnmapWindow'):getattr(x,f).argtypes=[ctypes.c_void_p,ctypes.c_ulong]
  x.XMoveResizeWindow.argtypes=[ctypes.c_void_p,ctypes.c_ulong]+[ctypes.c_int]*2+[ctypes.c_uint]*2
  x.XStoreName.argtypes=[ctypes.c_void_p,ctypes.c_ulong,ctypes.c_char_p];x.XSync.argtypes=[ctypes.c_void_p,ctypes.c_int]
  d=x.XOpenDisplay(os.getenv('DISPLAY',':0').encode())
  if not d:raise RuntimeError('no X display')
  a=XAttributes(background_pixmap=0,override_redirect=1)   # CWBackPixmap (None) | CWOverrideRedirect
  w=x.XCreateWindow(d,x.XDefaultRootWindow(d),0,0,16,16,0,0,1,None,1|512,ctypes.byref(a))
  x.XStoreName(d,w,b'caracal-curtain');self.x,self.display,self.window=x,d,w
 def drop(self,area=None):
  # the picture freezes (area: only the part of the screen with the playlist, the zones around it go on)
  with self.lock:
   try:
    if not self.window:self._open()
    x0,y0,w,h=area or (0,0)+display_size()
    self.x.XMoveResizeWindow(self.display,self.window,x0,y0,w,h);self.x.XMapRaised(self.display,self.window);self.x.XSync(self.display,0)
    if self.timer:self.timer.cancel()
    self.timer=threading.Timer(CURTAIN_MAX,self.lift);self.timer.daemon=True;self.timer.start()
   except Exception as e:print('curtain',e,flush=True)
 def lift(self):
  with self.lock:
   if self.timer:self.timer.cancel();self.timer=None
   if self.window:self.x.XUnmapWindow(self.display,self.window);self.x.XSync(self.display,0)
curtain=Curtain()
class Shutter:
 # While the player starts, its windows (the browser, the zones, the cells) open one after another and each is white for a
 # moment: a strobe light. The shutter is a black window in the composite overlay window of X, which is above every other
 # window whatever is opened meanwhile. It opens with the first item on the screen.
 def __init__(self):self.x=self.display=self.timer=None;self.lock=threading.RLock()
 def close(self):
  with self.lock:
   if self.display:return
   try:
    x=ctypes.cdll.LoadLibrary('libX11.so.6');comp=ctypes.cdll.LoadLibrary('libXcomposite.so.1')
    x.XOpenDisplay.restype=ctypes.c_void_p;x.XDefaultRootWindow.restype=x.XCreateSimpleWindow.restype=comp.XCompositeGetOverlayWindow.restype=ctypes.c_ulong
    x.XDefaultRootWindow.argtypes=x.XCloseDisplay.argtypes=[ctypes.c_void_p];x.XSync.argtypes=[ctypes.c_void_p,ctypes.c_int];x.XMapWindow.argtypes=[ctypes.c_void_p,ctypes.c_ulong]
    x.XCreateSimpleWindow.argtypes=[ctypes.c_void_p,ctypes.c_ulong]+[ctypes.c_int]*2+[ctypes.c_uint]*3+[ctypes.c_ulong]*2
    comp.XCompositeGetOverlayWindow.argtypes=[ctypes.c_void_p,ctypes.c_ulong]
    d=x.XOpenDisplay(os.getenv('DISPLAY',':0').encode())
    if not d:return
    over=comp.XCompositeGetOverlayWindow(d,x.XDefaultRootWindow(d));w,h=display_size()
    x.XMapWindow(d,x.XCreateSimpleWindow(d,over,0,0,w,h,0,0,0));x.XSync(d,0)
    self.x,self.display=x,d;self.timer=threading.Timer(60,self.open);self.timer.daemon=True;self.timer.start()
   except Exception as e:print('shutter',e,flush=True)   # without the composite extension the start is only less nice
 def open(self):
  with self.lock:
   if self.timer:self.timer.cancel();self.timer=None
   if self.display:self.x.XCloseDisplay(self.display);self.display=None   # X takes the window and the overlay away
shutter=Shutter()
PAINTED_JS="""()=>{const m=document.querySelector('body>img,body>video');
if(m&&document.body.children.length===1)return m.tagName==='IMG'?m.complete:m.readyState>=2;
return performance.getEntriesByName('first-contentful-paint').length>0&&(document.readyState==='complete'||performance.now()>4000)}"""
def painted(page,wait=6.0):
 # the page has drawn its content (not only an empty background) and has had a moment for its styles
 end=time.time()+wait
 while time.time()<end:
  if interrupted():return   # another item comes in a moment
  try:
   if page.evaluate(PAINTED_JS):break
  except Exception:pass   # it is just navigating
  page.wait_for_timeout(80)
 page.wait_for_timeout(250)
def reveal(page=None,wait=6.0):
 if page is not None:painted(page,wait)
 keep_picture(main_windows()+cell_windows())
 curtain.lift();shutter.open()

def background(cdp,dark):
 # what shows between two pages, before the next one paints: dark when the next page is dark, so a dark page
 # does not flash white on its way in (Chromium's own blank page is white)
 try:
  if cdp is not None:cdp.send('Emulation.setDefaultBackgroundColorOverride',{'color':{'r':16,'g':19,'b':26,'a':1}} if dark else {})
 except Exception as e:print('background',e,flush=True)
def go(page,url,mode='off',cdp=None,dark_bg=None,timeout=45000):
 # The page on the screen keeps its look until the next document has come: switching the dark mode earlier
 # turned a dark page white for the moment the next one took to load.
 cdp=cdp if cdp is not None else CDP
 dark_bg=mode in ('dark','force') if dark_bg is None else dark_bg
 if dark_bg:background(cdp,True)
 try:
  page.goto(url,wait_until='commit',timeout=timeout)
  apply_dark(page,mode,cdp)
  page.wait_for_load_state('domcontentloaded',timeout=timeout)
 finally:
  if dark_bg:background(cdp,False)
def set_page(page,html):
 # a page of our own (a picture, a video, a message): it has its own dark background, the dark mode goes off after it
 page.set_content(html);apply_dark(page,'off')
def widget_dark(url):
 return 'theme=light' not in str(url)
def is_widget_url(url):
 return str(url).startswith(BASE+'/widgets?')

# Where a website starts. The element that scrolls is the one under the middle of the screen (Grafana and many web
# apps scroll an inner container, not the page), otherwise the page itself. Returns [x, y, the most y can be].
SCROLL_JS=r"""a=>{const can=e=>{if(!e||e===document.body||e===document.documentElement)return false;const s=getComputedStyle(e);return /(auto|scroll|overlay)/.test(s.overflowY+s.overflowX)&&(e.scrollHeight>e.clientHeight+2||e.scrollWidth>e.clientWidth+2)};
let el=document.elementFromPoint(innerWidth/2,innerHeight/2);while(el&&!can(el))el=el.parentElement;const t=el||document.scrollingElement||document.documentElement;
if(a.to){t.scrollTop=a.y;t.scrollLeft=a.x}else{t.scrollTop+=a.dy}
return [Math.round(t.scrollLeft),Math.round(t.scrollTop),Math.max(0,t.scrollHeight-t.clientHeight)]}"""
def scroll(page,dy=0,y=None,x=0):
 try:return page.evaluate(SCROLL_JS,{'to':y is not None,'y':y or 0,'x':x or 0,'dy':dy})
 except Exception as e:print('scroll',e,flush=True);return None
def apply_scroll(page,a):
 # pages that load their content later (dashboards, lists) are not long enough at once: tried again for a while
 x,y=int(a.get('scroll_x') or 0),int(a.get('scroll_y') or 0)
 if not x and not y:return
 for wait in (0,1500,2500,4000):
  for _ in range(wait//250):
   if interrupted():return
   page.wait_for_timeout(250)
  got=scroll(page,y=y,x=x)
  if got and got[1]>=y-2:return
 print('Scroll: the page is shorter than the saved position',got,flush=True)
# Cameras: the streams of a camera item play in mpv windows over the browser, as a grid (Chromium cannot play RTSP).
# They stay for the item's display time; a stream that drops is started again.
CAMERA_TAG='caracal-camera'
cameras={'procs':[],'item':None,'specs':[],'rects':[],'placed':set()}
def camera_grid(n,w,h,layout='auto'):
 cols={'1':1,'2':2,'2x2':2,'3x3':3}.get(layout) or (1 if n<=1 else 2 if n<=4 else 3)
 rows=max(1,-(-n//cols)) if layout!='2' else 1
 cols=max(cols,-(-n//rows)) if layout=='2' else cols
 cw,ch=w//cols,h//rows
 return [(cw,ch,(i%cols)*cw,(i//cols)*ch) for i in range(n)]
def camera_args(url,cell,audio=False,index=0):
 cw,ch,x,y=cell
 return ['mpv','--no-config','--really-quiet','--title=%s-%d'%(CAMERA_TAG,index),'--no-border','--ontop','--no-osc','--no-input-default-bindings',
  '--input-vo-keyboard=no','--cursor-autohide=always','--stop-screensaver=no','--keepaspect=yes','--profile=low-latency','--untimed','--cache=no',
  '--rtsp-transport=tcp','--hwdec=auto-safe','--network-timeout=10',f'--geometry={cw}x{ch}+{x}+{y}']+([] if audio else ['--no-audio'])+[url]
def stop_cameras():
 for p in cameras['procs']:
  try:p.terminate()
  except Exception:pass
 for p in cameras['procs']:
  try:p.wait(3)
  except Exception:
   try:p.kill()
   except Exception:pass
 cameras.update(procs=[],item=None,specs=[],rects=[],placed=set())
def start_cameras(a):
 import shutil
 cam=get('/api/player/camera/'+str(a['id']))
 if not cam or not cam.get('streams'):return text('no_stream')
 if not shutil.which('mpv'):return text('no_mpv')
 ox,oy,w,h=MAIN or (0,0)+display_size();env=dict(os.environ,DISPLAY=os.getenv('DISPLAY',':0'))
 cells=[(cw,ch,x+ox,y+oy) for cw,ch,x,y in camera_grid(len(cam['streams']),w,h,cam.get('layout','auto'))]
 specs=[camera_args(s['url'],cells[i],cam.get('audio') and i==0,i) for i,s in enumerate(cam['streams'])]
 cameras.update(item=a['id'],specs=specs,rects=[(x,y,cw,ch) for cw,ch,x,y in cells],placed=set(),procs=[subprocess.Popen(x,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for x in specs])
 return ''
def place_cameras():
 # Openbox reads the 'no border' of mpv as a frame with everything, so a new camera window has its frame taken off here
 for i,rect in enumerate(cameras['rects']):
  if i in cameras['placed']:continue
  try:ids=subprocess.check_output(['xdotool','search','--onlyvisible','--name','^%s-%d$'%(CAMERA_TAG,i)],text=True,env=XENV(),stderr=subprocess.DEVNULL).split()
  except Exception:ids=[]
  for wid in ids:undecorate(wid,rect)
  if ids:cameras['placed'].add(i)
 return len(cameras['placed'])
def wait_cameras(wait=4.0):
 # until the streams have their windows (mpv opens one with the first picture)
 end=time.time()+wait
 while time.time()<end and cameras['procs']:
  if place_cameras()>=len(cameras['procs']):break
  time.sleep(.2)
def watch_cameras():
 # a camera that dropped (network, reboot of the camera) is started again
 env=dict(os.environ,DISPLAY=os.getenv('DISPLAY',':0'))
 for i,p in enumerate(cameras['procs']):
  if p.poll() is not None:
   print('camera stream ended, starting it again',flush=True);cameras['placed'].discard(i)
   cameras['procs'][i]=subprocess.Popen(cameras['specs'][i],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 if len(cameras['placed'])<len(cameras['rects']):place_cameras()
# Several things on one screen: every cell is an app window of the same browser (a second Chromium started with the
# same profile only asks the running one to open it), so the cells share its logins. The windows only ever change
# their stacking: hidden cells wait below the main window (on a blank page), a multi view loads its pages into them
# there, at their places and sizes, and then raises them all at once; going on, the next item loads in the main
# window under the cells and the cells go below again. Nothing is opened, resized or minimized on the way, which is
# what flickered: a new window first shows full screen until it gets its place.
WIDGET_PREFIX='caracal-widget:'
APP_BLANK='data:text/html,<title>%s</title><meta name="color-scheme" content="dark"><body style="margin:0;background:#000">'
CELL_BLANK=APP_BLANK%'caracal-cell-%d'
cells={'pages':[],'cdps':[],'rects':[],'item':None,'shown':False}
def window_state(cdp,state,rect=None):
 # the window to 'normal' (at rect) or 'fullscreen'; Chromium changes between states only through 'normal'.
 # True when something had to change.
 wid=cdp.send('Browser.getWindowForTarget')['windowId'];b=cdp.send('Browser.getWindowBounds',{'windowId':wid})['bounds'];now=b.get('windowState')
 if state=='normal':
  if now=='normal' and (not rect or (b.get('left'),b.get('top'),b.get('width'),b.get('height'))==tuple(rect)):return False
  if now!='normal':cdp.send('Browser.setWindowBounds',{'windowId':wid,'bounds':{'windowState':'normal'}})
  if rect:cdp.send('Browser.setWindowBounds',{'windowId':wid,'bounds':dict(zip(('left','top','width','height'),rect))})
  return True
 if now==state:return False
 if now!='normal':cdp.send('Browser.setWindowBounds',{'windowId':wid,'bounds':{'windowState':'normal'}})
 cdp.send('Browser.setWindowBounds',{'windowId':wid,'bounds':{'windowState':state}})
 return True
def named_windows(name):
 # app windows by the name Chromium gives them from their first address (it stays, unlike the title)
 try:return subprocess.check_output(['xdotool','search','--onlyvisible','--classname',name],text=True,env=XENV(),stderr=subprocess.DEVNULL).split()
 except Exception:return []
def cell_windows(i=None):
 return named_windows('caracal-cell-%s_'%('[0-9]+' if i is None else i))
def open_app_window(ctx,title):
 # a second Chromium started with the same profile only asks the running one to open the window
 with ctx.expect_page(timeout=15000) as info:
  subprocess.Popen(['/usr/bin/chromium','--user-data-dir='+PROFILE,'--no-sandbox','--test-type','--app='+APP_BLANK%title],env=XENV(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 return info.value,info.value.context.new_cdp_session(info.value)
def keep_picture(wids):
 # X fills a window that comes up again with its background (light grey for Chromium) until Chromium draws it,
 # which flashed when the main window came back over the cells; without a background X leaves what was there
 try:
  import ctypes
  x=ctypes.cdll.LoadLibrary('libX11.so.6');x.XOpenDisplay.restype=ctypes.c_void_p
  d=x.XOpenDisplay(os.getenv('DISPLAY',':0').encode())
  if not d:return
  for w in wids:x.XSetWindowBackgroundPixmap(ctypes.c_void_p(d),ctypes.c_ulong(int(w)),ctypes.c_ulong(0))
  x.XFlush(ctypes.c_void_p(d));x.XCloseDisplay(ctypes.c_void_p(d))
 except Exception as e:print('window background',e,flush=True)
def main_windows():
 skip=set(cell_windows()+zone_windows())
 return [w for w in windows('^chromium$|^Chromium$') if w not in skip]
def wm(wid,*args):
 subprocess.run(['wmctrl','-i','-r',wid]+list(args),env=XENV(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def activate(wid):
 subprocess.run(['wmctrl','-i','-a',wid],env=XENV(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def multi_rects(layout,area):
 x,y,w,h=area;hw,hh,tw=w//2,h//2,w//3;bw=w*2//3
 return {'2':[(x,y,hw,h),(x+hw,y,w-hw,h)],'2v':[(x,y,w,hh),(x,y+hh,w,h-hh)],
         '3':[(x,y,tw,h),(x+tw,y,tw,h),(x+2*tw,y,w-2*tw,h)],
         '1+2':[(x,y,bw,h),(x+bw,y,w-bw,hh),(x+bw,y+hh,w-bw,h-hh)],
         '2x2':[(x,y,hw,hh),(x+hw,y,w-hw,hh),(x,y+hh,hw,h-hh),(x+hw,y+hh,w-hw,h-hh)]}.get(layout,[])
def stack_cell(i,up):
 # above everything (on the screen) or below the main window (hidden, still drawn, so it is ready when it comes up)
 for wid in cell_windows(i):
  wm(wid,'-b','remove,below' if up else 'remove,above');wm(wid,'-b','add,above' if up else 'add,below')
def place_cell(i,rect=None,force=True):
 # force: the frame and the place are set again even when Chromium reports the right bounds (right after opening)
 rect=rect or cells['rects'][i];moved=False
 try:moved=window_state(cells['cdps'][i],'normal',rect)
 except Exception as e:print('cell',i,e,flush=True)
 if moved or force:
  for wid in cell_windows(i):undecorate(wid,rect)
def open_cells(ctx,n,area):
 # a missing cell opens (the window manager shows it full screen for a moment) and goes below the main window at once
 while len(cells['pages'])<n:
  i=len(cells['pages'])
  p,cdp=open_app_window(ctx,'caracal-cell-%d'%i);cells['pages'].append(p);cells['cdps'].append(cdp)
  for _ in range(30):   # its X window, to put it below
   if cell_windows(i):break
   time.sleep(.1)
  stack_cell(i,False);place_cell(i,area)
 if not cells['shown']:   # the main window keeps the focus (and so the top) while the cells are hidden
  for w in main_windows():activate(w)
def close_cell(i):
 p=cells['pages'].pop(i);cells['cdps'].pop(i);dark_applied.pop(p,None)
 if i<len(cells['rects']):cells['rects'].pop(i)
 try:p.close()
 except Exception:pass
def close_cells():
 while cells['pages']:close_cell(len(cells['pages'])-1)
 cells.update(rects=[],item=None,shown=False)
def blank_cell(i):
 # a hidden cell gives its page up: a dashboard nobody sees would only take memory
 try:cells['pages'][i].goto(CELL_BLANK%i);apply_dark(cells['pages'][i],'off',cells['cdps'][i])
 except Exception:pass
def show_main():
 # after a multi view: the next item is in the main window already; the cells go below it
 if not cells['shown']:return
 cells.update(shown=False,item=None)
 keep_picture(main_windows())
 for w in main_windows():activate(w)   # focused, so a full-screen window is above everything
 for i in range(len(cells['pages'])):stack_cell(i,False)
 fullscreen()
 for i in range(len(cells['pages'])):blank_cell(i)
def watch_cells():
 # a cell that the window manager or Chromium moved goes back to its place; the cells stay above, and the main
 # window must not have the focus (a focused full-screen window comes over windows that are above)
 for i in range(len(cells['rects'])):
  try:place_cell(i,force=False);stack_cell(i,True)
  except Exception as e:print('cell watch',e,flush=True)
 try:
  active=subprocess.check_output(['xdotool','getactivewindow'],text=True,env=XENV(),stderr=subprocess.DEVNULL).strip()
  if active and str(int(active)) in {str(int(w)) for w in main_windows()}:
   first=cell_windows(0)
   if first:activate(first[0])
 except Exception:pass
def show_multi(page,a):
 area=MAIN or (0,0)+display_size();rects=multi_rects(a.get('layout'),area);specs=(a.get('cells') or [])[:len(rects)]
 if not specs:show_main();set_page(page,'<body style="margin:0;background:#000"></body>');return
 before=len(cells['rects']) if cells['shown'] else 0   # cells on the screen already (from another multi view)
 open_cells(page.context,len(specs),area)
 for i in range(len(specs),before):stack_cell(i,False);blank_cell(i)   # the cells it does not need go below
 loaded=[None]*len(specs)
 # loaded at their places, below the item still on the screen; from another multi view the hidden cells come first
 # and come up at once, then the ones on the screen change in place
 for i in list(range(before,len(specs)))+list(range(min(before,len(specs)))):
  cell={**specs[i],'name':f"{a.get('name')} · {i+1}"}
  place_cell(i,rects[i])
  try:loaded[i]=load_web(cells['pages'][i],cell,cells['cdps'][i])
  except Exception as e:print('cell',i,'did not load:',e,flush=True);offline(cells['pages'][i],cell,e);loaded[i]=False
  if before:keep_picture(cell_windows(i));stack_cell(i,True)
 cells.update(rects=rects[:len(specs)],item=a.get('id'),shown=True)
 keep_picture(cell_windows())
 for i in range(len(specs)):stack_cell(i,True)
 first=cell_windows(0)
 if first:activate(first[0])   # the focus leaves the main window, which goes under the cells
 for i in range(len(specs)):
  if loaded[i] is not None:painted(cells['pages'][i],3.0 if loaded[i] is False else 6.0)
 reveal()
 set_page(page,'<body style="margin:0;background:#000"></body>')   # the covered main window gives its page up
 for i,cell in enumerate(specs):
  if loaded[i]:finish_web(cells['pages'][i],cell,cookie_wait=3.0)
def scroll_target(page,cell):
 return cells['pages'][cell] if cells['shown'] and cell<len(cells['pages']) else page
def show(page,a):
 # the picture that is there stays until the item is drawn
 curtain.drop(None if a['kind']=='takeover' else MAIN)
 try:show_item(page,a)
 finally:curtain.lift();shutter.open()
def show_item(page,a):
 if cameras['procs']:stop_cameras()
 if a['kind']=='multi':return show_multi(page,a)
 if a['kind']=='takeover':   # an emergency message from CARACAL Fleet
  command['new']=False   # its own page is waited for
  go(page,BASE+'/takeover',dark_bg=True)
  show_main();reveal(page,2.0)
  if MAIN:   # the whole screen: the zones step aside
   try:CDP.send('Browser.setWindowBounds',{'windowId':CDP.send('Browser.getWindowForTarget')['windowId'],'bounds':{'left':0,'top':0,'width':display_size()[0],'height':display_size()[1]}})
   except Exception:pass
   stop_zones()
  return
 if a['kind']=='camera':
  set_page(page,'<body style="margin:0;background:#000"></body>');show_main()
  error=start_cameras(a)
  if not error:wait_cameras()
  if error:set_page(page,'<body style="margin:0;background:#000;color:#94a3b8;display:grid;place-items:center;height:100vh;font:26px DejaVu Sans,sans-serif">'+error+'</body>')
  return
 if a['kind']=='web':show_web(page,a,ready=lambda:(show_main(),reveal(page)))
 else:
  if a['kind']=='image':set_page(page,f'<body style="margin:0;background:#000;overflow:hidden"><img src="{BASE+a["source"]}" style="width:100vw;height:100vh;object-fit:contain"></body>')
  else:set_page(page,f'<body style="margin:0;background:#000;overflow:hidden"><video src="{BASE+a["source"]}" autoplay muted loop style="width:100vw;height:100vh;object-fit:contain"></video></body>')
  show_main();reveal(page)
def show_web(page,a,cdp=None,cookie_wait=8.0,ready=None):
 # a website (or a widget of this node) with its login, size, dark mode and where it starts; ready() runs once the
 # page is there (before the cookie banner and the scroll position)
 try:
  if load_web(page,a,cdp):
   if ready:ready();ready=None
   finish_web(page,a,cookie_wait)
 finally:
  if ready:ready()
def load_web(page,a,cdp=None):
 # the page itself; False when there is nothing more to do (a widget, a page that did not load)
 src=str(a.get('source',''))
 if src.startswith(WIDGET_PREFIX) or is_widget_url(src):
  url=BASE+'/widgets?'+src[len(WIDGET_PREFIX):] if src.startswith(WIDGET_PREFIX) else src
  try:go(page,url,'off',cdp,dark_bg=widget_dark(url))
  except Exception as e:offline(page,a,e)
  return False
 mode=a.get('dark')
 pid=a.get('auth_profile_id');pr=get('/api/player/profile/'+str(pid)) if pid else None
 if pr and pr.get('auth_type')=='http':show_http_auth(page,a,pr)
 elif pr:
  page.goto(pr['login_url'],wait_until='domcontentloaded',timeout=45000);pw=page.locator(pr['pass_selector'])
  if pw.count():
   # a wrong selector must not stop the player: the target page is shown anyway and the error is logged
   try:
    page.locator(pr['user_selector']).first.fill(pr['username'],timeout=10000);pw.first.fill(pr['password'],timeout=10000)
    try:pw.first.press('Enter',timeout=5000)
    except Exception:page.locator(pr['submit_selector']).first.click(force=True,timeout=5000)
    try:page.wait_for_load_state('domcontentloaded',timeout=15000)
    except Exception:pass
    page.wait_for_timeout(1500)
   except Exception as e:print('Login',pr.get('name'),'failed:',e,flush=True)
  try:go(page,pr['target_url'],mode,cdp)
  except Exception as e:offline(page,a,e);return False
 else:
  try:go(page,a['source'],mode,cdp)
  except Exception as e:offline(page,a,e);return False
 apply_dark(page,mode,cdp)   # also after a log-in, whose pages came before the target
 z=float(a.get('scale') or 1)
 try:page.evaluate("z=>{document.documentElement.style.zoom=String(z);document.body.style.zoom=String(z)}",z)
 except Exception as e:print('zoom',e,flush=True)
 return True
def finish_web(page,a,cookie_wait=8.0):
 auto_accept_all_cookies(page,cookie_wait)
 apply_scroll(page,a)
# The screen on and off (the administration, CARACAL Fleet). Off: the TV to standby over HDMI-CEC first (it needs
# the HDMI picture to hear the device), then the picture off (DPMS: the TV gets no signal, a monitor sleeps). On:
# the picture first, then the TV on and switched to this input. The player shows nothing meanwhile.
def xset(*args):
 env=dict(os.environ,DISPLAY=os.getenv('DISPLAY',':0'))
 if 'XAUTHORITY' not in env and os.path.exists('/home/caracal/.Xauthority'):env['XAUTHORITY']='/home/caracal/.Xauthority'
 try:r=subprocess.run(['xset',*args],env=env,capture_output=True,text=True,timeout=10);return r.returncode,r.stdout+r.stderr
 except Exception as e:return 1,str(e)
def picture_state():
 # 'on' / 'off' from the display's power saving; None where the display has none (a virtual one)
 code,out=xset('q')
 if code or 'Monitor is' not in out:return None
 return 'off' if re.search(r'Monitor is (Off|in Standby|in Suspend)',out) else 'on'
def picture(on):
 for args in ([('+dpms',),('dpms','force','on'),('-dpms',),('s','off'),('s','noblank')] if on else [('+dpms',),('dpms','0','0','0'),('dpms','force','off')]):
  xset(*args)
 return picture_state()
def cec_ctl(dev,*args):
 try:r=subprocess.run(['cec-ctl','-d',dev,*args],capture_output=True,text=True,timeout=8);return r.returncode,r.stdout+r.stderr
 except Exception as e:return 1,str(e)
def cec(on):
 # {'cec': 'ok' | 'none' (no CEC here) | 'no_tv' (no TV that speaks CEC on the HDMI ports) | 'no_answer' | 'failed', 'tv': its power}
 import glob,shutil
 devs=sorted(glob.glob('/dev/cec[0-9]*'))
 if not devs or not shutil.which('cec-ctl'):return {'cec':'none'}
 dev=pa=None
 for d in devs:   # the HDMI port with the TV: its adapter gets a physical address from the TV (f.f.f.f without one)
  code,out=cec_ctl(d,'--playback','--osd-name','CARACAL')
  m=re.search(r'Physical Address\s*:\s*([0-9a-f]\.[0-9a-f]\.[0-9a-f]\.[0-9a-f])',out)
  if m and m.group(1)!='f.f.f.f':dev,pa=d,m.group(1);break
 if not dev:return {'cec':'no_tv'}
 if on:
  code,out=cec_ctl(dev,'--to','0','--image-view-on')
  cec_ctl(dev,'--to','15','--active-source','phys-addr='+pa)   # the TV switches to this input
 else:code,out=cec_ctl(dev,'--to','0','--standby')
 if re.search(r'nack|not acknowledged|max retries',out,re.I):return {'cec':'no_answer'}
 if code:print('HDMI-CEC',out[-300:],flush=True);return {'cec':'failed'}
 time.sleep(1)
 code,out=cec_ctl(dev,'--to','0','--give-device-power-status')
 m=re.search(r'pwr-state:\s*([a-z][a-z -]*?)\s*\(',out)
 return {'cec':'ok','tv':m.group(1) if m else None}
def screen_power(on):
 if on:
  state=picture(True);time.sleep(1);r=cec(True)
 else:
  r=cec(False);state=picture(False)
 r.update(state='on' if on else 'off',picture=state,at=time.time())
 print('Screen',r,flush=True)
 return r
resume_index=0   # where the playlist continues after the browser was restarted
def run():
 global CDP,LANG,resume_index
 LANG=(get('/api/player/lang') or {}).get('lang','en')
 CDP=None;dark_applied.clear();cells.update(pages=[],cdps=[],rects=[],item=None,shown=False);w,h=display_size();os.makedirs(PROFILE,exist_ok=True)
 stop_cameras();subprocess.run(['pkill','-f','--','--title='+CAMERA_TAG],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)   # left over by a restart
 curtain.lift()
 with sync_playwright() as pw:
  layout=get('/api/player/layout',{}) or {}
  shutter.close();plan_zones(layout,w,h)
  ctx=pw.chromium.launch_persistent_context(PROFILE,headless=False,executable_path='/usr/bin/chromium',ignore_default_args=['--enable-automation'],no_viewport=True,ignore_https_errors=True,args=chromium_args(w,h,MAIN))
  if LOW_MEMORY:print(f'Small memory ({TOTAL_MB} MB): Chromium runs in its low-end mode',flush=True)
  ctx.add_cookies([{'name':'caracal_player','value':player_cookie(),'url':BASE,'httpOnly':True,'sameSite':'Strict'}])   # for the feeds of its widgets
  page=ctx.pages[0] if ctx.pages else ctx.new_page();CDP=ctx.new_cdp_session(page);time.sleep(2);fullscreen()
  # the cells of a multi view open now, while the screen is still black, not over an item later
  page.set_content('<body style="margin:0;background:#000"></body>')
  open_zones(ctx)
  want=max([len(x.get('cells') or []) for x in get('/api/player/playlist-expanded',[]) or [] if x.get('kind')=='multi']+[0])
  if want:
   try:open_cells(ctx,min(want,4),MAIN or (0,0)+(w,h))
   except Exception as e:print('cells',e,flush=True)
  settle_zones()
  idx=resume_index;cur=None;mode='normal';collection_id=None;collection_index=0;remaining=0;duration=0;last_cmd=-1;last_fs=0;restart_id=None;items=[];items_at=0;adjust_until=0;scroll_cell=0;screen_on=True;screen={};screen_check=0;takeover=False;casting=False
  while True:
   # the playlist changes rarely: every 5 s (and right after a command); commands are checked every second
   if time.time()-items_at>=5:
    items=get('/api/player/playlist-expanded',items) or [];items_at=time.time()
    takeover=any(x.get('kind')=='takeover' for x in items)
    if not takeover and (get('/api/player/layout',layout) or {})!=layout:raise RuntimeError('screen layout changed')
    if MAIN and not takeover and not zones['open']:raise RuntimeError('emergency message ended, zones come back')
    # no multi view in the playlist any more: the kept cells are closed
    if cells['pages'] and not cells['shown'] and not any(x.get('kind')=='multi' for x in items):close_cells()
   cmd=get('/api/v6/player/command',{}) or {};cid=int(cmd.get('command_id') or 0);command.update(seen=cid,new=False)
   # a restart requested from the admin UI (Docker: the container restarts the player after it exits)
   if restart_id is None:restart_id=cmd.get('restart_id',0)
   elif cmd.get('restart_id',restart_id)!=restart_id:print('PLAYER RESTART REQUESTED',flush=True);raise SystemExit(0)
   # the screen off: nothing plays (no video or camera wakes it up) until it is on again; an emergency message
   # and a cast switch it on for their time
   cast=cmd.get('cast') or None
   want=cmd.get('screen')!='off' or takeover or bool(cast)
   if want!=screen_on:
    screen_on=want
    if not want:stop_cameras();set_page(page,'<body style="margin:0;background:#000"></body>');show_main()
    screen=screen_power(want);screen_check=time.time()
    if want:   # the playlist goes on where it was; the administration hears it at once, not after the first item
     cur=None;mode='normal';collection_id=None
     post('/api/v2/player/heartbeat',{'current_id':None,'current_name':'','frozen':False,'collection_frozen':False,'remaining':None,'duration':None,'screen':screen})
   if not screen_on:
    shutter.open();last_cmd=cid
    if time.time()-screen_check>30:   # something (a key, a mouse) woke the picture up: off again
     screen_check=time.time()
     if picture_state()=='on':xset('dpms','force','off')
    post('/api/v2/player/heartbeat',{'current_id':None,'current_name':'','frozen':False,'collection_frozen':False,'remaining':None,'duration':None,'screen':screen});time.sleep(1);continue
   # a cast (someone shows their own screen, see /api/player/cast in the app): the casting service's window covers
   # the player, which waits with the page loaded below it. Cameras and videos stop, so the decoder is free for the
   # cast; the window manager is left alone, so the player never comes above the cast. Afterwards the item on the
   # screen is loaded again and its time goes on.
   if bool(cast)!=casting:
    casting=bool(cast)
    if casting:
     print('Cast started:',cast.get('who') or '?',cast.get('source') or '',flush=True)
     stop_cameras()
     if cur and cur.get('kind') in ('video','camera'):set_page(page,'<body style="margin:0;background:#000"></body>')
     # the cells of a multi view and the zones are kept above: they go below, so they never cover the cast
     for i in range(len(cells['pages'])):
      try:stack_cell(i,False)
      except Exception:pass
     for wid in zone_windows():wm(wid,'-b','remove,above');wm(wid,'-b','add,below')
    else:
     print('Cast ended, the playlist goes on',flush=True)
     for wid in zone_windows():wm(wid,'-b','remove,below')
     if zones['open']:watch_zones(ctx)
     # a command that came with the end (an emergency message ends a cast) shows its own item at once
     if cur and not (cid!=last_cmd and cmd.get('action') in ('show','freeze','show_collection','freeze_collection')):show(page,cur);fullscreen()
   if casting:
    last_cmd=cid   # commands sent during the cast are not replayed afterwards
    beat={'current_id':None,'current_name':'','frozen':False,'collection_frozen':False,'remaining':None,'duration':None}
    if screen:beat['screen']=screen
    post('/api/v2/player/heartbeat',beat);time.sleep(1);continue
   if cid!=last_cmd:
    if last_cmd!=-1:items=get('/api/player/playlist-expanded',items) or [];items_at=time.time()
    last_cmd=cid;action=cmd.get('action');item_id=cmd.get('item_id');requested_collection=cmd.get('collection_id')
    if action in ('show','freeze'):
     target=next((x for x in items if int(x['id'])==int(item_id)),None)
     if target:cur=target;show(page,cur);duration=max(5,int(cur.get('duration') or 30));remaining=duration;mode='single-freeze' if action=='freeze' else 'temporary';collection_id=None;fullscreen()
    elif action in ('show_collection','freeze_collection'):
     collection_id=int(requested_collection);group=[x for x in items if x.get('parent_id')==collection_id]
     if group:collection_index=0;cur=group[0];show(page,cur);duration=max(5,int(cur.get('duration') or 30));remaining=duration;mode='collection-freeze' if action=='freeze_collection' else 'collection-temporary';fullscreen()
    elif action=='unfreeze':mode='normal';collection_id=None;cur=None;remaining=0
    elif action in ('scroll','scroll_to'):
     # set from the admin UI: the page moves while a picture of the screen shows where; its position is reported
     ex=cmd.get('extra') or {};scroll_cell=int(ex.get('cell') or 0);adjust_until=time.time()+300
     scroll(scroll_target(page,scroll_cell),dy=int(ex.get('dy') or 0)) if action=='scroll' else scroll(scroll_target(page,scroll_cell),y=int(ex.get('y') or 0),x=int(ex.get('x') or 0))
    elif action=='reload':
     # the same item again (a page that got stuck, new data); its time on the screen goes on
     if cur:print('Reloading',cur.get('name'),flush=True);show(page,cur);fullscreen()
    elif action=='next':
     if mode=='collection-freeze' and collection_id:
      group=[x for x in items if x.get('parent_id')==collection_id]
      if group:collection_index=(collection_index+1)%len(group);cur=group[collection_index];show(page,cur);duration=max(5,int(cur.get('duration') or 30));remaining=duration
     else:
      mode='normal';collection_id=None
      if cur:
       try:idx=(next(i for i,x in enumerate(items) if int(x['id'])==int(cur['id']))+1)%len(items)
       except Exception:idx=(idx+1)%len(items) if items else 0
      cur=None;remaining=0
   if not items:
    if cameras['procs']:stop_cameras()
    if cur is not None:cur=None;set_page(page,'<body style="margin:0;background:#000;color:#fff;display:grid;place-items:center;height:100vh;font:30px system-ui">CARACAL<br><small>'+text('empty')+'</small></body>');show_main()
    shutter.open();post('/api/v2/player/heartbeat',{'current_id':None,'current_name':'','frozen':False,'collection_frozen':False,'remaining':None,'duration':None});time.sleep(1);continue
   if cur is None:cur=items[idx%len(items)];show(page,cur);duration=max(5,int(cur.get('duration') or 30));remaining=duration;fullscreen()
   frozen=mode=='single-freeze';collection_frozen=mode in ('collection-freeze','collection-temporary')
   beat={'current_id':cur['id'],'current_name':cur['name'],'frozen':frozen,'collection_frozen':collection_frozen,'collection_id':collection_id,'remaining':None if frozen else remaining,'duration':duration}
   if screen:beat['screen']=screen
   if time.time()<adjust_until:   # only while the position is being set: one small script a second
    got=scroll(scroll_target(page,scroll_cell),dy=0)
    if got:beat['scroll']={'item_id':cur['id'],'cell':scroll_cell,'x':got[0],'y':got[1],'max':got[2]}
   post('/api/v2/player/heartbeat',beat)
   if time.time()-last_fs>4:
    if zones['open']:watch_zones(ctx)
    if cells['shown']:watch_cells()
    if cameras['procs']:watch_cameras()
    else:fullscreen(True)
    last_fs=time.time()
   time.sleep(1)
   if not frozen:
    remaining-=1
    if remaining<=0:
     if collection_frozen and collection_id:
      group=[x for x in items if x.get('parent_id')==collection_id]
      if group:
       collection_index+=1
       if mode=='collection-temporary' and collection_index>=len(group):
        mode='normal';collection_id=None;cur=None;idx=(idx+1)%len(items);continue
       collection_index=collection_index%len(group);cur=group[collection_index];show(page,cur);duration=max(5,int(cur.get('duration') or 30));remaining=duration;continue
     if mode=='temporary':
      try:idx=(next(i for i,x in enumerate(items) if int(x['id'])==int(cur['id']))+1)%len(items)
      except Exception:idx=0
     else:idx=(idx+1)%len(items)
     mode='normal';cur=None
     if memory_low():resume_index=idx;raise RuntimeError('memory almost full, restarting the browser')
if __name__=='__main__':
 while True:
  try:run()
  except Exception as e:print('PLAYER RESTART',e,flush=True);shutter.close();time.sleep(4)
