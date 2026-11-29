"""Driver for the Controllino MEGA firmware "Modbus controller" (ATmega2560 + W5100, FW 1.00) — CONTROLLINO_MEGA.

16 relays, 24 digital outputs (PWM), 16 analog + 5 digital inputs, 10 AUX pins with counters, RTC, I²C / SPI
mailboxes, an RS485 Modbus master / gateway and a built-in ladder PLC. The driver speaks the controller's own
register map (firmware docs/USER_GUIDE.md, section 3) over the generic Modbus master of ``instruments/modbus.py``:

    from instruments.controllino_mega import CONTROLLINO_MEGA

    ctl = CONTROLLINO_MEGA("192.168.1.200")        # Modbus TCP :502, unit 255 = the controller itself
    ctl.setRelay(3, True)                          # R3 on
    print(ctl.getVoltage(0), ctl.getInput("IN0"))
    ctl.relaysOff()                                # use it in finalize

    ctl = CONTROLLINO_MEGA.rtu("/dev/ttyUSB0", 115200, unit=1)   # RS485 in slave mode (HR 1023 = 1)

The controller answers a few seconds after power-up. Switching functions (relays, outputs, PWM, AUX levels, PLC
markers) act on real hardware at once; the read functions never change anything. ``reboot()`` and the network /
RS485 settings are not wrapped on purpose — a wrong value cuts the link. Use ``ctl.mb`` (the underlying
``ModbusMaster``) for everything the driver does not cover; ``ctl.mb.readHolding(0, 10, unit=7)`` reaches a device
on the controller's RS485 bus through the gateway (see ``gwRead`` / ``gwWrite``).
"""
import datetime
import time
from typing import Dict, List, Optional, Sequence, Union

if __package__ in (None, ""):                            # run as a script: python3 instruments/<driver>.py
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from instruments.modbus import ModbusMaster, ModbusRTU, ModbusTCP, ModbusError

RELAYS, OUTPUTS, ANALOG, AUX_PINS, PLC_MARKERS, PLC_TIMERS, PLC_COUNTERS = 16, 24, 16, 10, 64, 16, 16
BUS_MAX_BYTES = 32
INPUT_NAMES = [f"A{i}" for i in range(16)] + ["I16", "I17", "I18", "IN0", "IN1"]        # discrete input 0..20
AUX_MODES = {"off": 0, "input": 1, "pullup": 2, "output": 3, "rise": 4, "fall": 5, "change": 6}
BUS_STATUS = {3: "NACK on the address", 4: "NACK on data", 5: "bus error / timeout", 6: "invalid parameters",
              7: "bus disabled or CS pin not in Output mode"}
CMD_SAVE, CMD_REBOOT, CMD_DEFAULTS, CMD_RELOAD = 1, 2, 3, 4


class ControllinoError(ModbusError):
    """The controller refused or failed an operation (bus status, invalid time …)."""


class CONTROLLINO_MEGA:
    DEFAULT_HOST = "192.168.1.200"
    LOCAL_UNIT = 255                                    # Modbus TCP unit id of the controller's own register map

    def __init__(self, host: Optional[str] = None, port: int = 502, unit: int = LOCAL_UNIT, timeout: float = 1.0,
                 retries: int = 1, master: Optional[ModbusMaster] = None) -> None:
        self.mb = master or ModbusTCP(host or self.DEFAULT_HOST, port, unit=unit, timeout=timeout, retries=retries)

    @classmethod
    def rtu(cls, port: str = "/dev/ttyUSB0", baud: int = 115200, unit: int = 1, timeout: float = 0.5,
            retries: int = 1, **serial) -> "CONTROLLINO_MEGA":
        """Controller in RS485 slave mode (HR 1023 = 1): ``unit`` = its slave address (HR 1022), default 1."""
        return cls(master=ModbusRTU(port, baud, unit=unit, timeout=timeout, retries=retries, **serial))

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.mb.close()

    def __repr__(self) -> str:
        return f"CONTROLLINO_MEGA({self.mb!r})"

    # ── checks ─────────────────────────────────────────────

    @staticmethod
    def _ch(n: int, count: int, what: str) -> int:
        n = int(n)
        if not 0 <= n < count:
            raise ValueError(f"{what} {n}: 0..{count - 1}")
        return n

    @staticmethod
    def _bytes(data: Union[bytes, bytearray, Sequence[int]]) -> List[int]:
        out = list(data)
        if len(out) > BUS_MAX_BYTES or any(not 0 <= b <= 255 for b in out):
            raise ValueError(f"at most {BUS_MAX_BYTES} bytes, each 0..255")
        return out

    def _bits(self, base: int, count: int) -> List[bool]:
        return [bool(b) for b in self.mb.readCoils(base, count)]

    # ── System ─────────────────────────────────────────────

    def getVersion(self) -> str:
        """Firmware version, e.g. "1.00"."""
        v = self.mb.readInput(300)[0]
        return f"{v >> 8}.{v & 255:02d}"

    def getUptime(self) -> int:
        """Seconds since the controller started."""
        hi, lo = self.mb.readInput(301, 2)
        return hi << 16 | lo

    def getFreeRam(self) -> int:
        """Free RAM of the ATmega2560, bytes."""
        return self.mb.readInput(303)[0]

    def isOverload(self) -> bool:
        """True while the output drivers report an overload (/OVL low)."""
        return bool(self.mb.readDiscrete(200)[0])

    def isTimeValid(self) -> bool:
        """True when the RTC holds a valid time (battery / oscillator ok)."""
        return bool(self.mb.readDiscrete(201)[0])

    def getInfo(self) -> Dict[str, object]:
        """Version, uptime, free RAM and the status flags in one dict."""
        flags = self.mb.readDiscrete(200, 3)
        return {"version": self.getVersion(), "uptime": self.getUptime(), "free_ram": self.getFreeRam(),
                "overload": bool(flags[0]), "time_valid": bool(flags[1]), "i2c_enabled": bool(flags[2])}

    def getConfig(self) -> Dict[str, object]:
        """The settings of the controller (read only): network, RS485, analog scale, I²C, ports."""
        r = self.mb.readHolding(1000, 44)
        quad = lambda a: ".".join(str(x) for x in r[a:a + 4])
        return {"ip": quad(0), "mask": quad(4), "gateway": quad(8), "dns": quad(12),
                "mac": ":".join(f"{x:02X}" for x in r[16:22]), "slave_unit": r[22],
                "rs485_mode": ("master", "slave", "off")[r[23]] if r[23] < 3 else r[23], "baud": r[24] * 100,
                "format": ("8N1", "8E1", "8O1", "8N2")[r[25]] if r[25] < 4 else r[25], "rs485_timeout_ms": r[26],
                "full_scale_mv": r[27], "i2c_enabled": bool(r[28]), "i2c_khz": r[29],
                "ports": {"http": r[40], "modbus": r[41], "scpi": r[42]},
                "lan": ("modbus", "scpi", "both")[r[43]] if r[43] < 3 else r[43]}

    def save(self) -> None:
        """Store the current settings in the EEPROM (changes made over Modbus live in RAM until then)."""
        self.mb.writeRegister(900, CMD_SAVE)

    def reload(self) -> None:
        """Read the settings from the EEPROM again (drops unsaved changes)."""
        self.mb.writeRegister(900, CMD_RELOAD)

    def loadDefaults(self) -> None:
        """Factory settings in RAM (not saved until ``save()``; network settings need a reboot to apply)."""
        self.mb.writeRegister(900, CMD_DEFAULTS)

    # ── Real time clock ────────────────────────────────────

    def getTime(self) -> Optional[datetime.datetime]:
        """RTC time, or None when the RTC has no valid time."""
        if not self.isTimeValid():
            return None
        y, mo, d, h, mi, s, _ = self.mb.readInput(400, 7)
        try:
            return datetime.datetime(y, mo, d, h, mi, s)
        except ValueError:
            return None

    def setTime(self, when: Optional[datetime.datetime] = None) -> None:
        """Set the RTC (default: this computer's time) and wait until it reads back."""
        when = when or datetime.datetime.now()
        self.mb.writeRegisters(400, [when.year, when.month, when.day, when.hour, when.minute, when.second])
        self.mb.writeRegister(406, 1)
        if self.getTime() is None:
            raise ControllinoError("the controller did not accept the time")

    # ── Relays R0..R15 ─────────────────────────────────────

    def setRelay(self, n: int, on: bool) -> None:
        """Relay R<n> on / off."""
        self.mb.writeCoil(self._ch(n, RELAYS, "relay"), 1 if on else 0)

    def getRelay(self, n: int) -> bool:
        """State of relay R<n>."""
        return bool(self.mb.readCoils(self._ch(n, RELAYS, "relay"))[0])

    def getRelays(self) -> List[bool]:
        """All 16 relays."""
        return self._bits(0, RELAYS)

    def setRelays(self, mask: int) -> None:
        """All relays from a bit mask (bit 0 = R0). The relays switch one after another."""
        if not 0 <= int(mask) <= 0xFFFF:
            raise ValueError("mask 0..0xFFFF")
        self.mb.writeCoils(0, [(int(mask) >> i) & 1 for i in range(RELAYS)])

    def relaysOff(self) -> None:
        """All relays off (use it in finalize)."""
        self.setRelays(0)

    # ── Digital outputs D0..D23 ────────────────────────────

    def setOutput(self, n: int, on: bool) -> None:
        """Output D<n> on / off (also stops its PWM)."""
        self.mb.writeCoil(100 + self._ch(n, OUTPUTS, "output"), 1 if on else 0)

    def getOutput(self, n: int) -> bool:
        """State of output D<n> (on also while it runs PWM)."""
        return bool(self.mb.readCoils(100 + self._ch(n, OUTPUTS, "output"))[0])

    def setPwm(self, n: int, value: int) -> None:
        """Output D<n> level 0..255 (0 off, 255 on, between = PWM). D12, D13, D17..D23 have no PWM: >= 128 is on."""
        value = int(value)
        if not 0 <= value <= 255:
            raise ValueError("PWM value 0..255")
        self.mb.writeRegister(self._ch(n, OUTPUTS, "output"), value)

    def getPwm(self, n: int) -> int:
        """Level 0..255 of output D<n>."""
        return self.mb.readHolding(self._ch(n, OUTPUTS, "output"))[0]

    def outputsOff(self) -> None:
        """All 24 outputs D0..D23 off (use it in finalize)."""
        self.mb.writeCoils(100, [0] * OUTPUTS)

    # ── Inputs ─────────────────────────────────────────────

    @staticmethod
    def _input_index(name: Union[str, int]) -> int:
        if isinstance(name, int):
            if not 0 <= name < len(INPUT_NAMES):
                raise ValueError(f"input {name}: 0..{len(INPUT_NAMES) - 1}")
            return name
        key = str(name).strip().upper()
        if key not in INPUT_NAMES:
            raise ValueError(f"unknown input {name!r}: A0..A15, I16..I18, IN0, IN1")
        return INPUT_NAMES.index(key)

    def getInput(self, name: Union[str, int]) -> bool:
        """Digital level of an input: "A0".."A15" (analog inputs as digital), "I16".."I18", "IN0", "IN1"."""
        return bool(self.mb.readDiscrete(self._input_index(name))[0])

    def getInputs(self) -> Dict[str, bool]:
        """All 21 digital inputs by name."""
        return dict(zip(INPUT_NAMES, (bool(b) for b in self.mb.readDiscrete(0, len(INPUT_NAMES)))))

    # ── Analog inputs A0..A15 ──────────────────────────────

    def getAdc(self, n: int) -> int:
        """Raw ADC value 0..1023 of A<n>."""
        return self.mb.readInput(self._ch(n, ANALOG, "analog input"))[0]

    def getMillivolts(self, n: int) -> int:
        """Voltage of A<n> in mV (scaled with the full scale, see ``setFullScale``)."""
        return self.mb.readInput(100 + self._ch(n, ANALOG, "analog input"))[0]

    def getVoltage(self, n: int) -> float:
        """Voltage of A<n>, V."""
        return self.getMillivolts(n) / 1000.0

    def getVoltages(self) -> List[float]:
        """All 16 analog inputs, V, in one request."""
        return [mv / 1000.0 for mv in self.mb.readInput(100, ANALOG)]

    def getFullScale(self) -> int:
        """Full scale of the analog inputs, mV at ADC = 1023 (24 V version 30700, 12 V version 15300)."""
        return self.mb.readHolding(1027)[0]

    def setFullScale(self, millivolts: int) -> None:
        """Full scale in mV (RAM; ``save()`` keeps it). Calibrate: scale = current * measured / displayed."""
        if not 1 <= int(millivolts) <= 65535:
            raise ValueError("full scale 1..65535 mV")
        self.mb.writeRegister(1027, int(millivolts))

    # ── AUX pins (connector under the cover) ───────────────

    def setAuxMode(self, i: int, mode: Union[str, int]) -> None:
        """AUX<i> mode: "off", "input", "pullup", "output", "rise" / "fall" / "change" (pulse counter) or 0..6."""
        code = AUX_MODES.get(str(mode).lower()) if isinstance(mode, str) else int(mode)
        if code is None or not 0 <= code <= 6:
            raise ValueError(f"AUX mode {mode!r}: {', '.join(AUX_MODES)} or 0..6")
        self.mb.writeRegister(100 + self._ch(i, AUX_PINS, "AUX pin"), code)

    def getAuxMode(self, i: int) -> int:
        """Mode code 0..6 of AUX<i> (0 off, 1 input, 2 pull-up, 3 output, 4 rise, 5 fall, 6 change)."""
        return self.mb.readHolding(100 + self._ch(i, AUX_PINS, "AUX pin"))[0]

    def setAux(self, i: int, level: bool) -> None:
        """Level of AUX<i> (the pin must be in "output" mode)."""
        self.mb.writeCoil(200 + self._ch(i, AUX_PINS, "AUX pin"), 1 if level else 0)

    def getAux(self, i: int) -> bool:
        """Level on AUX<i>."""
        return bool(self.mb.readDiscrete(100 + self._ch(i, AUX_PINS, "AUX pin"))[0])

    def getCounter(self, i: int) -> int:
        """32-bit pulse counter of AUX<i> (mode "rise" / "fall" / "change")."""
        hi, lo = self.mb.readInput(200 + 2 * self._ch(i, AUX_PINS, "AUX pin"), 2)
        return hi << 16 | lo

    def getCounters(self) -> List[int]:
        """The counters of AUX0..AUX9."""
        r = self.mb.readInput(200, 2 * AUX_PINS)
        return [r[2 * i] << 16 | r[2 * i + 1] for i in range(AUX_PINS)]

    def resetCounters(self, mask: int = 0x3FF) -> None:
        """Zero the counters of the AUX pins in the bit mask (default all, bit i = AUX<i>)."""
        self.mb.writeRegister(110, int(mask) & 0x3FF)

    def getEdge(self, i: int) -> bool:
        """Edge flag of AUX<i>: an edge was seen since ``clearEdge``."""
        return bool(self.mb.readCoils(300 + self._ch(i, AUX_PINS, "AUX pin"))[0])

    def clearEdge(self, i: int) -> None:
        """Clear the edge flag of AUX<i>."""
        self.mb.writeCoil(300 + self._ch(i, AUX_PINS, "AUX pin"), 0)

    # ── I²C and SPI mailboxes ──────────────────────────────

    def _mailbox(self, cmd_addr: int, command: int, what: str) -> None:
        self.mb.writeRegister(cmd_addr, command)
        deadline = time.monotonic() + 1.0
        while True:
            status = self.mb.readHolding(cmd_addr)[0]
            if status not in (0, 1) or time.monotonic() > deadline:
                break
            time.sleep(0.02)
        if status != 2:
            raise ControllinoError(f"{what}: {BUS_STATUS.get(status, f'status {status}')}")

    def i2cScan(self) -> List[int]:
        """7-bit addresses of the devices that answer on the I²C bus (SDA 20, SCL 21)."""
        self._mailbox(500, 2, "I2C scan")
        bitmap = self.mb.readHolding(590, 8)                    # register 590+n, bit b = address 16n+b
        return [16 * n + b for n, reg in enumerate(bitmap) for b in range(16) if reg >> b & 1]

    def i2cTransfer(self, addr: int, write: Union[bytes, Sequence[int]] = b"", read: int = 0,
                    repeated: bool = True) -> bytes:
        """Write bytes, then (repeated start, or a stop with ``repeated=False``) read ``read`` bytes. Up to 32 each."""
        if not 0 <= int(addr) <= 127:
            raise ValueError("I2C address 0..127")
        data = self._bytes(write)
        if not 0 <= int(read) <= BUS_MAX_BYTES:
            raise ValueError(f"read 0..{BUS_MAX_BYTES} bytes")
        self.mb.writeRegisters(501, [int(addr), len(data), int(read), 1 if repeated else 0])
        if data:
            self.mb.writeRegisters(510, data)
        self._mailbox(500, 1, f"I2C 0x{int(addr):02X}")
        return bytes(self.mb.readHolding(550, int(read))) if read else b""

    def i2cRead(self, addr: int, count: int) -> bytes:
        """Read ``count`` bytes from the device at ``addr``."""
        return self.i2cTransfer(addr, b"", count)

    def i2cWrite(self, addr: int, data: Union[bytes, Sequence[int]]) -> None:
        """Write bytes to the device at ``addr``."""
        self.i2cTransfer(addr, data, 0)

    def spiTransfer(self, data: Union[bytes, Sequence[int]], cs: int = 0, mode: int = 0, khz: int = 1000,
                    lsb: bool = False, cs_high: bool = False) -> bytes:
        """Full-duplex SPI exchange (MISO 50, MOSI 51, SCK 52): returns as many bytes as were sent.

        ``cs`` = AUX pin used as chip select (0 = SS pin 53, 1 / 2 = pins 16 / 17, 255 = none; the pin must be in
        "output" mode), ``mode`` 0..3, ``khz`` 1..8000."""
        out = self._bytes(data)
        if not out:
            raise ValueError("nothing to send")
        if not (0 <= int(cs) < AUX_PINS or int(cs) == 255):
            raise ValueError("cs: AUX pin 0..9 or 255")
        if not 0 <= int(mode) <= 3 or not 1 <= int(khz) <= 8000:
            raise ValueError("mode 0..3, khz 1..8000")
        self.mb.writeRegisters(601, [int(cs), int(mode), int(khz), 1 if lsb else 0, 1 if cs_high else 0, len(out)])
        self.mb.writeRegisters(610, out)
        self._mailbox(600, 1, "SPI")
        return bytes(self.mb.readHolding(650, len(out)))

    # ── RS485 bus of the controller ────────────────────────

    def getRsStats(self) -> Dict[str, int]:
        """RS485 counters: frames sent / received ok, CRC errors, timeouts, slave exceptions, Modbus TCP requests."""
        r = self.mb.readInput(310, 10)
        pair = lambda i: r[i] << 16 | r[i + 1]
        return {"sent": pair(0), "ok": pair(2), "crc_errors": pair(4), "timeouts": pair(6), "exceptions": pair(8),
                "last_exception": self.mb.readInput(322)[0], "tcp_requests": self._tcp_requests()}

    def _tcp_requests(self) -> int:
        hi, lo = self.mb.readInput(320, 2)
        return hi << 16 | lo

    def gwRead(self, unit: int, fn: int, addr: int, count: int = 1) -> List[int]:
        """Read from a Modbus slave on the controller's RS485 bus (gateway, unit 1..247, fn 1..4)."""
        self._gw(unit)
        reads = {1: self.mb.readCoils, 2: self.mb.readDiscrete, 3: self.mb.readHolding, 4: self.mb.readInput}
        if int(fn) not in reads:
            raise ValueError("fn 1..4")
        return reads[int(fn)](int(addr), int(count), unit=int(unit))

    def gwWrite(self, unit: int, addr: int, values: Union[int, Sequence[int]]) -> None:
        """Write one register (fn 06) or several (fn 16) of a slave on the RS485 bus."""
        self._gw(unit)
        vals = [values] if isinstance(values, int) else list(values)
        if len(vals) == 1:
            self.mb.writeRegister(int(addr), vals[0], unit=int(unit))
        else:
            self.mb.writeRegisters(int(addr), vals, unit=int(unit))

    def gwCoil(self, unit: int, addr: int, on: bool) -> None:
        """Write one coil (fn 05) of a slave on the RS485 bus."""
        self._gw(unit)
        self.mb.writeCoil(int(addr), 1 if on else 0, unit=int(unit))

    @staticmethod
    def _gw(unit: int) -> None:
        if not 1 <= int(unit) <= 247:
            raise ValueError("gateway unit 1..247 (255 is the controller itself)")

    # ── Ladder PLC ─────────────────────────────────────────

    def plcRun(self) -> None:
        """Start the ladder program (also the autostart after power-up)."""
        self.mb.writeCoil(500, 1)

    def plcStop(self) -> None:
        """Stop the program; the relays / outputs it controlled are switched off."""
        self.mb.writeCoil(500, 0)

    def plcStatus(self) -> Dict[str, object]:
        """running, autostart, error code, scan time and maximum (µs), ranks, entries, number of scans."""
        r = self.mb.readInput(640, 7)
        return {"running": bool(r[0] & 1), "autostart": bool(r[0] & 2), "error": r[0] >> 8, "scan_us": r[1],
                "scan_max_us": r[2], "ranks": r[3], "entries": r[4], "scans": r[5] << 16 | r[6]}

    def getMarker(self, n: int) -> bool:
        """PLC marker M<n> (0..63)."""
        return bool(self.mb.readCoils(400 + self._ch(n, PLC_MARKERS, "marker"))[0])

    def setMarker(self, n: int, on: bool) -> None:
        """PLC marker M<n>: the way a test script hands a bit to the ladder program."""
        self.mb.writeCoil(400 + self._ch(n, PLC_MARKERS, "marker"), 1 if on else 0)

    def getTimer(self, n: int) -> tuple:
        """PLC timer T<n>: (elapsed ms, done bit)."""
        n = self._ch(n, PLC_TIMERS, "timer")
        return self.mb.readInput(620 + n)[0], bool(self.mb.readDiscrete(400 + n)[0])

    def getPlcCounter(self, n: int) -> tuple:
        """PLC counter C<n>: (value, reached bit)."""
        n = self._ch(n, PLC_COUNTERS, "counter")
        v = self.mb.readHolding(700 + n)[0]
        return (v - 65536 if v > 32767 else v), bool(self.mb.readDiscrete(420 + n)[0])

    def setPlcCounter(self, n: int, value: int) -> None:
        """Set the value of PLC counter C<n> (-32768..32767)."""
        if not -32768 <= int(value) <= 32767:
            raise ValueError("counter value -32768..32767")
        self.mb.writeRegister(700 + self._ch(n, PLC_COUNTERS, "counter"), int(value) & 0xFFFF)


if __name__ == "__main__":
    # Read-only check: nothing is switched or changed.  python3 instruments/controllino_mega.py [host | serial port]
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else CONTROLLINO_MEGA.DEFAULT_HOST
    ctl = CONTROLLINO_MEGA.rtu(target) if target.startswith("/dev/") else CONTROLLINO_MEGA(target)
    with ctl:
        print(ctl.getInfo())
        print("time:", ctl.getTime())
        print("relays:", "".join("1" if r else "0" for r in ctl.getRelays()))
        print("inputs:", {k: int(v) for k, v in ctl.getInputs().items() if v})
        print("A0..A15, V:", ctl.getVoltages())
        print("counters:", ctl.getCounters())
        print("PLC:", ctl.plcStatus())
        print("RS485:", ctl.getRsStats())
        print("config:", ctl.getConfig())
