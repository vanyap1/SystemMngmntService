"""Instrument drivers used by DCDC_test.py (copied from the SystemMngmntService test platform).

    siglent_spd1305x.SIGLENT_SPD1305X     power supply      (LAN :5025)
    siglent_sdl1020x.SIGLENT_SDL1020X     electronic load   (LAN :5025)
    siglent_sds802xhd.SIGLENT_SDS802XHD   oscilloscope      (LAN :5025)
"""
import os

FW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fw")


def fw_path(name: str) -> str:
    return os.path.join(FW_DIR, name)
