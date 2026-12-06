"""Manage durable macOS local trial services, without installing login items.

Jobs are bootstrapped into the current GUI launchd domain, independent of an
assistant command session. They last until stop/logout/reboot. All listeners are
loopback-only; no VM, cloud inference, sudo or login-startup configuration.
"""
import argparse,json,os,plistlib,re,subprocess,sys,time
from pathlib import Path
from urllib.request import ProxyHandler,build_opener

ROOT=Path(__file__).resolve().parents[1]
LOGS=ROOT/'data/processed/local-services'
SERVICES={
 'model':dict(label='com.mealplan.local-model',script='serve_local_model.py',port=11435,path='/api/version'),
 'web':dict(label='com.mealplan.local-web',script='start_web.py',port=8501,path='/_stcore/health'),
}


def domain():return f'gui/{os.getuid()}'
def launch(*args):return subprocess.run(['launchctl',*map(str,args)],capture_output=True,text=True)
def service_status(name):
 spec=SERVICES[name];r=launch('print',domain()+'/'+spec['label']);pid=re.search(r'\bpid = (\d+)',r.stdout)
 return dict(loaded=r.returncode==0,pid=int(pid[1]) if pid else None,healthy=health(name))
def health(name):
 spec=SERVICES[name]
 try:
  with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{spec['port']}{spec['path']}",timeout=2) as r:
   body=r.read(4096)
   return r.status==200 and (body.strip()==b'ok' if name=='web' else json.loads(body).get('version')=='0.40.21')
 except (OSError,ValueError):return False

def plist(name):
 spec=SERVICES[name];py=ROOT/'.venv-langgraph/bin/python'
 if not py.is_file():raise ValueError('The project graph environment is missing.')
 arguments=[str(py),str(ROOT/'scripts'/spec['script'])]
 if name=='web':arguments+=['--workflow','langgraph']
 return dict(Label=spec['label'],ProgramArguments=arguments,WorkingDirectory=str(ROOT),
  EnvironmentVariables={'PYTHONUNBUFFERED':'1'},RunAtLoad=True,
  KeepAlive={'SuccessfulExit':False},ThrottleInterval=10,
  StandardOutPath=str(LOGS/(name+'.log')),StandardErrorPath=str(LOGS/(name+'.error.log')))

def start():
 LOGS.mkdir(parents=True,exist_ok=True)
 for name,spec in SERVICES.items():
  status=service_status(name)
  if status['healthy'] and not status['loaded']:
   raise RuntimeError(f'{name} port is already served outside this launcher; existing process was left untouched.')
  if not status['loaded']:
   path=LOGS/(name+'.plist');path.write_bytes(plistlib.dumps(plist(name)))
   r=launch('bootstrap',domain(),path)
   if r.returncode:raise RuntimeError(f'Could not register {name} with launchd: '+r.stderr.strip())
  elif not status['pid']:
   r=launch('kickstart',domain()+'/'+spec['label'])
   if r.returncode:raise RuntimeError('Could not start '+name)
 # Bounded health checks only; model readiness does not force a 5 GB generation.
 for _ in range(60):
  if all(health(n) for n in SERVICES):return
  time.sleep(.25)
 raise RuntimeError('Local services are not healthy. See data/processed/local-services/*.error.log; no plans were changed.')

def stop():
 # Remove ownership first; killing a child alone would trigger KeepAlive.
 for name in ['web','model']:
  spec=SERVICES[name]
  if service_status(name)['loaded']:
   r=launch('bootout',domain()+'/'+spec['label'])
   if r.returncode:raise RuntimeError('Could not stop '+name+': '+r.stderr.strip())


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['start','open','status','stop']);a=p.parse_args()
 if sys.platform!='darwin':raise SystemExit('This durable launcher is macOS-only. Use the foreground server commands on other platforms.')
 if a.action in {'start','open'}:start()
 if a.action=='stop':stop()
 status={name:service_status(name) for name in SERVICES};print(json.dumps(status,indent=2))
 LOGS.mkdir(parents=True,exist_ok=True)
 (LOGS/'status.json').write_text(json.dumps(dict(action=a.action,services=status,login_item_installed=False,cloud_operations=0),indent=2)+'\n')
 if a.action=='open':subprocess.run(['open','http://127.0.0.1:8501'],check=True)


if __name__=='__main__':main()
