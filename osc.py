from pythonosc import udp_client
from pythonosc.osc_bundle_builder import OscBundleBuilder, IMMEDIATELY
from pythonosc.osc_message_builder import OscMessageBuilder

class OscOut:
    def __init__(self, targets, bundle):
        self.clients = [udp_client.SimpleUDPClient(ip, port) for ip, port in targets]
        self.bundle = bundle

    def send_frame(self, items):
        if self.bundle:
            b = OscBundleBuilder(IMMEDIATELY)
            for addr, val in items:
                m = OscMessageBuilder(address=addr)
                m.add_arg(val)
                b.add_content(m.build())
            packet = b.build()
            for c in self.clients:
                c.send(packet)
        else:
            for c in self.clients:
                for addr, val in items:
                    c.send_message(addr, val)