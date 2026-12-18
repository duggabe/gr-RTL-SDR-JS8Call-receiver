# gr-RTL-SDR-JS8Call-receiver

An HF receiver for [JS8Call](https://github.com/JS8Call-improved/JS8Call-improved) built
from an RTL-SDR and GNU Radio. The flowgraph `RTL_SDR_JS8Call_rcv` demodulates upper
sideband (USB) and plays the audio into a USB audio dongle. A TRS cable from the dongle's
headphone jack to its microphone jack feeds that audio to an unmodified JS8Call. It is
receive only.

It combines the HF front end of `RTL_SDR_RTTY_rcv` from
[gr-RTTY-basics](https://github.com/duggabe/gr-RTTY-basics) with the SSB receiver and
tuning controls of `RTL_SDR_p3` and `SSB_rcv_6` from
[gr-VWS-Project](https://github.com/duggabe/gr-VWS-Project).

## Requirements

* An RTL-SDR Blog V3. The flowgraph opens it in HF direct-sampling mode
  (`rtl=0,direct_samp=2`, the Q branch), which covers about 500 kHz to 24 MHz.
* GNU Radio 3.10 with the Soapy blocks (`gr-soapy`) and the SoapyRTLSDR driver.
* On Ubuntu, the kernel's DVB-T drivers must be blacklisted. Otherwise they claim the
  RTL-SDR, and changing the frequency while the flowgraph runs gives
  `rtlsdr_demod_write_reg failed` errors. (Debian's `rtl-sdr` package installs this
  blacklist; Ubuntu's `librtlsdr2` doesn't.)
  ```
  sudo tee /etc/modprobe.d/blacklist-rtlsdr.conf <<'EOF'
  blacklist dvb_usb_rtl28xxu
  blacklist rtl2832
  blacklist rtl2832_sdr
  EOF
  sudo modprobe -r dvb_usb_rtl28xxu rtl2832_sdr rtl2832
  ```
  Then unplug the RTL-SDR and plug it in again. `lsmod | grep -E 'dvb|rtl2832'` should
  print nothing.
* A USB audio dongle (C-Media) with headphone and microphone jacks, and a 3.5 mm TRS
  cable.
* JS8Call, and the computer's clock synchronised by NTP (`timedatectl` should show
  "System clock synchronized: yes").

## The receiver

1. Find the dongle's ALSA name:
   ```
   aplay -L | grep CARD=
   ```
   A C-Media dongle usually shows as `plughw:CARD=Device,DEV=0`, the flowgraph's default.
   If yours differs, change the `audio_dev` variable.
2. Go to the folder and start GNU Radio Companion:
   ```
   cd ~/gr-RTL-SDR-JS8Call-receiver
   gnuradio-companion
   ```
3. Open `RTL_SDR_JS8Call_rcv.grc` and press F6 (Run › Execute).

Controls:

* **Dial frequency (Hz)**: the USB dial frequency, as on a radio (14,078,000 for JS8 on
  20 m). Click the top of a digit to raise it, the bottom to lower it. You can also type a
  frequency in **Quick Set Frequency** (for example `7078000` or `7.078e6`) or double-click
  on the waterfall.
* **Sideband**: USB for JS8Call. LSB is there for general listening.
* **Volume (dB)**: the level sent to the dongle. Set it with the **Audio level** meter
  (see Levels).
* **Freq correction (ppm)**: the RTL-SDR's crystal error. Tune to a signal of known
  frequency and adjust until it appears where it should. JS8Call tolerates a steady error
  of a few tens of Hz, so this needn't be exact.
* **Waterfall**: 48 kHz around the dial frequency. Received audio is the 200–3500 Hz just
  above it.

How it works: the RTL-SDR runs at 1.92 MS/s, tuned 10 kHz (`lo_offset`) above the dial
frequency so its centre spur stays out of the passband. A frequency-translating filter
brings the dial frequency to 0 Hz and decimates to 240 kS/s; a resampler reduces that to
48 kS/s. A complex band-pass filter (200–3500 Hz, positive frequencies only) keeps the upper
sideband, and its real part is the audio. For LSB the spectrum is mirrored first (Swap IQ).
There is no AGC: JS8Call handles signal levels itself, and an AGC would turn weak signals
down whenever a strong one is in the passband.

Notes on direct sampling:

* The RTL-SDR gain setting has no effect in direct-sampling mode.
* The V3 samples at 28.8 MHz without an input filter. A signal at *f* can also appear at
  28.8 MHz − *f*, and strong broadcast stations can overload the input. A band-pass
  filter or an attenuator at the antenna input helps.
* **Caution:** if you transmit from a nearby station, keep the RTL-SDR's antenna well
  away, or disconnect it. Never connect the RTL-SDR to a transmitter output.

## JS8Call

JS8Call needs no changes; it listens to the dongle like a radio's audio.

1. Connect the TRS cable from the dongle's headphone jack to its microphone jack.
2. Start the receiver flowgraph first, so that it opens the dongle's output.
3. Start JS8Call (with `QT_AUDIO_BACKEND=pulseaudio` before the command if it should use
   PipeWire, as in gr-icom7300's README).
4. In **Settings**:
   * **Radio**: Rig **None**, PTT method **VOX**. JS8Call can't change the receiver's
     frequency.
   * **Audio**: Input: the dongle ("USB Audio Device"). Output: any device other than the
     dongle, such as the computer's built-in audio. This is a receiver, and the dongle's
     output belongs to the flowgraph.
   * Turn off heartbeats and automatic replies, and don't press TX: there is no
     transmitter.
5. In the **Control** tab (lower right of the main window), uncheck **Enable Filter**.
   When it's checked, JS8Call decodes only a narrow window around the selected offset, not
   the whole 200–3500 Hz the receiver passes.
6. Set JS8Call's frequency (the dial display at the top) to the receiver's Dial frequency.
   Whenever you change one, change the other.

Don't make the dongle PipeWire's default output, or system sounds may take it from the
flowgraph ("Device or resource busy").

### Levels

Signal path: flowgraph Volume → dongle playback → TRS cable → dongle microphone input →
JS8Call.

1. Dongle capture at 0 dB with AGC off. The default microphone gain (+23 dB on many
   C-Media dongles) clips. Find the card with `aplay -l`, then, for example:
   ```
   amixer -c Device cset name='Mic Capture Volume' 12     # 0 dB on C-Media
   amixer -c Device cset name='Auto Gain Control' off
   ```
   Control names vary between dongles; `amixer -c Device controls` lists them.
2. With the antenna connected and a quiet part of the band, set the flowgraph's Volume so
   the Audio level meter reads about −30 to −20 dBFS. That leaves room for strong signals.
3. Adjust the dongle's playback level (`alsamixer -c Device`, Speaker) so JS8Call's input
   meter reads about 30 dB on band noise.

The microphone jack supplies a small bias voltage for electret microphones on its ring.
A TRS cable connects that to the headphone output's right channel. That normally does no
harm, but if you hear hum or distortion, use a cable with a mono (TS) plug at the
microphone end.

## Tests

```
python3 -m pytest -q tests
```

`tests/test_receiver.py` compiles the flowgraph with `grcc` and runs it with a simulated
RTL-SDR (a single tone at a chosen RF frequency) instead of the hardware. It checks that a
tone above the dial frequency comes out at the right audio frequency and level, that the
other sideband and signals outside 200–3500 Hz are rejected by more than 40 dB, that LSB
works, and that retuning with the dial moves the receiver. No RTL-SDR or dongle is needed.

## Files

| File | Purpose |
|---|---|
| `RTL_SDR_JS8Call_rcv.grc` | The receiver flowgraph |
| `tests/test_receiver.py` | Tests of the flowgraph with a simulated RTL-SDR |

## Hardware status

Tested on Ubuntu 24.04 with GNU Radio 3.10.12, an RTL-SDR Blog V3, a C-Media dongle
(Unitek Y-247A) and JS8Call v3.0.3:

* JS8 signals received and decoded by JS8Call on 20 m.
* Retuning at run time works once the DVB drivers are blacklisted (see Requirements).
* Calibration against WWV's carrier at 10 and 15 MHz: no correction needed (0 ppm).
* Levels: band noise read about −35 dBFS on the Audio level meter at Volume
  20 dB. Final settings: Volume 40 dB (Audio level about −23 dBFS), dongle capture 0 dB,
  Speaker −31 dB, giving 30 dB on JS8Call's input meter.

## License

GNU General Public License v3.0; see `LICENSE`.
