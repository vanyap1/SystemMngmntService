"""Instrument drivers used by filter_test.py (copied from the SystemMngmntService test platform).

    siglent_spd1305x.SIGLENT_SPD1305X   power supply      (LAN :5025)
    siglent_sdg1032x.SIGLENT_SDG1032X   generator         (LAN :5025)
    siglent_sds804xhd.SIGLENT_SDS804XHD oscilloscope      (LAN :5025)
    modbus.ModbusRTU                    relay board       (serial, needs pyserial)
"""
import os

FW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fw")


def fw_path(name: str) -> str:
    return os.path.join(FW_DIR, name)
