"""testPlatform/instruments/controllino_mega.py against a simulated Controllino MEGA (Modbus TCP on localhost).

The fake keeps the four tables of the register map and the I²C / SPI / RTC mailboxes — no hardware is used.
"""
import datetime
import os
import socketserver
import struct
import sys
import threading
import unittest

from tests.support import ROOT

sys.path.insert(0, os.path.join(ROOT, 'testPlatform'))
from instruments.controllino_mega import CONTROLLINO_MEGA, ControllinoError  # noqa: E402
from instruments.modbus import ModbusRTU  # noqa: E402


class Fake:
    def __init__(self):
        self.co, self.di, self.ir, self.hr = {}, {}, {}, {}
        self.units = []                                  # unit id of every request
        self.i2c_status = 2

    def bits(self, table, addr, n):
        return [table.get(addr + i, 0) for i in range(n)]

    def write_hr(self, a, v):
        self.hr[a] = v
        if a == 500 and v == 1:                          # I2C execute: answer = written bytes reversed
            w = [self.hr.get(510 + i, 0) for i in range(self.hr.get(502, 0))]
            for i, b in enumerate(reversed(w) if w else range(self.hr.get(503, 0))):
                self.hr[550 + i] = b
            self.hr[500] = self.i2c_status
        elif a == 500 and v == 2:                        # I2C scan: 0x48 and 0x68
            self.hr[594], self.hr[596] = 1 << 8, 1 << 8
            self.hr[500] = 2
        elif a == 600 and v == 1:                        # SPI: MISO = MOSI xor 0xFF
            for i in range(self.hr.get(606, 0)):
                self.hr[650 + i] = self.hr.get(610 + i, 0) ^ 0xFF
            self.hr[600] = 2
        elif a == 406 and v == 1:                        # RTC set
            for i in range(6):
                self.ir[400 + i] = self.hr[400 + i]
            self.di[201] = 1

    def pdu(self, unit, pdu):
        self.units.append(unit)
        fn = pdu[0]
        if fn in (1, 2, 3, 4):
            addr, n = struct.unpack('>HH', pdu[1:5])
            if fn in (1, 2):
                bits = self.bits(self.co if fn == 1 else self.di, addr, n)
                data = bytearray((n + 7) // 8)
                for i, b in enumerate(bits):
                    data[i // 8] |= (b & 1) << (i % 8)
                return bytes([fn, len(data)]) + bytes(data)
            t = self.hr if fn == 3 else self.ir
            return bytes([fn, 2 * n]) + b''.join(struct.pack('>H', t.get(addr + i, 0)) for i in range(n))
        if fn == 5:
            addr, v = struct.unpack('>HH', pdu[1:5])
            self.co[addr] = 1 if v == 0xFF00 else 0
            return pdu
        if fn == 6:
            addr, v = struct.unpack('>HH', pdu[1:5])
            self.write_hr(addr, v)
            return pdu
        if fn == 15:
            addr, n = struct.unpack('>HH', pdu[1:5])
            for i in range(n):
                self.co[addr + i] = (pdu[6 + i // 8] >> (i % 8)) & 1
            return pdu[:5]
        if fn == 16:
            addr, n = struct.unpack('>HH', pdu[1:5])
            for i, v in enumerate(struct.unpack(f'>{n}H', pdu[6:6 + 2 * n])):
                self.write_hr(addr + i, v)
            return pdu[:5]
        return bytes([fn | 0x80, 1])


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        while True:
            h = self.request.recv(7)
            if len(h) < 7:
                return
            tid, _, ln, unit = struct.unpack('>HHHB', h)
            pdu = self.request.recv(ln - 1)
            out = self.server.fake.pdu(unit, pdu)
            self.request.sendall(struct.pack('>HHHB', tid, 0, len(out) + 1, unit) + out)


class Controllino(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        socketserver.ThreadingTCPServer.allow_reuse_address = True
        cls.server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
        cls.server.daemon_threads = True
        cls.server.fake = Fake()
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.fake = self.server.fake
        self.fake.co, self.fake.di, self.fake.ir, self.fake.hr = {}, {}, {}, {}
        self.fake.units, self.fake.i2c_status = [], 2
        self.c = CONTROLLINO_MEGA('127.0.0.1', self.server.server_address[1], timeout=1)

    def tearDown(self):
        self.c.close()

    def test_info_and_config(self):
        self.fake.ir.update({300: 0x0100, 301: 1, 302: 100, 303: 3400})
        self.fake.di.update({200: 0, 201: 1, 202: 1})
        info = self.c.getInfo()
        self.assertEqual((info['version'], info['uptime'], info['free_ram'], info['time_valid'], info['overload']),
                         ('1.00', 65636, 3400, True, False))
        self.fake.hr.update({1000: 192, 1001: 168, 1002: 1, 1003: 200, 1004: 255, 1005: 255, 1006: 255, 1007: 0,
                             1016: 2, 1017: 0xC0, 1018: 0x11, 1019: 0, 1020: 0, 1021: 200, 1022: 1, 1023: 1, 1024: 1152,
                             1025: 1, 1026: 300, 1027: 30700, 1028: 1, 1029: 100, 1040: 80, 1041: 502, 1042: 5025, 1043: 2})
        cfg = self.c.getConfig()
        self.assertEqual((cfg['ip'], cfg['mask'], cfg['mac'], cfg['rs485_mode'], cfg['baud'], cfg['format'], cfg['lan']),
                         ('192.168.1.200', '255.255.255.0', '02:C0:11:00:00:C8', 'slave', 115200, '8E1', 'both'))
        self.assertEqual(cfg['ports'], {'http': 80, 'modbus': 502, 'scpi': 5025})
        self.assertEqual(set(self.fake.units), {255})                    # the controller's own map

    def test_relays_and_outputs(self):
        self.c.setRelay(3, True)
        self.assertTrue(self.c.getRelay(3))
        self.c.setRelays(0x8001)
        self.assertEqual([i for i, r in enumerate(self.c.getRelays()) if r], [0, 15])
        self.c.relaysOff()
        self.assertFalse(any(self.c.getRelays()))
        self.c.setOutput(5, True)
        self.assertEqual(self.fake.co[105], 1)
        self.c.setPwm(5, 128)
        self.assertEqual(self.c.getPwm(5), 128)
        self.c.outputsOff()
        self.assertEqual(self.fake.bits(self.fake.co, 100, 24), [0] * 24)
        for bad in (lambda: self.c.setRelay(16, True), lambda: self.c.setOutput(24, True),
                    lambda: self.c.setPwm(0, 256), lambda: self.c.setRelays(0x10000)):
            with self.assertRaises(ValueError):
                bad()

    def test_inputs_and_analog(self):
        self.fake.di.update({3: 1, 19: 1})
        self.assertEqual([k for k, v in self.c.getInputs().items() if v], ['A3', 'IN0'])
        self.assertTrue(self.c.getInput('in0') and self.c.getInput(3) and not self.c.getInput('I16'))
        with self.assertRaises(ValueError):
            self.c.getInput('A16')
        self.fake.ir.update({1: 512, 101: 15350, 115: 24120})
        self.assertEqual((self.c.getAdc(1), self.c.getMillivolts(1), self.c.getVoltage(1)), (512, 15350, 15.35))
        self.assertEqual(self.c.getVoltages()[15], 24.12)
        self.c.setFullScale(30700)
        self.assertEqual(self.c.getFullScale(), 30700)

    def test_aux(self):
        self.c.setAuxMode(6, 'rise')
        self.assertEqual(self.c.getAuxMode(6), 4)
        self.c.setAuxMode(1, 3)
        self.c.setAux(1, True)
        self.assertEqual(self.fake.co[201], 1)
        self.fake.ir.update({212: 1, 213: 5, 200: 0, 201: 7})
        self.assertEqual(self.c.getCounter(6), 65541)
        self.assertEqual(self.c.getCounters()[0], 7)
        self.c.resetCounters(1 << 6)
        self.assertEqual(self.fake.hr[110], 64)
        self.fake.co[303] = 1
        self.assertTrue(self.c.getEdge(3))
        self.c.clearEdge(3)
        self.assertFalse(self.c.getEdge(3))
        with self.assertRaises(ValueError):
            self.c.setAuxMode(0, 'fast')

    def test_time(self):
        self.assertIsNone(self.c.getTime())
        when = datetime.datetime(2026, 11, 29, 13, 5, 9)
        self.c.setTime(when)
        self.assertEqual(self.c.getTime(), when)

    def test_i2c(self):
        self.assertEqual(self.c.i2cScan(), [0x48, 0x68])
        self.assertEqual(self.c.i2cTransfer(0x48, [1, 2, 3], 3), bytes([3, 2, 1]))
        self.assertEqual(self.fake.hr[501], 0x48)
        self.assertEqual(self.fake.hr[504], 1)
        self.c.i2cWrite(0x10, b'\x05')
        self.assertEqual(self.fake.hr[503], 0)
        self.fake.i2c_status = 3
        with self.assertRaisesRegex(ControllinoError, 'NACK on the address'):
            self.c.i2cRead(0x50, 2)
        for bad in (lambda: self.c.i2cRead(0x80, 1), lambda: self.c.i2cWrite(1, [0] * 33), lambda: self.c.i2cRead(1, 33)):
            with self.assertRaises(ValueError):
                bad()

    def test_spi(self):
        self.assertEqual(self.c.spiTransfer([0x9F, 0, 0, 0], cs=0, khz=500), bytes([0x60, 0xFF, 0xFF, 0xFF]))
        self.assertEqual([self.fake.hr[a] for a in range(601, 607)], [0, 0, 500, 0, 0, 4])
        for bad in (lambda: self.c.spiTransfer([]), lambda: self.c.spiTransfer([1], cs=10), lambda: self.c.spiTransfer([1], mode=4)):
            with self.assertRaises(ValueError):
                bad()

    def test_gateway(self):
        self.fake.hr[0] = 77
        self.assertEqual(self.c.gwRead(7, 3, 0, 2), [77, 0])
        self.c.gwWrite(7, 10, 5)
        self.c.gwWrite(7, 20, [1, 2])
        self.c.gwCoil(7, 1, True)
        self.assertEqual(set(self.fake.units), {7})
        self.assertEqual((self.fake.hr[10], self.fake.hr[21], self.fake.co[1]), (5, 2, 1))
        with self.assertRaises(ValueError):
            self.c.gwRead(255, 3, 0)
        self.fake.ir.update({310: 0, 311: 9, 312: 0, 313: 8, 316: 0, 317: 1, 320: 0, 321: 42})
        st = self.c.getRsStats()
        self.assertEqual((st['sent'], st['ok'], st['timeouts'], st['tcp_requests']), (9, 8, 1, 42))

    def test_plc(self):
        self.c.plcRun()
        self.assertEqual(self.fake.co[500], 1)
        self.c.plcStop()
        self.fake.ir.update({640: 0x0303, 641: 150, 642: 900, 643: 4, 644: 21, 646: 99})
        st = self.c.plcStatus()
        self.assertEqual((st['running'], st['autostart'], st['error'], st['scan_us'], st['scans']), (True, True, 3, 150, 99))
        self.c.setMarker(7, True)
        self.assertTrue(self.c.getMarker(7))
        self.fake.ir[622], self.fake.di[402] = 1500, 1
        self.assertEqual(self.c.getTimer(2), (1500, True))
        self.c.setPlcCounter(1, -5)
        self.fake.di[421] = 1
        self.assertEqual(self.c.getPlcCounter(1), (-5, True))
        with self.assertRaises(ValueError):
            self.c.setMarker(64, True)

    def test_rtu_constructor(self):
        c = CONTROLLINO_MEGA.rtu('/dev/null', 115200, unit=3)
        self.assertIsInstance(c.mb, ModbusRTU)
        self.assertEqual((c.mb.baud, c.mb.unit), (115200, 3))


if __name__ == '__main__':
    unittest.main()
