from pathlib import Path
src=Path("tools/deploy/r3_board.py").read_text()
exec(src[:src.index('import matplotlib')]+src[src.index('source = Path'):src.index('focus=')])
for k,c in components.items():
    ref=attrs[k].get("Designator")
    for num,net,row in nets[k].values():
        if net in ("5V_SERVO","ENA_B","SERVO_PWM","VBAT_B") or ref in ("U3","U8","U9","R12","R19","R20"):
            print(ref,num,net,row)
