import argparse
import atexit
import os
import time
import logging

from jtop import jtop, JtopException
from prometheus_client import start_http_server
from prometheus_client.core import REGISTRY, GaugeMetricFamily, InfoMetricFamily

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("jetson-exporter")

class CustomCollector(object):
    def __init__(self):
        atexit.register(self.cleanup)
        self._jetson = jtop()
        self._jetson.start()
        self.node_name = os.getenv("NODE_NAME", "unknown")

    def cleanup(self):
        logger.info("Closing jetson-stats connection...")
        self._jetson.close()

    def collect(self):
        if not self._jetson.ok():
            logger.error("Jetson stats is not healthy or not connected")
            return

        try:
            #
            # Board info
            #
            i = InfoMetricFamily(
                "jetson_info_board", "Board platform info", labels=["board_info", "node"]
            )
            i.add_metric(
                ["platform", self.node_name],
                {
                    "Machine": self._jetson.board["platform"]["Machine"],
                    "System": self._jetson.board["platform"]["System"],
                    "Distribution": self._jetson.board["platform"]["Distribution"],
                    "Release": self._jetson.board["platform"]["Release"],
                    "Python": self._jetson.board["platform"]["Python"],
                },
            )
            yield i

            i = InfoMetricFamily(
                "jetson_info_hardware", "Board hardware info", labels=["hardware_info", "node"]
            )
            i.add_metric(
                ["hardware", self.node_name],
                {
                    "Model": self._jetson.board["hardware"]["Model"],
                    "Module": self._jetson.board["hardware"]["Module"],
                    "SoC": self._jetson.board["hardware"]["SoC"],
                    "CUDA_Arch_BIN": self._jetson.board["hardware"]["CUDA Arch BIN"],
                    "L4T": self._jetson.board["hardware"]["L4T"],
                    "Jetpack": self._jetson.board["hardware"]["Jetpack"],
                },
            )
            yield i

            #
            # NV power mode
            #
            i = InfoMetricFamily("jetson_nvpmode", "NV power mode", labels=["nvpmode", "node"])
            i.add_metric(["mode", self.node_name], {"mode": self._jetson.nvpmodel.name})
            yield i

            #
            # System uptime
            #
            g = GaugeMetricFamily("jetson_uptime", "System uptime", labels=["uptime", "node"])
            days = self._jetson.uptime.days
            seconds = self._jetson.uptime.seconds
            hours = seconds // 3600
            minutes = (seconds // 60) % 60
            g.add_metric(["days", self.node_name], days)
            g.add_metric(["hours", self.node_name], hours)
            g.add_metric(["minutes", self.node_name], minutes)
            yield g

            #
            # CPU usage
            #
            g = GaugeMetricFamily("jetson_usage_cpu", "CPU % schedutil", labels=["cpu", "node"])
            if self._jetson.cpu and "cpu" in self._jetson.cpu:
                for idx, cpu in enumerate(self._jetson.cpu["cpu"]):
                    g.add_metric([f"cpu_{idx}", self.node_name], cpu.get("system", 0))
            yield g

            #
            # GPU usage
            #
            g = GaugeMetricFamily("jetson_usage_gpu", "GPU % schedutil", labels=["gpu", "node"])
            if self._jetson.gpu and "gpu" in self._jetson.gpu:
                g.add_metric(["val", self.node_name], self._jetson.gpu["gpu"]["status"].get("load", 0))
            yield g

            #
            # RAM usage
            #
            g = GaugeMetricFamily("jetson_usage_ram", "Memory usage", labels=["memory", "node"])
            if self._jetson.memory and "RAM" in self._jetson.memory:
                g.add_metric(["used", self.node_name], self._jetson.memory["RAM"].get("used", 0))
                g.add_metric(["shared", self.node_name], self._jetson.memory["RAM"].get("shared", 0))
                g.add_metric(["tot", self.node_name], self._jetson.memory["RAM"].get("tot", 0))
            yield g

            #
            # Disk usage
            #
            g = GaugeMetricFamily(
                "jetson_usage_disk", "Disk space usage", labels=["disk", "node"]
            )
            if self._jetson.disk:
                g.add_metric(["used", self.node_name], self._jetson.disk.get("used", 0))
                g.add_metric(["total", self.node_name], self._jetson.disk.get("total", 0))
                g.add_metric(["available", self.node_name], self._jetson.disk.get("available", 0))
                g.add_metric(["available_no_root", self.node_name], self._jetson.disk.get("available_no_root", 0))
            yield g

            #
            # Fan usage
            #
            g = GaugeMetricFamily("jetson_usage_fan", "Fan usage", labels=["fan", "node"])
            if self._jetson.fan and "pwmfan" in self._jetson.fan:
                g.add_metric(["speed", self.node_name], self._jetson.fan["pwmfan"]["speed"][0])
                g.add_metric(["rpm", self.node_name], self._jetson.fan["pwmfan"]["rpm"][0])
            yield g

            #
            # Swapfile usage
            #
            g = GaugeMetricFamily(
                "jetson_usage_swap", "Swapfile usage", labels=["swap", "node"]
            )
            if self._jetson.memory and "SWAP" in self._jetson.memory:
                g.add_metric(["used", self.node_name], self._jetson.memory["SWAP"].get("used", 0))
                g.add_metric(["total", self.node_name], self._jetson.memory["SWAP"].get("tot", 0))
            yield g

            #
            # Sensor temperatures
            #
            g = GaugeMetricFamily(
                "jetson_temperatures", "Sensor temperatures", labels=["temperature", "node"]
            )
            if self._jetson.temperature:
                for device, data in self._jetson.temperature.items():
                    if isinstance(data, dict) and "temp" in data:
                        g.add_metric([device, self.node_name], data["temp"])
            yield g

            #
            # Power
            #
            g = GaugeMetricFamily("jetson_usage_power", "Power usage", labels=["power", "node"])
            if self._jetson.power:
                if "tot" in self._jetson.power:
                    g.add_metric(["total_curr", self.node_name], self._jetson.power["tot"]["curr"])
                if "rail" in self._jetson.power:
                    if "VDD_CPU_GPU_CV" in self._jetson.power["rail"]:
                        g.add_metric(
                            ["VDD_CPU_GPU_CV_curr", self.node_name],
                            self._jetson.power["rail"]["VDD_CPU_GPU_CV"]["curr"],
                        )
                    if "VDD_SOC" in self._jetson.power["rail"]:
                        g.add_metric(
                            ["VDD_SOC_curr", self.node_name], self._jetson.power["rail"]["VDD_SOC"]["curr"]
                        )
            yield g

        except Exception as e:
            logger.error(f"Error collecting metrics: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--port", type=int, default=8000, help="Metrics collector port number"
    )

    args = parser.parse_args()

    logger.info(f"Starting Jetson exporter on port {args.port}")
    start_http_server(args.port)
    REGISTRY.register(CustomCollector())
    while True:
        time.sleep(5)
