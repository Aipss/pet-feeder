"""Linux candidate only. Never accept secrets on the command line."""
import argparse, getpass, hashlib, os, re, ssl, subprocess, sys, tempfile, time, warnings
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/onenet'))
from configure_token import PRODUCT, DEVICE, device_token

COMP = ROOT/'firmware/petfeeder/components'
WIFI = COMP/'network/wifi_credentials.private.hpp'
CLOUD = COMP/'onenet/onenet_credentials.private.hpp'
CA = ROOT/'certificate.pem'
PIN = '7de9bc4c1aed01344667645678d449741210b17049489838bf637953b3e90117'

def require(condition, label):
    if not condition:
        raise SystemExit('HOLD: '+label)

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()

def sample(path):
    return path.with_name(path.name.replace('.private.', '.example.')).read_text()

def assignment(data, name):
    values = re.findall(r'^inline constexpr char '+name+r'\[\] = "([^"\n]*)";$', data, re.M)
    require(len(values)==1, 'header format')
    return values[0]

def check_env():
    require((ROOT/'.git').is_file() and git('branch','--show-current')=='task-c/sense-iot',
            'dedicated linked worktree required')
    check_files()

def check_files():
    for p in (WIFI,CLOUD,CA):
        name = str(p.relative_to(ROOT))
        require(p.resolve()==p and not git('ls-files','--',name)
                and git('check-ignore','--',name)==name, 'unsafe or tracked path')
    require(CA.read_text().count('BEGIN CERTIFICATE')==1 and
            hashlib.sha256(ssl.PEM_cert_to_DER_cert(CA.read_text())).hexdigest()==PIN,'CA fingerprint')
    subprocess.run(['openssl','x509','-in',str(CA),'-noout','-checkend','604800'],check=True)
    for data in [sample(CLOUD)] + ([CLOUD.read_text()] if CLOUD.exists() else []):
        require(assignment(data,'onenet_product')==PRODUCT and assignment(data,'onenet_device')==DEVICE
                and assignment(data,'onenet_host')==assignment(sample(CLOUD),'onenet_host'),'binding')
    print('PASS candidate, Git exclusions, pinned CA, baseline product/device/host')

def valid(ssid, password):
    require(1<=len(ssid)<=32 and b'\0' not in ssid,'SSID length/encoding')
    require(re.fullmatch(rb'[ -~]{8,63}|[a-fA-F0-9]{64}',password),'Wi-Fi password format')

def render(ssid, password, token):
    valid(ssid,password)
    wifi = sample(WIFI)
    for name, val in [('wifi_ssid',ssid),('wifi_password',password)]:
        escaped = ''.join('\\%03o'%b for b in val)
        wifi = wifi.replace(name+'[] = "";',name+'[] = "'+escaped+'";')
    cloud = sample(CLOUD).replace('onenet_token[] = "";','onenet_token[] = "'+token+'";')
    return wifi,cloud

def validate(wifi,cloud):
    def decode(name):
        raw=assignment(wifi,name)
        require(re.fullmatch(r'(?:\\[0-3][0-7]{2})+',raw),'Wi-Fi header')
        return bytes(int(raw[i+1:i+4],8) for i in range(0,len(raw),4))
    token=assignment(cloud,'onenet_token')
    require(render(decode('wifi_ssid'),decode('wifi_password'),token)==(wifi,cloud),'unexpected header')
    info=parse_qs(token,strict_parsing=True)
    require(info.get('res')==[f'products/{PRODUCT}/devices/{DEVICE}'] and
            info.get('method')==['sha256'] and info.get('version')==['2018-10-31']
            and re.fullmatch(r'[A-Za-z0-9+/]{43}=',info['sign'][0]),'device scope')
    expiry=int(info['et'][0])
    require(600 < expiry-time.time() <= 604800,'clock or expiry')
    return expiry

def store(p, data):
    with tempfile.NamedTemporaryFile(mode='w', dir=p.parent,delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            tmp.replace(p)
        finally:
            tmp.unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args()
    check_env()
    if args.preflight:
        return
    if not args.check:
        require(sys.stdin.isatty(),'local TTY required')
        warnings.simplefilter('error',getpass.GetPassWarning)
        if WIFI.exists() or CLOUD.exists():
            require(input('Replace candidate credentials? Type REPLACE: ')=='REPLACE','cancelled')
        ssid=getpass.getpass('Wi-Fi SSID (hidden): ').encode()
        password=getpass.getpass('Wi-Fi password (hidden): ').encode()
        valid(ssid,password)
        key=getpass.getpass('OneNET DEVICE key (hidden): ').strip()
        wifi,cloud=render(ssid,password,device_token(key,PRODUCT,DEVICE,int(time.time())+604800))
        validate(wifi,cloud)
        store(WIFI,wifi)
        store(CLOUD,cloud)
    for path in WIFI,CLOUD:
        require(path.is_file() and path.stat().st_mode & 0o077 == 0,'missing or non-private header')
    print('Local format OK. Device expiry UTC', time.strftime('%FT%TZ', time.gmtime(
          validate(WIFI.read_text(),CLOUD.read_text()))))

if __name__=='__main__':
    try:
        main()
    except (Exception,KeyboardInterrupt):
        sys.exit('HOLD: check candidate, input format, clock and file permissions')
