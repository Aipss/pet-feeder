"""ACT05-R1 read-only status, public signature checks and minimal review export."""
import hashlib, json, os, sys, zipfile
from pathlib import Path
from datetime import datetime
from importlib.metadata import version, PackageNotFoundError

CLIENT="ACT05-R1"
POWER="PCB_B_TPS5430"
FIELDS="rev profile boot reset time phase cfg en out pad used fault hard release reviews anomalies routed complete total rail".split()
HELP={
    "MISSING_PERMIT":"缺少 permit.json。先拔离电池 B，执行 python -B bench.py preflight，回传审核包。不要自行创建许可。",
    "INVALID_PERMIT":"许可格式或签名不符。保持 B 拔离，交由工作站核对原件。",
    "BOOT_MISMATCH":"启动标识已变。保持 B 拔离，回传最新预检包，不要复用旧许可。",
    "FIRMWARE_MISMATCH":"固件版本、应用或安装回执不匹配。回传预检结果，勿盲目重刷。",
    "POWER_PROFILE_MISMATCH":"供电配置不匹配。使用原板 R1 客户端及对应许可。",
    "FAULT_LATCHED":"故障或异常复位。保持 B 拔离，保留故障日志，不得重试。",
    "ALREADY_USED":"本次已使用或历史不一致。保留记录，不得重试或删除标记。",
    "ELECTRICAL_REVIEW_REQUIRED":"电气审核尚未完成。回传审核包，保持 B 拔离。",
    "UNSAFE_STATE":"数字关断、通信或配置异常。拔离 B 并保留日志。",
    "NO_DEVICE":"未确认原板状态。检查 COM17 独占及 USB 身份后重新预检。",
    "DEPENDENCY_ERROR":"请在 Windows ESP-IDF PowerShell 核对所列 Python 依赖。",
    "INTEGRITY_ERROR":"包完整性检查失败。请重新解压原始 R1 包。",
    "READY":"仅软件预检就绪，未发送许可、供电或 PWM。等待现场人工授权。"
}

def show(code):
    print(("READY" if code=="READY" else "HOLD "+code)+"  "+HELP[code])

def dependencies():
    print("Python",sys.version.split()[0])
    missing=[]
    for name,majors in (("pyserial",(3,)),("cryptography",None),("esptool",(4,5))):
        try:v=version(name)
        except PackageNotFoundError:v="未安装"
        print(name,v,"（仅烧录需要）" if name=="esptool" else "")
        if name!="esptool" and (v=="未安装" or majors and v.split(".")[0]!="3"):missing.append(name)
    return missing or sys.version_info<(3,10)

def evidence(record):
    return hashlib.sha256(b"ACT05-R1 PCB_B_TPS5430\0"+record).digest()

def validate(ticket,m):
    if not isinstance(ticket,dict) or not {"supply","boot","permit","app","record"}<=ticket.keys():return "INVALID_PERMIT"
    if ticket["supply"]!=POWER:return "POWER_PROFILE_MISMATCH"
    if ticket["app"]!=m["app"]:return "FIRMWARE_MISMATCH"
    try:
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.exceptions import InvalidSignature
    except ImportError:return "DEPENDENCY_ERROR"
    try:
        raw=bytes.fromhex(ticket["permit"])
        record=bytes.fromhex(ticket["record"])
        boot=ticket["boot"]
        if (type(boot)!=int or not 0<boot<2**32 or len(record)!=32 or not 40<=len(raw)<=104
            or raw[:32]!=evidence(record)):return "INVALID_PERMIT"
        pub=serialization.load_der_public_key(bytes.fromhex(m["public_der"]))
        pub.verify(raw[32:],b"ACT04"+boot.to_bytes(4,"little")+bytes.fromhex(m["elf"])+raw[:32],ec.ECDSA(hashes.SHA256()))
    except (ValueError,TypeError,InvalidSignature):return "INVALID_PERMIT"
    return "VALID"

def ticket_at(root,m):
    path=root/"permit.json"
    if not path.is_file():return None,"MISSING_PERMIT"
    try:t=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):return None,"INVALID_PERMIT"
    return t,validate(t,m)

def device_checks(d,state,app,ticket=None):
    errors=[]
    if d["rev"]!=400 or d["profile"]!=3:return ["FIRMWARE_MISMATCH"]
    if d["fault"] or d["hard"] or d["reset"] not in (1,11):errors.append("FAULT_LATCHED")
    n=d["reviews"]
    if (d["used"] or d["complete"] or n<0 or n!=len(list(state.glob("*.used"))) or
        any(not (state/f"{i}.review").exists() or not (state/f"{i}.used").exists() for i in range(n))):
        errors.append("ALREADY_USED")
    if not d["cfg"] or any(d[k] for k in ("phase","en","out","pad","sid","token","routed")) or any(d["total"][1:]):
        errors.append("UNSAFE_STATE")
    path=state/"installed.sha256"
    if not path.is_file() or path.read_text()!=app:errors.append("FIRMWARE_MISMATCH")
    if ticket and d["boot"]!=ticket["boot"]:errors.append("BOOT_MISMATCH")
    return errors

def fetch_status(b,folder):
    import serial
    b.identity(b.BOARD)
    with serial.Serial(None,115200,timeout=.005,write_timeout=.04) as p:
        p.dtr=False
        p.rts=False
        p.port="COM17"
        p.open()
        return b.Link(p,folder).run("status",None)

def preflight(b):
    print("软件包",CLIENT,"供电",POWER,"仅查询状态，保持电池 B 拔离")
    try:m=b.verify()
    except Exception:
        show("INTEGRITY_ERROR")
        return False
    print("文件完整性 OK")
    issues=[]
    if dependencies():issues.append("DEPENDENCY_ERROR")
    t,code=ticket_at(b.ROOT,m)
    print("permit.json", "存在" if (b.ROOT/"permit.json").is_file() else "不存在","签名",code)
    d=None
    legacy=None
    folder=b.ROOT/"logs"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    if sys.platform=="win32" and sys.stdin.isatty():
        b.confirm("B-OUT")
        try:d=fetch_status(b,folder)
        except Exception as exc:
            print("状态读取失败",type(exc).__name__)
            raw=folder/"rx.log"
            if raw.exists():
                import re
                match=re.search(rb"@B status rev=(\d+) profile=(\d+)",raw.read_bytes())
                if match:
                    print("返回 rev/profile",*[int(x) for x in match.groups()])
                    legacy={k.decode():int(v) for k,v in re.findall(
                        rb"\b(rev|profile|boot|reset|fault|used)=(\d+)\b",raw.read_bytes())}
                    print("未兼容状态，仅供核对",legacy)
                    issues.append("FIRMWARE_MISMATCH")
    if d:
        print("固件 rev/profile",d["rev"],d["profile"],"启动",d["boot"],"reset",d["reset"],
              "故障",d["fault"],"hard",d["hard"],"已使用",d["used"],"复核次数",d["reviews"],"rail",d["rail"])
        state=Path(os.environ["LOCALAPPDATA"])/"PetFeeder"/"ACT04"
        issues+=device_checks(d,state,b.APP,t if code=="VALID" else None)
    else:
        if not legacy:
            print("固件、启动、故障和使用状态 UNKNOWN")
            issues.append("NO_DEVICE")
    if code!="VALID":issues.extend([code,"ELECTRICAL_REVIEW_REQUIRED"])
    elif d and d["reviews"] and not d["release"]:issues.append("UNSAFE_STATE")
    print("本次启动许可", "有效" if not issues else "不可用或未确认")
    for issue in dict.fromkeys(issues or ["READY"]):
        if issue=="MISSING_PERMIT":print("HOLD MISSING_PERMIT  尚未签发许可。请回传下方审核包。")
        else:show(issue)
    data=dict(client=CLIENT,supply=POWER,app=b.APP,issues=issues,
              status={k:d[k] for k in FIELDS} if d else legacy)
    dest=folder/"review-request.zip"
    with zipfile.ZipFile(dest,"x",zipfile.ZIP_DEFLATED) as z:
        z.writestr("request.json",json.dumps(data))
    print("只需回传",dest)
    return not issues
