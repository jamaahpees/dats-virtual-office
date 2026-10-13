"""Call a fixed 9router combo through the existing pinned CT105 bridge."""
import importlib.util
import json
import shlex
import socket
import sys
from pathlib import Path

BASE = 'https://ct101-router9.tail5b81a0.ts.net/v1'
COMBOS = {'dashboard-low', 'dashboard-medium', 'dashboard-high', 'dashboard-ceo-oracle'}
REMOTE = r'''
import contextlib,io,json,logging,signal,socket,sys,urllib.error,urllib.request
logging.disable(logging.CRITICAL)
def fail(code):
 print(json.dumps({'error':'Permintaan model gagal.','code':code}))
 sys.exit(1)
def expired(*_): raise TimeoutError('Inference deadline exceeded')
signal.signal(signal.SIGALRM,expired)
signal.alarm(80)
try:
 payload=json.load(sys.stdin)
 with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
  from dotenv import load_dotenv
  load_dotenv('/root/.hermes/.env',override=False)
  from hermes_cli.config import load_config_readonly
  from hermes_cli.runtime_provider import resolve_runtime_provider
  cfg=load_config_readonly();runtime=resolve_runtime_provider(requested=cfg.get('model',{}).get('provider'),target_model=cfg.get('model',{}).get('default',''))
 base=runtime.get('base_url','').rstrip('/');key=runtime.get('api_key','')
 if base!=payload['base'] or not key: fail('adapter')
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs): return None
 body={'model':payload['combo'],'messages':[{'role':'system','content':payload['system']},{'role':'user','content':payload['prompt']}],'stream':False,'max_tokens':900}
 req=urllib.request.Request(base+'/chat/completions',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json'},method='POST')
 with urllib.request.build_opener(NoRedirect).open(req,timeout=70) as response:
  raw=response.read(1048577)
  if len(raw)>1048576: fail('invalid_response')
  data=json.loads(raw)
 if not isinstance(data,dict): fail('invalid_response')
 choices=data.get('choices')
 if not isinstance(choices,list) or not choices or not isinstance(choices[0],dict): fail('empty_response')
 message=choices[0].get('message')
 if not isinstance(message,dict): fail('invalid_response')
 content=message.get('content')
 if isinstance(content,list): content=''.join(x['text'] for x in content if isinstance(x,dict) and isinstance(x.get('text'),str))
 if not isinstance(content,str) or not content.strip(): fail('empty_response')
 if len(content)>12000: fail('invalid_response')
 print(json.dumps({'reply':content,'model':str(data.get('model') or '')[:160],'combo':payload['combo']},ensure_ascii=False))
except urllib.error.HTTPError as exc:
 fail('rate_limit' if exc.code==429 else 'timeout' if exc.code==504 else 'unavailable' if exc.code in (502,503) else 'upstream')
except (TimeoutError,socket.timeout):
 fail('timeout')
except urllib.error.URLError as exc:
 fail('timeout' if isinstance(exc.reason,(TimeoutError,socket.timeout)) else 'upstream')
except (ValueError,TypeError,KeyError):
 fail('invalid_response')
except Exception:
 fail('adapter')
finally:
 signal.alarm(0)
'''


def main():
    raw = sys.stdin.read(64001)
    if len(raw) > 64000:
        raise ValueError('Request too large')
    payload = json.loads(raw)
    if not isinstance(payload, dict) or set(payload) != {'combo', 'prompt', 'system', 'base'}:
        raise ValueError('Invalid request')
    if not isinstance(payload['combo'], str) or payload['combo'] not in COMBOS or payload['base'] != BASE:
        raise ValueError('Unknown router target')
    if not isinstance(payload['prompt'], str) or len(payload['prompt']) > 4000 or not payload['prompt'].strip():
        raise ValueError('Invalid prompt')
    if not isinstance(payload['system'], str) or not payload['system'].strip() or len(payload['system']) > 24000:
        raise ValueError('Invalid system')
    spec = importlib.util.spec_from_file_location('bridge', Path(__file__).with_name('hermes-ssh.py'))
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    client, _ = bridge.connect()
    try:
        command = 'cd /usr/local/lib/hermes-agent && /usr/local/lib/hermes-agent/venv/bin/python -c ' + shlex.quote(REMOTE)
        stdin, stdout, _ = client.exec_command(command, timeout=90)
        stdin.write(json.dumps(payload)); stdin.flush(); stdin.channel.shutdown_write()
        raw = stdout.read(1048577)
        if len(raw) > 1048576:
            raise ValueError('Response too large')
        output = json.loads(raw.decode('utf-8'))
        if not isinstance(output, dict):
            raise ValueError('Invalid response')
        exit_status = stdout.channel.recv_exit_status()
        if exit_status or 'error' in output:
            allowed = {'timeout', 'rate_limit', 'unavailable', 'empty_response', 'invalid_response', 'adapter', 'upstream'}
            code = output.get('code')
            print(json.dumps({'error': 'Permintaan model gagal.', 'code': code if isinstance(code, str) and code in allowed else 'upstream'}))
            return 1
        if (set(output) != {'reply', 'model', 'combo'} or output['combo'] != payload['combo']
                or not isinstance(output['reply'], str) or not output['reply'].strip() or len(output['reply']) > 12000
                or not isinstance(output['model'], str) or len(output['model']) > 160):
            raise ValueError('Invalid response')
        print(json.dumps(output, ensure_ascii=False))
        return 0
    finally:
        client.close()


if __name__ == '__main__':
    try:
        result = main()
    except (TimeoutError, socket.timeout):
        print(json.dumps({'error': 'Batas waktu koneksi model tercapai.', 'code': 'timeout'}))
        result = 1
    except Exception:
        print(json.dumps({'error': 'Koneksi model 9router gagal. Periksa CT105/CT101.', 'code': 'adapter'}))
        result = 1
    sys.exit(result)
