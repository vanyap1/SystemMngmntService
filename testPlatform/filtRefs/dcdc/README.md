# DC-DC converter test (24 V -> 2 x 12 V)

`testApp/` holds a copy of `testPlatform/DCDC_test.py` (unchanged) with the files it needs:
`testStrategy.py` and `instruments/` (SPD1305X PSU, SDL1020X load, SDS802X HD scope, SCPI base).

Run (from `testApp/`): `python3 DCDC_test.py`

- Needs `python3-gpiod` (libgpiod v1 API, `gpiod.find_line`): the script switches the jig relays through
  the GPIO lines `out0` … `out5` of the fixture PC. Without them it stops at start ("cannot find line").
- Instruments (constants at the top of the script): PSU 192.168.1.74, load 192.168.1.72, scope 192.168.1.75.
- The description (`DCDC_test_report.html`, diagram `help/diagrams/DCDCTest.*`) names the same Waveshare
  Modbus RTU IO controller as the filter station; the script itself still uses the GPIO lines.

`DCDC_test_report.html` — setup, schematic, conditions, sequence and limits (no run data yet).
