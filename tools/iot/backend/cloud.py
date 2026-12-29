"""OneNET DMP latest properties. No redirects, writes or response body logging."""
import base64
import getpass
import hmac
import json
import os
import sys
import threading
import time
import warnings
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode, parse_qs

ERRORS = {10001:'PARAMETER',10403:'AUTH',10408:'PRODUCT',10409:'NO_DEVICE',
          10410:'DEVICE',10414:'PROPERTY',10417:'LATEST',10421:'OFFLINE',
          10500:'SERVICE',500:'SERVICE'}

class CloudError(Exception):
    pass

def product_auth(product, key, expiry):
    resource = 'products/'+product
    method, version = 'sha256', '2022-05-01'
    binary = base64.b64decode(key, validate=True)
    if not binary:
        raise ValueError
    message = f'{expiry}\n{method}\n{resource}\n{version}'.encode()
    sig = base64.b64encode(hmac.digest(binary,message,method)).decode()
    return urlencode(dict(version=version,res=resource,et=expiry,method=method,sign=sig))

def config():
    product, device, auth = (os.getenv('ONENET_'+k,'').strip() for k in
                             ('PRODUCT_ID','DEVICE_NAME','AUTHORIZATION'))
    if not all((product,device,auth)):
        raise CloudError('CONFIG')
    try:
        params = parse_qs(auth,strict_parsing=True)
        if (params.get('version')!=['2022-05-01'] or not params.get('sign')
                or not params.get('method') or not auth.isascii()
                or any(len(v)!=1 for v in params.values())
                or any(ord(c)<33 for c in auth)):
            raise ValueError
        if int(params['et'][0])<=time.time():
            raise CloudError('EXPIRED')
        if params.get('res')!=['products/'+product]:
            raise CloudError('SCOPE')
    except (KeyError,ValueError):
        raise CloudError('AUTH_FORMAT') from None
    return urlencode(dict(product_id=product,device_name=device)),auth

def unpack(status,payload):
    if status!=200:
        raise CloudError({400:'PARAMETER',401:'AUTH',403:'FORBIDDEN',
                          429:'RATE_LIMIT',408:'TIMEOUT',504:'TIMEOUT'}.get(status,'SERVICE'))
    if not isinstance(payload,dict) or type(payload.get('code')) is not int:
        raise CloudError('FORMAT')
    if payload['code']:
        raise CloudError(ERRORS.get(payload['code'],'CLOUD'))
    rows=payload.get('data')
    if isinstance(rows,dict):
        rows=rows.get('list')
    if not isinstance(rows,list) or not all(isinstance(x,dict) for x in rows):
        raise CloudError('FORMAT')
    return rows

def fetch():
    args,auth=config()
    conn=HTTPSConnection('iot-api.heclouds.com',timeout=5)
    try:
        conn.request('GET','/thingmodel/query-device-property?'+args,
                     headers={'Authorization':auth})
        response=conn.getresponse()
        if response.status!=200:
            return unpack(response.status,None)
        body=response.read(262145)
        if len(body)>262144:
            raise CloudError('FORMAT')
        return unpack(200,json.loads(body))
    except TimeoutError:
        raise CloudError('TIMEOUT') from None
    except (OSError,HTTPException):
        raise CloudError('NETWORK') from None
    except ValueError:
        raise CloudError('FORMAT') from None
    finally:
        conn.close()

class Cache:
    def __init__(self):
        self.lock=threading.Lock()
        self.until=0

    def read(self):
        with self.lock:
            if time.monotonic()>=self.until:
                self.error=None
                try:
                    self.rows=fetch()
                except CloudError as e:
                    self.error=str(e)
                self.until=time.monotonic()+(30 if self.error=='RATE_LIMIT' else 5)
            if self.error:
                raise CloudError(self.error)
            return self.rows

query=Cache().read

def prompt():
    if not sys.stdin.isatty():
        raise SystemExit('Interactive terminal required')
    warnings.simplefilter('error', getpass.GetPassWarning)
    try:
        def read(label):
            return getpass.getpass(label+' (hidden): ').strip()
        product=read('Product ID')
        device=read('Device name')
        auth=read('Product authorization or product AccessKey')
        if not auth.startswith('version='):
            auth=product_auth(product,auth,int(time.time())+3600)
        os.environ.update(ONENET_PRODUCT_ID=product,ONENET_DEVICE_NAME=device,
                          ONENET_AUTHORIZATION=auth)
        config()
    except (ValueError,CloudError,getpass.GetPassWarning):
        raise SystemExit('Invalid or expired product credentials, or hidden input unavailable') from None
