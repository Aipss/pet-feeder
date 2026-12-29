from pathlib import Path

base = Path(__file__).resolve().parents[1]
r = (base/"components/servo/usb_r2.cpp").read_text()
assert r.count("usb_serial_jtag_read_bytes(") == r.count("usb_serial_jtag_driver_install(") == 1
assert r.count("usb_serial_jtag_write_bytes(") == 1
assert "usb_serial_jtag_ll_" not in r
assert "CONFIG_PETFEEDER_USB_DEBUG" in r and "!CONFIG_ESP_CONSOLE_SECONDARY_NONE" in r
assert all("CONFIG_PETFEEDER_"+k in r for k in ("SERVO","DISPENSE","FEEDING","NETWORK","ONENET"))
w = (base/"components/hx711/weighing_task.cpp").read_text()
s = w.split("#if CONFIG_PF_R2_USB\n    bench::usb::Weight")[1].split("#else")[0]
assert "take_weight" in s and "execute(Command::parse" in s and "read_rxfifo" not in s
assert 'nvs_namespace[] = "hx_deploy_f"' in w
assert "GPIO_MODE_OUTPUT" not in r and "cfg.pin_bit_mask = BIT64(sense);\n    cfg.mode = GPIO_MODE_INPUT;" in r
assert "usb_serial_jtag_write_bytes" not in r.split("void dispatch")[1]
assert "xQueueSend(handle,&item,0)" in r
assert "GPIO_OUT_W1TS_REG" in r.split("if constexpr (!dry)")[1].split("return true;")[0]
print("PASS R2 single owner, TX isolation, offline guard and GPIO2 interlock")
