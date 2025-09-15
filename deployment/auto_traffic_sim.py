import time
import threading
from mininet.net import Mininet
from mininet.node import RemoteController
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mininet.topo import Topo

class IoTTopo(Topo):
    def __init__(self, num_devices=15):
        Topo.__init__(self)
        core_switch = self.addSwitch('s1')
        edge_switch = self.addSwitch('s2')
        self.addLink(core_switch, edge_switch, bw=100)
        for i in range(1, num_devices + 1):
            host = self.addHost(f'h{i}')
            switch = core_switch if i <= num_devices // 2 else edge_switch
            self.addLink(host, switch, bw=5, delay='10ms')

def generate_normal_traffic(net, duration):
    servers = ['h1', 'h2', 'h3']
    clients = [f'h{i}' for i in range(4, 16)]
    for server in servers:
        net.get(server).cmd('iperf -s -u &')
    start_time = time.time()
    while time.time() - start_time < duration:
        for client in clients:
            server = servers[(int(client[1:]) % len(servers))]
            bandwidth = '1M' if int(client[1:]) % 2 == 0 else '5M'
            net.get(client).cmd(f'iperf -c {net.get(server).IP()} -u -b {bandwidth} -t 10 -i 1 &')
            net.get(client).cmd(f'ping -c 10 {net.get(server).IP()} &')
        time.sleep(20)

def generate_anomalous_traffic(net, duration):
    attackers = ['h10', 'h11', 'h12', 'h13', 'h14', 'h15']
    victims = ['h1', 'h2', 'h3']
    start_time = time.time()
    while time.time() - start_time < duration:
        for attacker in attackers[:5]:
            victim = victims[int(attacker[1:]) % len(victims)]
            net.get(attacker).cmd(f'hping3 --flood --syn --rand-dest {net.get(victim).IP()} --faster --counter 100000 &')
            net.get(attacker).cmd(f'iperf -c {net.get(victim).IP()} -u -b 500M -t 60 &')
        for victim in victims:
            net.get('h15').cmd(f'nmap -p 1-1000 {net.get(victim).IP()} &')
        time.sleep(60)
    for host in attackers:
        net.get(host).cmd('killall hping3 nmap iperf')

def run_simulation():
    setLogLevel('info')
    topo = IoTTopo(num_devices=15)
    net = Mininet(topo=topo, link=TCLink, controller=RemoteController('c0', ip='127.0.0.1', port=6633))
    net.start()
    net.get('s1').cmd('tcpdump -i any -w /tmp/traffic.pcap &')
    total_duration = 1800
    normal_duration = 300
    attack_duration = 300
    start_time = time.time()
    while time.time() - start_time < total_duration:
        info("Starting normal traffic phase...\n")
        normal_thread = threading.Thread(target=generate_normal_traffic, args=(net, normal_duration))
        normal_thread.start()
        normal_thread.join()
        info("Starting anomalous traffic phase...\n")
        attack_thread = threading.Thread(target=generate_anomalous_traffic, args=(net, attack_duration))
        attack_thread.start()
        attack_thread.join()
    net.get('s1').cmd('killall tcpdump')
    net.stop()

if __name__ == '__main__':
    run_simulation()
