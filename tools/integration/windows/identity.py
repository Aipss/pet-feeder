from hashlib import sha256
import re, subprocess
PORT="COM17"
def require(test,msg):
    if not test: raise ValueError(msg)
def serial_matches(value):
    cleaned=re.sub("[:-]","",(value or "").upper())
    return sha256(cleaned.encode()).hexdigest()==BOARD


def identity(binding):
    global BOARD
    BOARD=binding
    from serial.tools import list_ports
    matches=[p for p in list_ports.comports() if p.device.upper()==PORT]
    require(len(matches)==1 and (matches[0].vid,matches[0].pid)==(0x303a,0x1001),
            "expected one Espressif USB Serial/JTAG COM17")
    sn=matches[0].serial_number
    if not serial_matches(sn):
        # Composite USB parents can have colon-separated serials discarded by pySerial.
        cmd=r"""
        $ErrorActionPreference='Stop'
        $p=@(Get-CimInstance Win32_SerialPort -Filter "DeviceID='COM17'")
        if ($p.Count -eq 1) {
            $id=$p[0].PNPDeviceID
        } else {
            $ports=@(Get-PnpDevice -PresentOnly -Class Ports | Where-Object { $_.FriendlyName -match '\(COM17\)$' })
            if ($ports.Count -ne 1) { exit 2 }
            $id=$ports[0].InstanceId
        }
        for ($i=0; $i -lt 4; $i++) {
            if ($id -match '^USB\\VID_303A&PID_1001\\([^\\]+)$') { $Matches[1]; exit 0 }
            $id=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Parent).Data
        }
        exit 3
        """
        out=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],
                           check=True,capture_output=True,text=True,timeout=10)
        require(serial_matches(out.stdout.strip()),"board serial mismatch; do not bypass")
