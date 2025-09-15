from os_ken.base import app_manager
from os_ken.controller import ofp_event
from os_ken.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER
from os_ken.controller.handler import set_ev_cls
from os_ken.ofproto import ofproto_v1_3
from os_ken.lib.packet import packet, ethernet
import time
import threading
import numpy as np
import onnxruntime as ort
from sklearn.preprocessing import StandardScaler
from prometheus_client import start_http_server, Gauge, Counter

class IoTController(app_manager.OSKenApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(IoTController, self).__init__(*args, **kwargs)
        self.mac_to_port = {}
        self.flow_stats = {}  # {flow_key: [packet_rates over time]}
        self.last_packet_counts = {}
        self.datapaths = {}
        self.session = ort.InferenceSession('cnn-lstm_model_6.onnx')
        self.anomaly_counter = Counter('anomalies_detected_total', 'Total anomalies')
        print("Metrics server started on 8080")
        start_http_server(8080)
        self.stats_thread = threading.Thread(target=self._monitor_stats)
        self.stats_thread.daemon = True
        self.stats_thread.start()

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        match = parser.OFPMatch()
        actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
        self.add_flow(datapath, 0, match, actions)
        self.datapaths[datapath.id] = datapath

    def add_flow(self, datapath, priority, match, actions):
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        mod = parser.OFPFlowMod(datapath=datapath, priority=priority, match=match, instructions=inst)
        datapath.send_msg(mod)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def _packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        in_port = msg.match['in_port']
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]
        dst = eth.dst
        src = eth.src
        dpid = datapath.id
        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port
        if dst in self.mac_to_port[dpid]:
            out_port = self.mac_to_port[dpid][dst]
        else:
            out_port = ofproto.OFPP_FLOOD
        actions = [parser.OFPActionOutput(out_port)]
        if out_port != ofproto.OFPP_FLOOD:
            match = parser.OFPMatch(in_port=in_port, eth_dst=dst)
            self.add_flow(datapath, 1, match, actions)
        out = parser.OFPPacketOut(datapath=datapath, buffer_id=msg.buffer_id, in_port=in_port, actions=actions, data=msg.data)
        datapath.send_msg(out)

    def _monitor_stats(self):
        while True:
            for dp in list(self.datapaths.values()):
                self.request_stats(dp)
            time.sleep(1)

    def request_stats(self, datapath):
        parser = datapath.ofproto_parser
        req = parser.OFPFlowStatsRequest(datapath)
        datapath.send_msg(req)

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def _flow_stats_reply_handler(self, ev):
        body = ev.msg.body
        for stat in body:
            if 'eth_src' in stat.match and 'eth_dst' in stat.match:
                flow_key = (stat.match['eth_src'], stat.match['eth_dst'])
                if flow_key not in self.flow_stats:
                    self.flow_stats[flow_key] = []
                    self.last_packet_counts[flow_key] = 0
                delta = stat.packet_count - self.last_packet_counts[flow_key]
                rate = delta / 1.0
                self.flow_stats[flow_key].append(rate)
                self.last_packet_counts[flow_key] = stat.packet_count
                print(f"Flow {flow_key}: Stats length={len(self.flow_stats[flow_key])}, Latest rate={rate} packets/sec")
                if len(self.flow_stats[flow_key]) > 20:
                    self.flow_stats[flow_key] = self.flow_stats[flow_key][-20:]
                    self.perform_inference(flow_key)

    def perform_inference(self, flow_key):
        raw_data = np.array(self.flow_stats[flow_key]).reshape(-1, 1)
        scaler = StandardScaler()
        normalized = scaler.fit_transform(raw_data)
        reshaped = normalized.reshape(1, 20, 1).astype(np.float32)
        print(f"Inferring on flow {flow_key}: Reshaped shape={reshaped.shape}, Sample data={reshaped.flatten()[:5]}...")
        inputs = {'conv1d_input': reshaped}
        outputs = self.session.run(['dense_1'], inputs)
        anomaly_score = outputs[0][0]
        print(f"Anomaly score for {flow_key}: {anomaly_score}")
        if anomaly_score > 0.1:
            self.anomaly_counter.inc()
            print("Anomaly detected and gauge incremented!")
