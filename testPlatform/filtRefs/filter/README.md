# Passive DC filter test — standalone package

Runs the filter test from a console without the web panel.

## Requirements
- Python 3.11+, `pip install pyserial`
- Network access to the instruments and a serial port for the relay board.

## Fixture constants (top of `filter_test.py`)
| Item | Default |
|---|---|
| PSU Siglent SPD1305X | 192.168.1.74 |
| Generator Siglent SDG1032X | 192.168.1.73 |
| Scope Siglent SDS804X HD | 192.168.1.75 (CH1 = side A, CH2 = side B; env `FILTER_CH_A` / `FILTER_CH_B`) |
| Relay board (Modbus RTU) | /dev/ttyUSB0, 9600, unit 1 |

Edit the addresses / port in `filter_test.py` for another bench. The relay coils are in the `REL` dict.

## Run
    python3 filter_test.py --sn SN001      # one full run (~2 min), results on the console
    python3 filter_test.py --sn GOLDEN     # learn a new reference into data/filter_golden.json
    python3 make_report.py                 # SVG charts of the newest run in data/<prefix>_charts/

Each run writes CSV files (`data/filter_<sn>_<time>_{ramp,pulse_fwd,pulse_rev,sweep_fwd,sweep_rev}.csv`).
`data/filter_golden.json` belongs to the reference filter of the original fixture; with another unit run
`--sn GOLDEN` on a known-good filter first.

## Safety
The script closes the relays and discharges the filter at the end (also after a failure or Ctrl+C).
The maximum test voltage is 12 V (SMBJ15A protection on the fixture).

See `filter_test_report.html` for the conditions, results and schematic of a reference run.
