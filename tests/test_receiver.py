"""End-to-end check of RTL_SDR_JS8Call_rcv without hardware.

The .grc is compiled with grcc, then run with the RTL-SDR replaced by a simulated one that
produces a single tone at a chosen RF frequency, and the audio sink replaced by a vector
sink. The audio spectrum then shows where (and whether) the tone comes out.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
GRC = os.path.join(ROOT, "RTL_SDR_JS8Call_rcv.grc")

try:
    import numpy as np
    import pmt
    from gnuradio import analog, audio, blocks, gr, soapy
    from PyQt5 import Qt
except ImportError:  # pragma: no cover
    gr = None

DIAL = 14.078e6
TONE_AMP = 0.01


if gr is not None:
    class FakeRtlSdr(gr.hier_block2):
        """Stands in for soapy.source: one complex tone at FakeRtlSdr.rf_hz."""
        rf_hz = DIAL + 1500

        def __init__(self, rtl_rate):
            gr.hier_block2.__init__(self, "fake_rtlsdr", gr.io_signature(0, 0, 0),
                                    gr.io_signature(1, 1, gr.sizeof_gr_complex))
            self.center = 0.0
            self.tunings = []
            self.sig = analog.sig_source_c(rtl_rate, analog.GR_COS_WAVE, 0, TONE_AMP)
            self.connect(self.sig, self)

        def set_frequency(self, channel, hz):
            self.center = hz
            self.tunings.append(hz)
            self.sig.set_frequency(self.rf_hz - hz)

        def get_setting_info(self):
            return []

        def get_gain_mode(self, channel):
            return False

        def __getattr__(self, name):          # set_sample_rate, set_gain, ... : ignore
            if name.startswith(("set_", "write_")):
                return lambda *a, **k: None
            raise AttributeError(name)


def load_flowgraph():
    out = tempfile.mkdtemp()
    subprocess.run(["grcc", "-o", out, GRC], check=True, capture_output=True)
    spec = importlib.util.spec_from_file_location("rcv", os.path.join(out, "RTL_SDR_JS8Call_rcv.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipIf(gr is None, "GNU Radio not installed")
class TestReceiver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Qt.QApplication.instance() or Qt.QApplication(sys.argv)
        cls.mod = load_flowgraph()

    def run_receiver(self, rf_hz, sb_sel=0, freq=DIAL, seconds=0.6):
        sinks = []
        FakeRtlSdr.rf_hz = rf_hz
        orig_source, orig_sink = soapy.source, audio.sink
        soapy.source = lambda dev, fmt, n, dev_args, *a: FakeRtlSdr(1.92e6)
        audio.sink = lambda *a: sinks.append(blocks.vector_sink_f()) or sinks[-1]
        try:
            tb = self.mod.RTL_SDR_JS8Call_rcv()
        finally:
            soapy.source, audio.sink = orig_source, orig_sink
        tb.start()                      # the selector accepts an index only once running
        tb.set_sb_sel(sb_sel)
        self.pump(0.2)                  # the dial sends its starting value; let it arrive
        if freq != DIAL:                # tune as the GUI does: a value into the dial
            tb._dial_msgdigctl_win._post(
                pmt.intern("valuein"), pmt.cons(pmt.intern("freq"), pmt.from_double(freq)))
        self.pump(seconds)              # Qt widgets are updated from GNU Radio threads
        tb.stop()
        waiter = threading.Thread(target=tb.wait)
        waiter.start()
        while waiter.is_alive():
            self.pump(0.05)
        data = sinks[0].data()
        x = np.array(data[len(data) // 2:][:48000])         # skip start-up and the retune
        self.assertGreater(len(x), 24000, "too little audio produced")
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / (len(x) / 4)
        f = np.fft.rfftfreq(len(x), 1 / 48000)
        return f, spec, tb

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)

    def peak(self, f, spec):
        i = int(np.argmax(spec))
        return f[i], 20 * np.log10(spec[i] + 1e-12)

    def level_at(self, f, spec, hz):
        sel = np.abs(f - hz) < 30
        return 20 * np.log10(spec[sel].max() + 1e-12)

    def test_usb_tone_comes_out_at_its_audio_frequency(self):
        f, spec, tb = self.run_receiver(DIAL + 1500)
        hz, db = self.peak(f, spec)
        self.assertAlmostEqual(hz, 1500, delta=5)
        # amplitude 0.01 with Volume 20 dB -> 0.1 (-20 dBFS)
        self.assertAlmostEqual(db, 20 * np.log10(TONE_AMP * 10 ** (tb.volume / 20)), delta=1.5)

    def test_lsb_side_is_rejected_on_usb(self):
        f, ref, _ = self.run_receiver(DIAL + 1500)
        f, spec, _ = self.run_receiver(DIAL - 1500)
        self.assertLess(self.level_at(f, spec, 1500), self.level_at(f, ref, 1500) - 40)

    def test_lsb_selection(self):
        f, spec, _ = self.run_receiver(DIAL - 1500, sb_sel=1)
        hz, _ = self.peak(f, spec)
        self.assertAlmostEqual(hz, 1500, delta=5)

    def test_out_of_passband_is_rejected(self):
        f, ref, _ = self.run_receiver(DIAL + 1500)
        f, spec, _ = self.run_receiver(DIAL + 5000)
        self.assertLess(spec.max(), ref.max() / 100)     # > 40 dB down anywhere

    def test_retune_with_the_dial(self):
        f, spec, tb = self.run_receiver(7.078e6 + 1000, freq=7.078e6)
        hz, _ = self.peak(f, spec)
        self.assertAlmostEqual(hz, 1000, delta=5)
        self.assertEqual(tb.freq, 7.078e6)


if __name__ == "__main__":
    unittest.main()
