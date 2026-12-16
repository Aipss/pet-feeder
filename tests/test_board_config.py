import pathlib
import subprocess
import sys
import tempfile
import unittest

COMPILER, BOARD_DIR = sys.argv[1:]
sys.argv[1:] = []

FORBIDDEN = (
    "BOARD_PERIPHERALS_ALLOWED", "BOARD_ACTUATION_ALLOWED", "PERIPHERAL_I2C",
    "OLED", "SHT40", "HX711", "HX711_CONSOLE", "SERVO", "SERVO_CONSOLE",
    "DISPENSE", "FEEDING", "ONENET_REMOTE", "BAT_ADC_A", "BAT_ADC_B",
)
OLED_CONFIG = (
    "PETFEEDER_SSD1309", "PETFEEDER_BOARD_CARRIER_V14",
    "SCCB_HARDWARE_I2C_DRIVER_NEW", "SCCB_HARDWARE_I2C_PORT1",
)


def compile_board(*options):
    with tempfile.TemporaryDirectory() as config_dir:
        pathlib.Path(config_dir, "sdkconfig.h").write_text("", encoding="ascii")
        return subprocess.run(
            [COMPILER, "-std=c++17", "-fsyntax-only", "-DESP_PLATFORM",
             "-I", BOARD_DIR, "-I", config_dir,
             *(f"-DCONFIG_{option}=1" for option in options), "-x", "c++", "-"],
            input='#include "board.hpp"\n', text=True, capture_output=True, timeout=5,
        )


class BoardConfigTest(unittest.TestCase):
    def test_ssd1309_is_a_narrow_allowance(self):
        result = compile_board(*OLED_CONFIG)
        self.assertEqual(result.returncode, 0, result.stderr)
        for omitted in OLED_CONFIG[1:]:
            with self.subTest(omitted=omitted):
                result = compile_board(*(option for option in OLED_CONFIG if option != omitted))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("H02 SSD1309 requires", result.stderr)
        result = compile_board(*OLED_CONFIG, "PETFEEDER_BOARD_HISTORICAL")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("H02 SSD1309 requires", result.stderr)

    def test_h01_forbidden_flags_with_and_without_oled(self):
        for oled in ((), OLED_CONFIG):
            for flag in FORBIDDEN:
                with self.subTest(oled=bool(oled), flag=flag):
                    result = compile_board(*oled, f"PETFEEDER_{flag}")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("H01: peripheral and actuation features", result.stderr)


if __name__ == "__main__":
    unittest.main()
