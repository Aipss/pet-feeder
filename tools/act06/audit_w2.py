"""Read-only structural check of C's offline W2 manifest. Never registers a release."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from registry import BOOT, LIMIT, OFF, check, check_config, layout, sha


def audit(manifest, build):
    meta = json.loads(manifest.read_bytes())
    check(meta == json.loads((build / 'manifest.json').read_bytes()), 'manifest differs')
    check(meta['classification'] == 'OFFLINE_NO_CREDENTIALS' and
          meta['deployment_approved'] is False and meta['dirty'] is False,
          'only clean offline candidates are accepted by this audit')
    profile = meta['profile']
    check(profile in ('CORE', 'FULL') and meta['chip'] == 'esp32s3' and
          meta['app_offset'] == hex(OFF) and meta['actuator'] is False,
          'unexpected W2 profile')
    check(meta['flash'] == dict(flash_mode='dio', flash_freq='80m', flash_size='16MB'),
          'different flash settings')

    def checked(item, name):
        check(item['file'] == name, 'unexpected build path')
        data = (build / name).read_bytes()
        check(len(data) == item['bytes'] and sha(data) == item['sha256'], name + ' differs')
        return data

    config = checked(meta['sdkconfig'], 'sdkconfig')
    check_config(config)
    flags = {s.removeprefix('CONFIG_PETFEEDER_')[:-2] for s in config.decode().splitlines()
             if s.startswith('CONFIG_PETFEEDER_') and s.endswith('=y')}
    expected = set('BOARD_DEPLOY HX_RAW HX_CAL NETWORK TIME_SERVICE ONENET SENSE_IOT SSD1309 UART_ENVIRONMENT'.split())
    if profile == 'FULL':
        expected.add('SENSE_IOT_FULL')
    check(flags == expected and sorted(flags) == meta['flags'], 'different component flags')
    images = meta['images']
    check(set(images) == {'0x0', '0x9000', '0x10000'}, 'unexpected flash slots')
    layout(checked(images['0x9000'], 'partition_table/partition-table.bin'))
    boot = checked(images['0x0'], 'bootloader/bootloader.bin')
    app = checked(images['0x10000'], 'petfeeder.bin')
    check(boot[2:4] == app[2:4] == b'\x02O' and len(boot) <= 0x9000 and
          app[0] == 0xe9 and app[12:14] == b'\x09\x00' and
          256 < len(app) <= LIMIT and LIMIT - len(app) == meta['app_free'] and
          hashlib.sha256(app[:-32]).digest() == app[-32:], 'invalid image or bounds')
    elf = checked(meta['elf'], 'petfeeder.elf')
    check(app[176:208].hex() == sha(elf), 'ELF mismatch')
    symbols = subprocess.check_output(['nm', str(build / 'petfeeder.elf')], timeout=30,
                                      text=True).splitlines()
    names = {s.split()[-1] for s in symbols if s.strip()}
    relevant = {'nvs_flash_init', 'nvs_get_blob', 'nvs_commit', 'nvs_set_blob', 'nvs_erase_key',
                'esp_phy_load_cal_and_init', 'nvs_flash_erase', 'nvs_flash_erase_partition',
                'nvs_erase_all', 'esp_phy_erase_cal_data_in_nvs'}
    return dict(profile=profile, classification=meta['classification'], app_bytes=len(app),
                app_sha256=sha(app), layout_matches=True, boot_identical_to_act04=sha(boot)==BOOT,
                phy_storage=b'CONFIG_ESP_PHY_CALIBRATION_AND_DATA_STORAGE=y' in config.splitlines(),
                symbols_present=sorted(names & relevant), symbols_absent=sorted(relevant - names),
                release_status='UNREGISTERED', allowed_transitions=[])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest', type=Path)
    parser.add_argument('build', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.manifest, args.build), indent=2))
