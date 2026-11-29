# Controllino MEGA — CONTROLLINO_MEGA

Driver `testPlatform/instruments/controllino_mega.py` for the Controllino MEGA with the "Modbus controller" firmware
(FW 1.00): 16 relays, 24 digital outputs with PWM, 16 analog and 5 digital inputs, 10 AUX pins with pulse counters,
RTC, I²C / SPI mailboxes, an RS485 gateway and a built-in ladder PLC. Every function below is one line — in the code
editor's **?** window hover a line and press *Insert* or *Copy*. Register map and firmware:
[Controllino MEGA](../hardware/controllino-mega/usage.md) (in Ukrainian).

The driver is a thin layer over the generic [Modbus master](modbus.md): Modbus TCP port **502**, unit **255** = the
controller's own register map (default address 192.168.1.200). A refused request or no answer raises `ModbusError`
(`ControllinoError` for a bus status such as "NACK on the address"); a wrong argument raises `ValueError` before
anything is sent. Switching functions act on real hardware at once — switch a load only when the fixture is ready.

## Connect

```python
from instruments.controllino_mega import CONTROLLINO_MEGA, ControllinoError

ctl = CONTROLLINO_MEGA("192.168.1.200")         # host, port=502, unit=255, timeout=1.0, retries=1
ctl = CONTROLLINO_MEGA.rtu("/dev/ttyUSB0", 115200, unit=1)   # RS485, controller in slave mode (HR 1023 = 1)
ctl.getInfo()                                   # {"version", "uptime", "free_ram", "overload", "time_valid", "i2c_enabled"}
ctl.getVersion()                                # "1.00"
ctl.getUptime()                                 # seconds since start
ctl.getFreeRam()                                # free RAM, bytes
ctl.isOverload()                                # True while an output driver reports overload (/OVL)
ctl.getConfig()                                 # network, RS485, analog full scale, ports (read only)
ctl.close()                                     # or: with CONTROLLINO_MEGA(...) as ctl:
```

Read-only check from a console (switches nothing): `python3 instruments/controllino_mega.py 192.168.1.200`
(or a serial port such as `/dev/ttyUSB0`) in `testPlatform/`.

Settings changed over Modbus live in RAM until they are saved:

```python
ctl.save()                                      # store the settings in the EEPROM
ctl.reload()                                    # read them from the EEPROM again (drops unsaved changes)
ctl.loadDefaults()                              # factory settings in RAM (save() keeps them)
```

Network and RS485 settings and the reboot command are deliberately not wrapped — a wrong value cuts the link. Use
`ctl.mb.writeRegister(...)` (the underlying Modbus master) when you really need them.

## Relays and digital outputs

```python
ctl.setRelay(3, True)                           # relay R3 on (R0..R15)
ctl.getRelay(3)                                 # True / False
ctl.getRelays()                                 # list of 16 booleans
ctl.setRelays(0x8001)                           # all relays from a bit mask (bit 0 = R0)
ctl.relaysOff()                                 # all relays off — use it in finalize
ctl.setOutput(5, True)                          # output D5 on (D0..D23, also stops its PWM)
ctl.getOutput(5)
ctl.setPwm(5, 128)                              # level 0..255; D12, D13, D17..D23 have no PWM (>= 128 is on)
ctl.getPwm(5)
ctl.outputsOff()                                # all 24 outputs off — use it in finalize
```

## Inputs

```python
ctl.getInput("IN0")                             # "A0".."A15" (as digital), "I16".."I18", "IN0", "IN1" (or index 0..20)
ctl.getInputs()                                 # dict name -> bool of all 21
ctl.getAdc(0)                                   # raw ADC 0..1023 of A0 (A0..A15)
ctl.getMillivolts(0)                            # mV, scaled with the full scale
ctl.getVoltage(0)                               # V
ctl.getVoltages()                               # all 16 analog inputs, V, one request
ctl.getFullScale()                              # mV at ADC = 1023 (24 V version 30700, 12 V version 15300)
ctl.setFullScale(30820)                         # calibration, RAM until ctl.save()
```

## AUX pins and counters

```python
ctl.setAuxMode(6, "rise")                       # "off", "input", "pullup", "output", "rise" / "fall" / "change" (counter) or 0..6
ctl.getAuxMode(6)                               # mode code 0..6
ctl.setAux(1, True)                             # level of an output-mode pin (AUX0..AUX9)
ctl.getAux(1)                                   # level on the pin
ctl.getCounter(6)                               # 32-bit pulse counter (IN0 counts on a hardware interrupt)
ctl.getCounters()                               # the ten counters
ctl.resetCounters(1 << 6)                       # zero the counters in the bit mask (default all)
ctl.getEdge(6)                                  # edge flag since clearEdge
ctl.clearEdge(6)
```

## Clock

```python
ctl.getTime()                                   # datetime, or None when the RTC has no valid time
ctl.setTime()                                   # set from this computer's clock (or ctl.setTime(datetime(...)))
ctl.isTimeValid()                               # RTC valid flag
```

## I²C and SPI

```python
ctl.i2cScan()                                   # [0x48, 0x68] — addresses that answer (SDA 20, SCL 21)
ctl.i2cTransfer(0x48, [0x00], 2)                # write bytes, repeated start, read 2 bytes (<= 32 each)
ctl.i2cRead(0x48, 2)                            # read bytes
ctl.i2cWrite(0x48, [0x01, 0x60])                # write bytes
ctl.spiTransfer([0x9F, 0, 0, 0], cs=0, mode=0, khz=1000)   # full duplex, returns as many bytes as sent
```

`spiTransfer` takes `cs` = AUX pin used as chip select (0 = SS pin 53, 1 / 2 = pins 16 / 17, 255 = none; the pin must be
in "output" mode), `lsb=True` for LSB first, `cs_high=True` for an active-high chip select. A NACK, a bus error or a
disabled bus raises `ControllinoError` with the reason.

## RS485 gateway

The controller is the master of its own RS485 bus; requests to unit 1..247 are forwarded to the device with that
address (an answer from a slave that does not exist comes back as exception 0x0B):

```python
ctl.gwRead(7, 3, 0, 10)                         # unit 7, function 03, address 0, 10 registers (fn 1..4)
ctl.gwWrite(7, 100, 1234)                       # fn 06; a list of values = fn 16
ctl.gwCoil(7, 0, True)                          # fn 05
ctl.getRsStats()                                # sent, ok, crc_errors, timeouts, exceptions, last_exception, tcp_requests
```

## Ladder PLC

The program is written with the controller's web editor (see [ladder PLC](../hardware/controllino-mega/plc.md));
a test script runs it, hands bits to it through the markers and reads the results:

```python
ctl.plcRun()                                    # start (also the autostart after power-up)
ctl.plcStop()                                   # stop; the relays / outputs it controlled switch off
ctl.plcStatus()                                 # running, autostart, error, scan_us, scan_max_us, ranks, entries, scans
ctl.setMarker(0, True)                          # marker M0..M63: a bit from the script to the ladder
ctl.getMarker(0)
ctl.getTimer(2)                                 # (elapsed ms, done) of timer T0..T15
ctl.getPlcCounter(1)                            # (value, reached) of counter C0..C15
ctl.setPlcCounter(1, 0)                         # set the value of a PLC counter
```

## Example

```python
from testStrategy import TestStrategy
from instruments.controllino_mega import CONTROLLINO_MEGA

ts = TestStrategy()
ctl = CONTROLLINO_MEGA("192.168.1.200")


def steps():
    ts.section("Relay board")
    ctl.relaysOff()
    ctl.setRelay(0, True)
    ts.booleanTest("R0 contact closed", ctl.getInput("I16"), True)
    ts.numericLimitTest("Supply 24 V", ctl.getVoltage(0), 23.0, 25.0, "V")
    ts.stringMatchTest("Firmware", ctl.getVersion(), "1.00")


def finalize():
    ctl.relaysOff()
    ctl.outputsOff()
    ctl.close()


ts.run(steps, finalize)
```
