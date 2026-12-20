"""
SDR Lab RDS group counter -- source code for a GNU Radio Companion "Python Block".

Connect its message input "in" to the "out" port of the RDS Decoder (gr-rds).
Every `period` seconds it prints how many RDS groups were decoded and the group
error rate relative to the nominal rate of 1187.5 bit/s / 104 bit = 11.4 groups/s.
(Meaningful only when the flowgraph runs in real time, i.e. with hardware or a Throttle.)
"""
import threading
import time

import pmt
from gnuradio import gr


class blk(gr.basic_block):
    def __init__(self, period=5.0):
        gr.basic_block.__init__(self, name='SDR Lab RDS Group Counter',
                                in_sig=None, out_sig=None)
        self.period = period
        self._n = 0
        self._run = False
        self.message_port_register_in(pmt.intern('in'))
        self.set_msg_handler(pmt.intern('in'), self._on_group)

    def _on_group(self, msg):
        self._n += 1          # one message = one correctly received group

    def _loop(self):
        while self._run:
            time.sleep(self.period)
            n, self._n = self._n, 0
            nominal = 1187.5 / 104 * self.period
            print('[RDS] %3d groups in %.0f s (nominal %.0f) -> group error rate %5.1f %%'
                  % (n, self.period, nominal, 100 * max(0.0, 1 - n / nominal)))

    def start(self):
        self._run = True
        threading.Thread(target=self._loop, daemon=True).start()
        return True

    def stop(self):
        self._run = False
        return True
