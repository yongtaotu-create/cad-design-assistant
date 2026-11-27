import ctypes,subprocess,time,os,uuid,threading,re
from ctypes import wintypes as w
user=ctypes.WinDLL('user32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
class SI(ctypes.Structure):
 _fields_=[('cb',w.DWORD),('lpReserved',w.LPWSTR),('lpDesktop',w.LPWSTR),('lpTitle',w.LPWSTR),('dwX',w.DWORD),('dwY',w.DWORD),('dwXSize',w.DWORD),('dwYSize',w.DWORD),('dwXCountChars',w.DWORD),('dwYCountChars',w.DWORD),('dwFillAttribute',w.DWORD),('dwFlags',w.DWORD),('wShowWindow',w.WORD),('cbReserved2',w.WORD),('lpReserved2',ctypes.POINTER(ctypes.c_byte)),('hStdInput',w.HANDLE),('hStdOutput',w.HANDLE),('hStdError',w.HANDLE)]
class PI(ctypes.Structure):
 _fields_=[('hProcess',w.HANDLE),('hThread',w.HANDLE),('dwProcessId',w.DWORD),('dwThreadId',w.DWORD)]
user.CreateDesktopW.argtypes=[w.LPCWSTR,w.LPCWSTR,w.LPVOID,w.DWORD,w.DWORD,w.LPVOID];user.CreateDesktopW.restype=w.HANDLE
user.CloseDesktop.argtypes=[w.HANDLE];user.CloseDesktop.restype=w.BOOL
kernel.CreateProcessW.argtypes=[w.LPCWSTR,w.LPWSTR,w.LPVOID,w.LPVOID,w.BOOL,w.DWORD,w.LPVOID,w.LPCWSTR,ctypes.POINTER(SI),ctypes.POINTER(PI)];kernel.CreateProcessW.restype=w.BOOL
kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];kernel.WaitForSingleObject.restype=w.DWORD
kernel.GetExitCodeProcess.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)];kernel.GetExitCodeProcess.restype=w.BOOL
kernel.TerminateProcess.argtypes=[w.HANDLE,w.UINT];kernel.TerminateProcess.restype=w.BOOL
kernel.CloseHandle.argtypes=[w.HANDLE];kernel.CloseHandle.restype=w.BOOL
def monitor(name, cwd, stop):
 u=ctypes.WinDLL('user32',use_last_error=True)
 u.OpenDesktopW.argtypes=[w.LPCWSTR,w.DWORD,w.BOOL,w.DWORD];u.OpenDesktopW.restype=w.HANDLE
 u.SetThreadDesktop.argtypes=[w.HANDLE];u.SetThreadDesktop.restype=w.BOOL
 CB=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
 u.EnumDesktopWindows.argtypes=[w.HANDLE,CB,w.LPARAM]
 u.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,ctypes.c_int]
 u.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
 u.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
 d=u.OpenDesktopW(name,0,False,0xF01FF)
 if not d or not u.SetThreadDesktop(d):return
 report=os.path.join(str(cwd),'logs','notice-monitor.txt')
 while not stop.wait(1):
  try:
   data=open(os.path.join(str(cwd),'com-isolation.txt'),encoding='utf-8-sig').read()
   match=re.search(r'appPid=(\d+); desktops=('+re.escape(name)+r')',data)
   if not match:continue
   ownpid=int(match.group(1));found=[]
   @CB
   def cb(h,l):
    text=ctypes.create_unicode_buffer(1024);pid=w.DWORD()
    u.GetWindowTextW(h,text,1024);u.GetWindowThreadProcessId(h,ctypes.byref(pid))
    if pid.value==ownpid and u.IsWindowVisible(h) and text.value=='Autodesk | Options to Resolve Nonvalid Software':found.append(h)
    return True
   u.EnumDesktopWindows(d,cb,0)
   if len(found)==1:
    ok=u.PostMessageW(found[0],0x10,0,0)
    with open(report,'a',encoding='utf-8') as f:f.write(name+' PID='+str(ownpid)+' notice close requested='+str(ok)+'\n')
    stop.wait(3)
  except (OSError,ValueError):pass
 u.CloseDesktop(d)
def run(args,cwd,timeout=150):
 name='CodexJinhai_'+uuid.uuid4().hex[:12]
 desktop=user.CreateDesktopW(name,None,None,0,0x000F01FF,None)
 if not desktop:raise ctypes.WinError(ctypes.get_last_error())
 si=SI();si.cb=ctypes.sizeof(si);si.lpDesktop='WinSta0\\'+name;si.dwFlags=1;si.wShowWindow=0
 pi=PI();cmd=ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
 try:
  if not kernel.CreateProcessW(args[0],cmd,None,None,False,0x00004000,None,str(cwd),ctypes.byref(si),ctypes.byref(pi)):raise ctypes.WinError(ctypes.get_last_error())
  kernel.CloseHandle(pi.hThread)
  print('isolated desktop worker PID',pi.dwProcessId,flush=True)
  stop=threading.Event();threading.Thread(target=monitor,args=(name,cwd,stop),daemon=True).start()
  started=time.monotonic()
  while True:
   status=kernel.WaitForSingleObject(pi.hProcess,1000)
   if status==0:break
   if status!=258:raise ctypes.WinError(ctypes.get_last_error())
   if time.monotonic()-started>timeout:
    kernel.TerminateProcess(pi.hProcess,1);kernel.WaitForSingleObject(pi.hProcess,10000)
    raise TimeoutError('Independent CAD process timed out; only this worker was stopped')
  code=w.DWORD();kernel.GetExitCodeProcess(pi.hProcess,ctypes.byref(code));kernel.CloseHandle(pi.hProcess)
  return code.value
 finally:
  if 'stop' in locals():stop.set()
  user.CloseDesktop(desktop)
