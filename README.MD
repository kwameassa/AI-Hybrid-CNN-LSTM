# README: Mininet-Based IoT Network Simulation for Anomaly Detection on Kali Linux VM

This setup provides a complete simulation environment using **Mininet** on a **Kali Linux VM** to evaluate a **CNN-LSTM ONNX model** for binary network anomaly detection (normal vs. anomalous traffic). It includes an **SDN controller (OS-Ken)**, automated traffic generation (normal and anomalous), and performance monitoring via **Prometheus** and **Grafana** dashboards.

The model processes time-series packet rates reshaped to `(samples, 20, 1)` and outputs a sigmoid probability for classification (threshold at 0.1 for detection). This is designed for researchers to replicate, extend, or evaluate similar ML-based network security systems.

---

## Requirements

* **Hardware/VM**: Kali Linux VM (e.g., via VirtualBox/VMware) with at least 4GB RAM, 20GB disk, and internet access.
* **Software Dependencies**:
    * Kali Linux (latest version recommended).
    * Mininet (installed from source for stability).
    * OS-Ken (fork of Ryu SDN controller).
    * Python libraries: `onnxruntime`, `numpy`, `pandas`, `scikit-learn`, `scapy`, `prometheus_client`.
    * Traffic tools: `iperf`, `hping3`, `nmap`, `tcpdump`, `wireshark`.
    * Monitoring: Prometheus (v2.47.0), Node Exporter (v1.8.1), Grafana.
* **Model File**: Place your CNN-LSTM ONNX model as `'your_model.onnx'` in the working directory.
* **No Internet for Runtime**: All tools are local; no `pip` installs during simulation.

---

## Installation Steps

1.  **Update Kali and Install Basics**:
    ```sh
    sudo apt update && sudo apt upgrade -y
    sudo apt install git python3-pip iperf hping3 nmap tcpdump wireshark -y
    ```
2.  **Install Mininet**:
    ```sh
    git clone [https://github.com/mininet/mininet.git](https://github.com/mininet/mininet.git)
    cd mininet
    git checkout 2.3.0
    util/install.sh -a
    cd ..
    ```
3.  **Install Python Libraries and OS-Ken**:
    ```sh
    pip3 install os-ken onnxruntime numpy pandas scikit-learn scapy prometheus_client
    ```
4.  **Install Prometheus**:
    ```sh
    wget [https://github.com/prometheus/prometheus/releases/download/v2.47.0/prometheus-2.47.0.linux-amd64.tar.gz](https://github.com/prometheus/prometheus/releases/download/v2.47.0/prometheus-2.47.0.linux-amd64.tar.gz)
    tar xvfz prometheus-2.47.0.linux-amd64.tar.gz
    cd prometheus-2.47.0.linux-amd64
    ```
5.  **Install Node Exporter**:
    ```sh
    wget [https://github.com/prometheus/node_exporter/releases/download/v1.8.1/node_exporter-1.8.1.linux-amd64.tar.gz](https://github.com/prometheus/node_exporter/releases/download/v1.8.1/node_exporter-1.8.1.linux-amd64.tar.gz)
    tar xvfz node_exporter-1.8.1.linux-amd64.tar.gz
    cd node_exporter-1.8.1.linux-amd64
    nohup ./node_exporter &
    cd ..
    ```
6.  **Install Grafana**:
    ```sh
    sudo apt install -y software-properties-common
    sudo add-apt-repository "deb [https://packages.grafana.com/oss/deb](https://packages.grafana.com/oss/deb) stable main"
    wget -q -O - [https://packages.grafana.com/gpg.key](https://packages.grafana.com/gpg.key) | sudo apt-key add -
    sudo apt update
    sudo apt install grafana -y
    sudo systemctl start grafana-server
    sudo systemctl enable grafana-server
    ```

---

## Configuration

* **Prometheus Configuration (`prometheus.yml`)**:
    ```yml
    scrape_configs:
      - job_name: "node"
        static_configs:
          - targets: ["localhost:9100"]
      - job_name: "osken"
        static_configs:
          - targets: ["localhost:8080"]
    ```
    * **Note**: Restart Prometheus after editing this file.

* **Grafana Setup** (Access at `http://localhost:3000`, login: `admin`/`admin`):
    * Add Prometheus data source (URL: `http://localhost:9090`).
    * Create a dashboard with panels and the following queries:
        * **Anomalies Over Time**: `increase(anomalies_detected[1m])`
        * **Total Anomalies**: `sum_over_time(anomalies_detected[5m])`
        * **CPU Usage**: `rate(node_cpu_seconds_total{mode!="idle"}[5m]) * 100`
        * **Network Throughput**: `rate(node_network_receive_bytes_total[1m]) + rate(node_network_transmit_bytes_total[1m])`

---

## Scripts

* **OS-Ken Controller (`iot_controller.py`)**: Manages the SDN, collects packet rates, reshapes data, runs ONNX inference, and exports metrics.
    * **Run**: `osken-manager --verbose iot_controller.py > controller.log 2>&1 &`

* **Traffic Simulation (`auto_traffic_sim.py`)**: Creates a 15-device topology and generates cyclic normal/anomalous traffic (30 min total).
    * **Run**: `sudo python3 auto_traffic_sim.py > sim.log 2>&1`

---

## Running the Simulation

1.  Start OS-Ken: `osken-manager --verbose iot_controller.py > controller.log 2>&1 &`
2.  Ensure Prometheus and Grafana are running.
3.  Run the simulation: `sudo python3 auto_traffic_sim.py`
4.  **Monitor**:
    * **Logs**: Use `tail -f controller.log` to see detections and `tail -f sim.log` to follow the traffic phases.
    * **Grafana**: Watch for anomaly spikes during attacks.
    * **PCAP**: Analyze `/tmp/traffic.pcap` with Wireshark.

---

## Evaluation and Troubleshooting

* **Model Evaluation**: Logs show inference scores; detections increment the Prometheus gauge if the score is > 0.3. Adjust the threshold in the script if needed.
* **Common Issues**:
    * **Zero detections**: Check logs (`grep "Anomaly score" controller.log`), lower the threshold, or test the model standalone.
    * **No data in Grafana**: Verify Prometheus targets by navigating to `http://localhost:9090/targets` and checking your queries.
    * **Retention logs**: Set `retention: 24h` in `prometheus.yml` if needed.
* **Extensions**: Add more features (e.g., multi-feature inputs) or retrain the model on simulation data.

For questions, refer to Mininet/OS-Ken documentation or contact the maintainer. This setup is reproducible for research in ML-based network security.